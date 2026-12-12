"""
view: one backed-up message as a reader sees it: its headers decoded, its
text body (HTML as text), its attachments listed, and what the backup
records about it (labels, offload, hold).

load() reads, read-only: the message's file from msg-db.sqlite and what
meta.sqlite records. view() is pure, and the renderers turn its result into
text or JSON. Nothing here reaches Gmail, an IMAP server or a token, so a
read-only server over the backups can use it as `show` does. Nothing remote
is fetched: links stay text and images aren't loaded.
"""

import json
import sqlite3
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path

from mailcellar.backup import gyb, sidecar
from mailcellar.hold import holds
from mailcellar.message import (
    attachment_parts,
    decode_header_value,
    html_lines,
    parse_bytes,
    readable_parts,
    tidy_lines,
    unfold,
)
from mailcellar.report.output import human_size
from mailcellar.search.query import Offload

HEADERS = ("From", "To", "Cc", "Date", "Subject", "Message-ID", "List-Id")
JSON_MAX_CHARS = 20_000  # --format json's default body cap: one newsletter can't fill a context


class NotFound(Exception):
    """The ID isn't a message in the backup, or its file can't be read."""


# ── reading ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Stored:
    """What the backup holds for one message, as load() read it."""

    account: str
    gmail_id: str
    path: Path
    raw: bytes
    internal_date: int | None  # ms UTC; None if msg-db.sqlite's is unreadable
    labels: tuple[str, ...]
    offload: Offload | None
    hold: str | None


def _meta(folder: Path) -> sqlite3.Connection | None:
    path = sidecar.meta_path(folder)
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True) if path.is_file() else None


@dataclass(frozen=True)
class Indexed:
    """What msg-db.sqlite says of one ID: its file (None if outside the folder), date, labels."""

    path: Path | None
    internal_date: int | None  # ms UTC; None if unreadable
    labels: tuple[str, ...]


def _ms(internaldate) -> int | None:
    try:  # gyb writes local time, as str(datetime)
        return int(datetime.fromisoformat(internaldate).timestamp() * 1000)
    except TypeError, ValueError:
        return None


def indexed(folder: Path, gmail_id: str) -> Indexed | None:
    """The backup's index entry for one ID, read-only, by its key; None if it has none."""
    con = sqlite3.connect(f"file:{folder / gyb.DB_NAME}?mode=ro", uri=True)
    try:
        row = con.execute(
            """SELECT message_num, message_filename, message_internaldate
               FROM uids NATURAL JOIN messages WHERE uid = ?""",
            (gmail_id,),
        ).fetchone()
        if row is None:
            return None
        num, filename, internaldate = row
        labels = tuple(
            label
            for (label,) in con.execute(
                "SELECT label FROM labels WHERE message_num = ? ORDER BY label", (num,)
            )
        )
    finally:
        con.close()
    return Indexed(gyb.inside(folder, filename or ""), _ms(internaldate), labels)


def why_missing(folder: Path, account: str, gmail_id: str, entry: Indexed | None) -> str:
    """Why the backup has no file for the ID: forgotten, missing, or never backed up."""
    con = _meta(folder)
    if con is not None:
        try:
            row = con.execute(
                "SELECT forgotten_ms FROM forgotten WHERE gmail_id = ?", (gmail_id,)
            ).fetchone()
        except sqlite3.Error:
            row = None
        finally:
            con.close()
        if row:
            when = datetime.fromtimestamp(row[0] / 1000, UTC).strftime("%Y-%m-%d")
            return f"{gmail_id} was forgotten from {account}'s backup on {when}"
    if entry is not None:
        return (
            f"{gmail_id}'s file is missing from {account}'s backup: run mailcellar verify {account}"
        )
    return f"no message {gmail_id} in {account}'s backup (mailcellar search finds IDs)"


def load(folder: Path, account: str, gmail_id: str, now_ms: int) -> Stored:
    """
    One message as the backup holds it, read-only. NotFound, saying why,
    for an ID the backup has no file for, or a file it can't read.
    """
    if not (folder / gyb.DB_NAME).is_file():
        raise NotFound(f"no backup of {account} in {folder}")
    entry = indexed(folder, gmail_id)
    if entry is None or entry.path is None or not entry.path.is_file():
        raise NotFound(why_missing(folder, account, gmail_id, entry))
    try:
        raw = entry.path.read_bytes()
    except OSError as exc:
        raise NotFound(f"{entry.path}: {exc.strerror or exc}") from exc
    offload = None
    con = _meta(folder)
    if con is not None:
        try:
            row = con.execute(
                "SELECT batch, rule FROM offloaded WHERE gmail_id = ? AND restored_ms IS NULL",
                (gmail_id,),
            ).fetchone()
            offload = Offload(*row) if row else None
        except sqlite3.Error:
            pass  # an older sidecar: nothing offloaded yet
        finally:
            con.close()
    return Stored(
        account,
        gmail_id,
        entry.path,
        raw,
        entry.internal_date,
        entry.labels,
        offload,
        holds.held(folder, now_ms, [gmail_id]).get(gmail_id),
    )


# ── the view ─────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Attachment:
    """A part that isn't body text, listed by its number for --part."""

    index: int
    filename: str
    mime_type: str
    size: int  # decoded bytes
    inline: bool


@dataclass(frozen=True)
class MessageView:
    account: str
    gmail_id: str
    path: Path
    date: str  # the backup's date for it, YYYY-MM-DD in UTC; "" if unknown
    headers: tuple[tuple[str, str], ...]  # HEADERS that are present, decoded, in that order
    body: str
    truncated: bool
    labels: tuple[str, ...]
    offload: Offload | None
    hold: str | None
    attachments: tuple[Attachment, ...]


def body_of(msg) -> str:
    """
    The body as a reader sees it (message.readable_parts), line breaks kept,
    HTML as text. "" for a message with no text.
    """
    is_html, parts = readable_parts(msg)
    lines = html_lines if is_html else tidy_lines
    return "\n\n".join(t for t in (lines(p) for p in parts) if t)


def view(stored: Stored, max_chars: int = 0) -> MessageView:
    """The message to read, its body cut at max_chars (0: not cut). Pure."""
    msg = parse_bytes(stored.raw)
    headers = tuple(
        (name, " ".join(decode_header_value(unfold(msg[name])).split()))
        for name in HEADERS
        if msg[name] is not None
    )
    body = body_of(msg)
    date = (
        datetime.fromtimestamp(stored.internal_date / 1000, UTC).strftime("%Y-%m-%d")
        if stored.internal_date is not None
        else ""
    )
    whole = MessageView(
        stored.account,
        stored.gmail_id,
        stored.path,
        date,
        headers,
        body,
        False,
        stored.labels,
        stored.offload,
        stored.hold,
        tuple(
            Attachment(a["idx"], a["filename"], a["mime_type"], a["size"], a["inline"])
            for a, _payload in attachment_parts(msg)
        ),
    )
    return cut(whole, max_chars)


def cut(v: MessageView, max_chars: int) -> MessageView:
    """The view with its body cut at max_chars (0: not cut), `truncated` set if it was. Pure."""
    if 0 < max_chars < len(v.body):
        return replace(v, body=v.body[:max_chars], truncated=True)
    return v


def part_content(raw: bytes, index: int) -> bytes | None:
    """The decoded content of attachment `index` (as view() numbers them), or None. Pure."""
    for details, payload in attachment_parts(parse_bytes(raw)):
        if details["idx"] == index:
            return payload
    return None


# ── rendering ────────────────────────────────────────────────────────────────


def render_text(v: MessageView) -> str:
    """The message for a terminal: headers, what the backup records, body, attachments."""
    width = max(len(name) for name, _ in v.headers) if v.headers else 0
    lines = [f"{name + ':':<{width + 1}} {value}" for name, value in v.headers]
    lines.append(f"{'Backup:':<{width + 1}} {v.account} {v.gmail_id}, {v.date or 'date unknown'}")
    if v.labels:
        lines.append(f"{'Labels:':<{width + 1}} {', '.join(v.labels)}")
    if v.offload:
        lines.append(
            f"{'Offload:':<{width + 1}} {v.offload.rule}, batch {v.offload.batch}; bring it back "
            f"with: mailcellar restore {v.account} --id {v.gmail_id}"
        )
    if v.hold:
        lines.append(f"{'Hold:':<{width + 1}} {v.hold}")
    lines += ["", v.body or "(no text)"]
    if v.truncated:
        lines += ["", f"[cut at {len(v.body):,} characters: --max-chars 0 shows it all]"]
    if v.attachments:
        lines += ["", "Attachments (save one with --part N --to FILE):"]
        lines += [
            f"  {a.index}  {a.filename or '(no name)'}  {a.mime_type}, {human_size(a.size)}"
            + (", inline" if a.inline else "")
            for a in v.attachments
        ]
    return "\n".join(lines)


def as_dict(v: MessageView) -> dict:
    """
    The message as JSON's fields: search --format json's account, id, date,
    path and offloaded, and the rest of the view.
    """
    return {
        "account": v.account,
        "id": v.gmail_id,
        "date": v.date,
        "path": str(v.path),
        "offloaded": {"rule": v.offload.rule, "batch": v.offload.batch} if v.offload else None,
        "hold": v.hold,
        "labels": list(v.labels),
        "headers": dict(v.headers),
        "body": v.body,
        "truncated": v.truncated,
        "attachments": [
            {
                "index": a.index,
                "filename": a.filename,
                "type": a.mime_type,
                "size": a.size,
                "inline": a.inline,
            }
            for a in v.attachments
        ],
    }


def render_json(v: MessageView) -> str:
    return json.dumps(as_dict(v), ensure_ascii=False)

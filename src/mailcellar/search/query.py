"""
query: what a search finds, and how a result reads.

A query is words, all of which must be found, in the sender, recipients,
subject or body, whole words with diacritics ignored:

    invoice 2024            both words
    "quarterly figures"     the phrase
    from:alex to:example.org subject:invoice     in that field only
    invoice OR receipt      either word
    -newsletter             without the word
    report*                 words starting with "report"

It is translated to SQLite FTS5's syntax by fts_query(), so punctuation in a
word (an address, a hyphen) never breaks the query.
"""

import json
import logging
import re
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from mailcellar.backup import sidecar

logger = logging.getLogger(__name__)

FIELDS = {"from": "sender", "to": "recipients", "subject": "subject"}
ORDERS = ("date", "relevance")  # newest first; best matches first
# bm25() weights for the indexed columns, in the index's order: sender,
# recipients, subject, body. A match in the subject or sender counts most.
WEIGHTS = (5.0, 2.0, 8.0, 1.0)
_TERM_RE = re.compile(r'(-?)(?:(from|to|subject):)?("[^"]*"?|[^\s"]+)', re.I)


class QueryError(ValueError):
    pass


# ── decisions ────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Phrase:
    """One word or quoted phrase of a query."""

    text: str  # as written, quotes and a trailing * removed
    column: str = ""  # an indexed column it is limited to; "" for any
    prefix: bool = False  # word*: matches the start of words


@dataclass(frozen=True)
class Query:
    """
    A parsed query: every group must match, any phrase within a group will
    do (OR), and none of the excluded phrases may.
    """

    groups: tuple[tuple[Phrase, ...], ...]
    excluded: tuple[Phrase, ...] = ()


def _phrase(value: str, column: str) -> Phrase | None:
    """One word or quoted phrase; None if it has no letters or digits."""
    quoted = value.startswith('"')
    inner = value.strip('"')
    prefix = not quoted and len(inner) > 1 and inner.endswith("*")
    inner = inner.rstrip("*") if prefix else inner
    if not re.search(r"\w", inner):
        return None
    return Phrase(inner, column, prefix)


def parse(query: str) -> Query:
    """A query's phrases (see the module docstring). Raises QueryError."""
    query = query.replace("\x00", " ")  # FTS5 reads a NUL as the end of the query
    groups: list[list[Phrase]] = []
    excluded: list[Phrase] = []
    join = False
    for m in _TERM_RE.finditer(query):
        negated, field, value = m.groups()
        if not negated and not field and value == "OR":
            join = bool(groups)
            continue
        phrase = _phrase(value, FIELDS[field.lower()] if field else "")
        if phrase is None:
            join = False
        elif negated:
            excluded.append(phrase)
            join = False
        elif join:
            groups[-1].append(phrase)
            join = False
        else:
            groups.append([phrase])
    if not groups:
        raise QueryError(
            'say what to look for: a word, a "phrase", or from:, to: or subject: and a word'
            + (" (a query can't only leave words out)" if excluded else "")
        )
    return Query(tuple(tuple(g) for g in groups), tuple(excluded))


def _fts_phrase(phrase: Phrase) -> str:
    quoted = '"' + phrase.text.replace('"', '""') + '"' + (" *" if phrase.prefix else "")
    return f"{phrase.column} : {quoted}" if phrase.column else quoted


def to_fts(query: Query) -> str:
    """The FTS5 MATCH expression for a parsed query."""
    groups = [[_fts_phrase(p) for p in g] for g in query.groups]
    expr = " AND ".join(g[0] if len(g) == 1 else "(" + " OR ".join(g) + ")" for g in groups)
    if query.excluded:
        expr = f"({expr}) NOT ({' OR '.join(_fts_phrase(p) for p in query.excluded)})"
    return expr


def fts_query(query: str) -> str:
    """The FTS5 MATCH expression for a query (see the module docstring). Raises QueryError."""
    return to_fts(parse(query))


@dataclass(frozen=True)
class Hit:
    account: str
    gmail_id: str
    path: str  # relative to the account's backup folder
    internal_date: int  # ms UTC
    sender: str
    subject: str


@dataclass(frozen=True)
class Offload:
    """An offloaded message's batch and rule (not restored since)."""

    batch: str
    rule: str


def keep(
    hits: list[Hit],
    offloads: dict[tuple[str, str], Offload],
    offloaded_only: bool = False,
    rules=(),
    batches=(),
) -> list[Hit]:
    """
    The hits that are offloaded, when asked; by rule and by batch (any of
    each), which implies offloaded. Pure.
    """
    if not (offloaded_only or rules or batches):
        return list(hits)
    out = []
    for h in hits:
        o = offloads.get((h.account, h.gmail_id))
        if o is None or (rules and o.rule not in rules) or (batches and o.batch not in batches):
            continue
        out.append(h)
    return out


def _date(hit: Hit) -> str:
    return datetime.fromtimestamp(hit.internal_date / 1000, UTC).strftime("%Y-%m-%d")


def _path(hit: Hit, folder: Path | None) -> Path:
    return folder / hit.path if folder else Path(hit.path)


def render(hit: Hit, folder: Path | None, offload: Offload | None) -> list[str]:
    """
    A result's lines: date and sender; subject; file; how to read it; if
    offloaded, how to restore it.
    """
    date, path = _date(hit), _path(hit, folder)
    lines = [
        f"{date}  {hit.sender or '(no sender)'}",
        f"            {hit.subject or '(no subject)'}",
        f"            {path}",
        f"            read it with: mailcellar show {hit.account} {hit.gmail_id}",
    ]
    if offload:
        lines.append(
            f"            offloaded ({offload.rule}, batch {offload.batch}); bring it back with: "
            f"mailcellar restore {hit.account} --id {hit.gmail_id}"
        )
    return lines


def render_tsv(hit: Hit, folder: Path | None, offload: Offload | None) -> str:
    """
    A result as one tab-separated line: date, sender, subject, account, Gmail
    ID, file, offload rule, offload batch (both empty if not offloaded). Tabs
    and line breaks in the sender and subject become spaces.
    """
    fields = [
        _date(hit),
        re.sub(r"\s", " ", hit.sender),
        re.sub(r"\s", " ", hit.subject),
        hit.account,
        hit.gmail_id,
        str(_path(hit, folder)),
        offload.rule if offload else "",
        offload.batch if offload else "",
    ]
    return "\t".join(fields)


def hit_fields(hit: Hit, folder: Path | None, offload: Offload | None) -> dict:
    """A result's fields for JSON: those of render_tsv()."""
    return {
        "date": _date(hit),
        "sender": hit.sender,
        "subject": hit.subject,
        "account": hit.account,
        "id": hit.gmail_id,  # the backup's ID: Gmail's, or an IMAP account's
        "path": str(_path(hit, folder)),
        "offloaded": {"rule": offload.rule, "batch": offload.batch} if offload else None,
    }


def render_json(hit: Hit, folder: Path | None, offload: Offload | None) -> str:
    """A result as one JSON object on one line (hit_fields)."""
    return json.dumps(hit_fields(hit, folder, offload), ensure_ascii=False)


# ── reading ──────────────────────────────────────────────────────────────────


def find(
    con: sqlite3.Connection,
    match: str,
    accounts: list[str],
    after_ms: int | None = None,
    before_ms: int | None = None,
    order: str = "date",
) -> list[Hit]:
    """
    Every indexed message of the accounts that matches: newest first, or by
    "relevance", best first by bm25() with WEIGHTS, then newest first.
    """
    if order not in ORDERS:
        raise ValueError(f"order must be one of {ORDERS}, not {order!r}")
    sql = [
        """SELECT d.account, d.gmail_id, d.path, d.internal_date, d.sender, d.subject
           FROM text JOIN docs d ON d.doc = text.rowid
           WHERE text MATCH ?""",
        f"AND d.account IN ({', '.join('?' * len(accounts))})",
    ]
    params: list = [match, *accounts]
    if after_ms is not None:
        sql.append("AND d.internal_date >= ?")
        params.append(after_ms)
    if before_ms is not None:
        sql.append("AND d.internal_date < ?")
        params.append(before_ms)
    rank = f"bm25(text, {', '.join(map(str, WEIGHTS))}), " if order == "relevance" else ""
    sql.append(f"ORDER BY {rank}d.internal_date DESC, d.gmail_id")
    return [Hit(*row) for row in con.execute(" ".join(sql), params)]


def read_offloads(folder: Path, account: str) -> dict[tuple[str, str], Offload]:
    """The backup's messages offloaded now (not restored since), from meta.sqlite, read-only."""
    path = sidecar.meta_path(folder)
    if not path.is_file():
        return {}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return {
            (account, gid): Offload(batch, rule)
            for gid, batch, rule in con.execute(
                "SELECT gmail_id, batch, rule FROM offloaded WHERE restored_ms IS NULL"
            )
        }
    except sqlite3.Error as exc:
        logger.warning(f"{path}: cannot read what was offloaded ({exc}); run mailcellar meta")
        return {}
    finally:
        con.close()

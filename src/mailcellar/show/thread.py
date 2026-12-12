"""
thread: one conversation from a backup, oldest first, for `show --thread`
and the MCP server's read_thread.

members() reads, read-only, which messages meta.sqlite puts in the thread,
and read() loads them as view.load() does. chosen() and share() are pure:
which messages to show and where to cut their bodies, so that the whole
thread's bodies fit one budget. The renderers turn the result into text or
JSON. A thread is one account's: Gmail's thread IDs and those mailcellar
derives over IMAP (imap.thread_of) differ, so a conversation backed up in
two accounts is two threads. Quoted text in replies is kept as it is.
"""

import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from mailcellar.backup import sidecar
from mailcellar.show.view import MessageView, NotFound, cut, load, view
from mailcellar.show.view import as_dict as message_dict
from mailcellar.show.view import render_text as message_text

MIN_SHARE = 1_000  # a body in a thread is cut no shorter than this, unless the budget is


# ── reading ──────────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Members:
    """The messages meta.sqlite puts in one thread, oldest first."""

    thread_id: str  # "" when meta.sqlite records none for the message asked about
    ids: tuple[str, ...]
    alone: str = ""  # why the message asked about is shown on its own, when it is
    asked: str = ""  # the message asked about, kept in view; "" if asked by thread ID


def members(folder: Path, account: str, gmail_id: str = "", thread_id: str = "") -> Members:
    """
    The thread of `gmail_id`, or the thread `thread_id`, from meta.sqlite,
    read-only; a restored message's old ID is left out, as the reports
    leave it out. A message meta.sqlite records no thread for is a thread
    of one. NotFound for a thread_id it doesn't hold, a restored message's
    old ID (naming its new one), and a meta.sqlite it can't read.
    """
    if not (gmail_id or thread_id):
        raise NotFound("give a message ID or a thread ID")
    path = sidecar.meta_path(folder)
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True) if path.is_file() else None
    try:
        old = sidecar.superseded_ids(folder)
        if gmail_id in old:
            (new_id,) = con.execute(
                "SELECT new_id FROM restored WHERE source_id = ? AND target = '' "
                "AND new_id != source_id",
                (gmail_id,),
            ).fetchone()
            raise NotFound(
                f"{gmail_id} was restored and is in {account}'s backup as {new_id} now: "
                "read its thread by that ID"
            )
        if gmail_id:
            row = None
            if con is not None:
                row = con.execute(
                    "SELECT thread_id FROM messages WHERE gmail_id = ?", (gmail_id,)
                ).fetchone()
            if row is None:
                return Members(
                    "",
                    (gmail_id,),
                    f"{gmail_id} isn't in {account}'s meta.sqlite yet, so its thread isn't "
                    "known: mailcellar meta records it",
                    gmail_id,
                )
            if not row[0]:
                return Members(
                    "",
                    (gmail_id,),
                    f"{account}'s meta.sqlite records no thread for {gmail_id}: it was gone from "
                    "its mailbox before meta recorded one",
                    gmail_id,
                )
            thread_id = row[0]
        rows = []
        if con is not None:
            rows = con.execute(
                "SELECT gmail_id FROM messages WHERE thread_id = ? "
                "ORDER BY internal_date, gmail_id",
                (thread_id,),
            ).fetchall()
    except sqlite3.Error as exc:
        raise NotFound(f"{path}: cannot read threads ({exc}); run mailcellar meta") from exc
    finally:
        if con is not None:
            con.close()
    ids = tuple(gid for (gid,) in rows if gid not in old)
    if not ids:
        raise NotFound(
            f"no thread {thread_id} in {account}'s meta.sqlite (search gives thread IDs)"
        )
    return Members(thread_id, ids, asked=gmail_id)


# ── deciding ─────────────────────────────────────────────────────────────────


def chosen(count: int, budget: int, keep: int | None = None) -> tuple[int, ...]:
    """
    Which of a thread's `count` messages to show, by position, oldest
    first: all of them when each can have MIN_SHARE of the budget (0: no
    budget); else the one at `keep` (the message asked about), the first,
    and the newest that can, in that order of need. Pure.
    """
    room = max(budget // MIN_SHARE, 1) if budget else count
    if count <= room:
        return tuple(range(count))
    picks = dict.fromkeys(p for p in (keep, 0) if p is not None)
    for position in range(count - 1, -1, -1):
        if len(picks) >= room:
            break
        picks.setdefault(position)
    return tuple(sorted(list(picks)[:room]))


def share(lengths: Sequence[int], budget: int) -> int:
    """
    Where to cut each body so that together they fit the budget: the
    largest cut that does, so a short body leaves its unused share to the
    long ones. 0 when they fit uncut, or there is no budget. Pure.
    """
    if not budget or sum(lengths) <= budget:
        return 0
    left = budget
    ordered = sorted(lengths)
    for i, length in enumerate(ordered):
        even = left // (len(ordered) - i)
        if length > even:
            return max(even, 1)
        left -= length
    return 0  # not reached: the lengths sum to more than the budget


# ── the thread ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ThreadView:
    account: str
    thread_id: str  # "" when the message has none recorded, and is shown alone
    ids: tuple[str, ...]  # every message meta.sqlite puts in the thread, oldest first
    shown: tuple[MessageView, ...]  # oldest first
    left_out: tuple[str, ...]  # readable messages not shown, to fit the budget
    missing: tuple[tuple[str, str], ...]  # (ID, why) for messages the backup can't give
    alone: str = ""  # why the message is shown on its own, when it is


def read(folder: Path, account: str, found: Members, budget: int, now_ms: int) -> ThreadView:
    """
    The thread's messages, read-only, the bodies of those shown together
    within `budget` characters (0: no limit). A message whose file is gone
    is counted in `missing`, with why.
    """
    stored, missing = [], []
    for gid in found.ids:
        try:
            stored.append(load(folder, account, gid, now_ms))
        except NotFound as exc:
            missing.append((gid, str(exc)))
    if not stored and found.alone:
        raise NotFound(missing[0][1])
    keep = next((i for i, s in enumerate(stored) if s.gmail_id == found.asked), None)
    picks = chosen(len(stored), budget, keep)
    views = [view(stored[i]) for i in picks]
    at = share([len(v.body) for v in views], budget)
    return ThreadView(
        account,
        found.thread_id,
        found.ids,
        tuple(cut(v, at) for v in views),
        tuple(s.gmail_id for i, s in enumerate(stored) if i not in picks),
        tuple(missing),
        found.alone,
    )


# ── rendering ────────────────────────────────────────────────────────────────


def note(t: ThreadView) -> str:
    """What a reader should know about what isn't shown, in sentences; "" if nothing."""
    said = [t.alone] if t.alone else []
    if t.left_out:
        n = len(t.left_out)
        said.append(
            f"{n:,} {'message is' if n == 1 else 'messages are'} left out to fit the bodies "
            "in the limit; left_out lists them, oldest first"
        )
    if t.missing:
        n = len(t.missing)
        said.append(
            f"{n:,} {'message' if n == 1 else 'messages'} in the thread can't be read from the "
            "backup; missing says why"
        )
    return "; ".join(said) + ("." if said else "")


def as_dict(t: ThreadView) -> dict:
    out = {
        "account": t.account,
        "thread_id": t.thread_id or None,
        "messages": len(t.ids),
        "shown": len(t.shown),
        "thread": [message_dict(v) for v in t.shown],
        "left_out": list(t.left_out),
        "missing": [{"id": gid, "why": why} for gid, why in t.missing],
    }
    if said := note(t):
        out["note"] = said
    return out


def render_json(t: ThreadView) -> str:
    return json.dumps(as_dict(t), ensure_ascii=False)


def render_text(t: ThreadView) -> str:
    """The thread for a terminal: each message as show prints it, and what isn't shown."""
    head = f"Thread {t.thread_id}" if t.thread_id else "No thread recorded"
    n = len(t.ids)
    lines = [f"{head}: {n:,} {'message' if n == 1 else 'messages'}, {len(t.shown):,} shown"]
    if t.alone:
        lines.append(t.alone)
    by_id = {v.gmail_id: v for v in t.shown}
    why = dict(t.missing)
    run: list[str] = []

    def skipped() -> list[str]:
        if not run:
            return []
        k = len(run)
        what = "message is" if k == 1 else "messages are"
        return [
            "",
            f"[{k:,} {what} left out to fit --max-chars; show {t.account} ID reads one: "
            f"{', '.join(run)}]",
        ]

    for position, gid in enumerate(t.ids, 1):
        if gid in by_id or gid in why:
            lines += skipped()
            run.clear()
        if gid in by_id:
            lines += ["", f"── {position} of {n} ──", message_text(by_id[gid])]
        elif gid in why:
            lines += ["", f"── {position} of {n} ──", f"[{why[gid]}]"]
        else:
            run.append(gid)
    lines += skipped()
    return "\n".join(lines)

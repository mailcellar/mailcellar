"""
filters: the search operators answered from meta.sqlite rather than the
index (query.FILTERS): label:, has:attachment, filename:, cc:, list: and
is:bulk.

read() opens the backups' meta.sqlite files read-only and finds, for each
operator, the messages it holds for; keep() is pure and narrows the hits.
Mail that meta.sqlite hasn't recorded can't match an operator, left out
or not, so keep() counts it rather than guessing.
"""

from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

from mailcellar.backup import sidecar
from mailcellar.report import bulk
from mailcellar.report.db import open_sidecars
from mailcellar.search.query import Filter, Hit

Key = tuple[str, str]  # (account, gmail_id)


@dataclass(frozen=True)
class Found:
    """What read() found: the messages meta.sqlite has, and those each operator holds for."""

    recorded: frozenset[Key]
    holds: dict[tuple[str, str], frozenset[Key]]  # (kind, value) → messages


# ── decisions ────────────────────────────────────────────────────────────────


def contains(text: str, value: str) -> bool:
    """Whether value is part of text, ignoring case."""
    return value.casefold() in text.casefold()


def keep(hits: list[Hit], filters: Iterable[Filter], found: Found) -> tuple[list[Hit], int]:
    """
    (the hits every filter holds for, how many hits meta.sqlite hasn't
    recorded). A left-out filter holds for what the filter doesn't. Pure.
    """
    filters = tuple(filters)
    if not filters:
        return list(hits), 0
    kept, unrecorded = [], 0
    for hit in hits:
        key = (hit.account, hit.gmail_id)
        if key not in found.recorded:
            unrecorded += 1
        elif all((key in found.holds[(f.kind, f.value)]) != f.negated for f in filters):
            kept.append(hit)
    return kept, unrecorded


# ── reading ──────────────────────────────────────────────────────────────────


def _label(con, i: int, value: str) -> set[str]:
    """Messages with a label whose name holds value; a label not in the catalogue goes by ID."""
    names = dict(con.execute(f"SELECT label_id, name FROM s{i}.labels"))
    used = [lid for (lid,) in con.execute(f"SELECT DISTINCT label_id FROM s{i}.message_labels")]
    wanted = [lid for lid in used if contains(names.get(lid, lid), value)]
    if not wanted:
        return set()
    marks = ", ".join("?" * len(wanted))
    sql = f"SELECT gmail_id FROM s{i}.message_labels WHERE label_id IN ({marks})"
    return {gid for (gid,) in con.execute(sql, wanted)}


def _rows_holding(con, sql: str, value: str) -> set[str]:
    """The gmail_ids of rows (gmail_id, text, ...) whose text columns hold value."""
    return {gid for gid, *texts in con.execute(sql) if any(contains(t, value) for t in texts)}


def _holds(con, i: int, kind: str, value: str) -> set[str]:
    """The messages of sidecar s{i} an operator holds for (all but is:bulk)."""
    if kind == "label":
        return _label(con, i, value)
    if kind == "has":
        sql = f"SELECT DISTINCT gmail_id FROM s{i}.attachments WHERE inline = 0"
        return {gid for (gid,) in con.execute(sql)}
    if kind == "filename":
        sql = f"SELECT gmail_id, filename FROM s{i}.attachments WHERE filename != ''"
        return _rows_holding(con, sql, value)
    if kind == "cc":
        sql = f"SELECT gmail_id, address, name FROM s{i}.recipients WHERE kind = 'cc'"
        return _rows_holding(con, sql, value)
    if kind == "list":
        sql = f"SELECT gmail_id, list_id FROM s{i}.messages WHERE list_id != ''"
        return _rows_holding(con, sql, value)
    raise ValueError(f"unknown operator {kind!r}")


def read(folders: dict[str, Path], filters: Iterable[Filter]) -> Found:
    """
    What the filters need from the accounts' meta.sqlite files, read-only. A
    backup without one has nothing recorded. Raises report.db.AnalyticsError
    for a meta.sqlite from another version.
    """
    wanted = {(f.kind, f.value) for f in filters}
    with_meta = [f for f in folders.values() if sidecar.meta_path(f).is_file()]
    if not wanted or not with_meta:
        return Found(frozenset(), {k: frozenset() for k in wanted})
    con, accounts = open_sidecars(with_meta)
    try:
        # all_messages leaves out a restored message's old ID, as bm does; one an
        # index not yet brought up to date still holds counts as unrecorded
        recorded = set(con.execute("SELECT account, gmail_id FROM all_messages"))
        holds: dict[tuple[str, str], frozenset[Key]] = {}
        for kind, value in wanted:
            if kind == "is":  # the bulk report's own test, over all the accounts at once
                bulk.prepare_messages(con, accounts)
                rows = con.execute(f"SELECT account, gmail_id FROM bm WHERE {bulk.BULK_SIGNAL}")
                holds[(kind, value)] = frozenset(rows)
            else:
                holds[(kind, value)] = frozenset(
                    (account, gid)
                    for i, account in enumerate(accounts)
                    for gid in _holds(con, i, kind, value)
                )
        return Found(frozenset(recorded), holds)
    finally:
        con.close()

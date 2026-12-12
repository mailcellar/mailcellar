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

and operators answered from meta.sqlite rather than the index (FILTERS),
each of which can be left out with -: label:receipts, has:attachment,
filename:pdf, cc:alex, list:example.org, is:bulk. A query needs a word or
an operator that isn't left out.

Words are translated to SQLite FTS5's syntax by to_fts(), so punctuation
in a word (an address, a hyphen) never breaks the query.
"""

import json
import logging
import re
import sqlite3
import unicodedata
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from mailcellar.backup import sidecar
from mailcellar.search import index

logger = logging.getLogger(__name__)

FIELDS = {"from": "sender", "to": "recipients", "subject": "subject"}
# Operators answered from meta.sqlite, with the one value each takes where it takes one.
FILTERS = {
    "label": None,
    "has": "attachment",
    "filename": None,
    "cc": None,
    "list": None,
    "is": "bulk",
}
ORDERS = ("date", "relevance")  # newest first; best matches first
# bm25() weights for the indexed columns, in the index's order: sender,
# recipients, subject, body. A match in the subject or sender counts most.
WEIGHTS = (5.0, 2.0, 8.0, 1.0)
_TERM_RE = re.compile(
    r'(-?)(?:(from|to|subject|label|has|filename|cc|list|is):)?("[^"]*"?|[^\s"]+)', re.I
)
_WORD_RE = re.compile(r"[^\W_]+")  # what unicode61 counts as a word, near enough
SNIPPET_WIDTH = 160  # characters of a result's body shown around the words found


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
class Filter:
    """An operator answered from meta.sqlite: label:receipts, -has:attachment."""

    kind: str  # a key of FILTERS
    value: str  # lower case
    negated: bool = False


@dataclass(frozen=True)
class Query:
    """
    A parsed query: every group must match, any phrase within a group will
    do (OR), none of the excluded phrases may, and every filter must hold.
    """

    groups: tuple[tuple[Phrase, ...], ...]
    excluded: tuple[Phrase, ...] = ()
    filters: tuple[Filter, ...] = ()


def _phrase(value: str, column: str) -> Phrase | None:
    """One word or quoted phrase; None if it has no letters or digits."""
    quoted = value.startswith('"')
    inner = value.strip('"')
    prefix = not quoted and len(inner) > 1 and inner.endswith("*")
    inner = inner.rstrip("*") if prefix else inner
    if not re.search(r"\w", inner):
        return None
    return Phrase(inner, column, prefix)


def _filter(kind: str, value: str, negated: bool) -> Filter:
    """One operator and its value. Raises QueryError."""
    value = value.strip('"').strip().lower()
    wanted = FILTERS[kind]
    if wanted and value != wanted:
        raise QueryError(f"{kind}: takes {wanted}, as in {kind}:{wanted}")
    if not value:
        raise QueryError(f"{kind}: needs something to look for, as in {kind}:example")
    if "*" in value:
        raise QueryError(f"{kind}: finds what contains its value already, so leave out the *")
    return Filter(kind, value, negated)


def parse(query: str) -> Query:
    """A query's phrases and operators (see the module docstring). Raises QueryError."""
    query = query.replace("\x00", " ")  # FTS5 reads a NUL as the end of the query
    groups: list[list[Phrase]] = []
    excluded: list[Phrase] = []
    filters: list[Filter] = []
    join = after_filter = False
    for m in _TERM_RE.finditer(query):
        negated, field, value = m.groups()
        field = field.lower() if field else ""
        if not negated and not field and value == "OR":
            if after_filter:
                raise QueryError("OR goes between words, not operators such as label:")
            join = bool(groups)
            continue
        if field in FILTERS:
            if join:
                raise QueryError("OR goes between words, not operators such as label:")
            filters.append(_filter(field, value, bool(negated)))
            after_filter = True
            continue
        after_filter = False
        phrase = _phrase(value, FIELDS[field] if field else "")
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
    if not groups and not any(not f.negated for f in filters):
        raise QueryError(
            'say what to look for: a word, a "phrase", from:, to: or subject: and a word, '
            "or an operator such as label:receipts or has:attachment"
            + (" (a query can't only leave things out)" if excluded or filters else "")
        )
    return Query(tuple(tuple(g) for g in groups), tuple(excluded), tuple(filters))


def _fts_phrase(phrase: Phrase) -> str:
    quoted = '"' + phrase.text.replace('"', '""') + '"' + (" *" if phrase.prefix else "")
    return f"{phrase.column} : {quoted}" if phrase.column else quoted


def to_fts(query: Query) -> str:
    """The FTS5 MATCH expression for a parsed query's words; "" if it has none."""
    if not query.groups:
        return ""
    groups = [[_fts_phrase(p) for p in g] for g in query.groups]
    expr = " AND ".join(g[0] if len(g) == 1 else "(" + " OR ".join(g) + ")" for g in groups)
    if query.excluded:
        expr = f"({expr}) NOT ({' OR '.join(_fts_phrase(p) for p in query.excluded)})"
    return expr


def fts_query(query: str) -> str:
    """The FTS5 MATCH expression for a query (see the module docstring). Raises QueryError."""
    return to_fts(parse(query))


def fts_terms(query: Query) -> tuple[str, str]:
    """
    (what must match, what mustn't) as FTS5 expressions for find(). With
    words, the first holds both; without, the second holds the words left out.
    """
    if query.groups:
        return to_fts(query), ""
    return "", " OR ".join(_fts_phrase(p) for p in query.excluded)


# ── snippets ─────────────────────────────────────────────────────────────────


def fold(word: str) -> str:
    """A word as the index's tokenizer (unicode61 remove_diacritics 2) compares it."""
    decomposed = unicodedata.normalize("NFD", word)  # not NFKD: ﬁ and ² stay as they are
    lowered = "".join(c for c in decomposed if not unicodedata.combining(c)).lower()  # ß stays
    return lowered.replace("ς", "σ")  # unicode61 folds a final sigma


def tokens(text: str) -> list[tuple[str, int, int]]:
    """The words of a text, folded, with where each starts and ends in it."""
    return [(fold(m.group()), m.start(), m.end()) for m in _WORD_RE.finditer(text)]


def _matches(words: list[str], phrase: Phrase) -> list[int]:
    """Where in words a phrase starts: its words consecutive, the last a prefix for word*."""
    want = [w for w, _, _ in tokens(phrase.text)]
    if not want:
        return []
    n, out = len(want), []
    for i in range(len(words) - n + 1):
        if words[i : i + n - 1] == want[:-1] and (
            words[i + n - 1].startswith(want[-1]) if phrase.prefix else words[i + n - 1] == want[-1]
        ):
            out.append(i)
    return out


def _cut(text: str, start: int, end: int, keep: tuple[int, int] | None = None) -> str:
    """
    text[start:end], its ends moved to word boundaries where that keeps
    text[keep[0]:keep[1]], with "…" for what was dropped.
    """
    first, last = keep or (end, start)
    if start > 0 and not text[start - 1].isspace():
        space = text.find(" ", start, first)
        start = space + 1 if space != -1 else start
    if end < len(text) and not text[end].isspace():
        space = text.rfind(" ", max(start, last), end)
        end = space if space != -1 else end
    body = " ".join(text[start:end].split())
    return ("…" if start > 0 else "") + body + ("…" if end < len(text) else "")


def snippet(text: str, query: Query, width: int = SNIPPET_WIDTH) -> str:
    """
    The part of a body, about width characters, that holds the most of the
    query's words, phrases whole: plain text, "…" where text was cut. Words
    limited to from:, to: or subject:, and words left out, don't count. The
    opening when none is found. Pure.
    """
    text = " ".join(text.split())
    if len(text) <= width:
        return text
    found = tokens(text)
    words = [w for w, _, _ in found]
    hits: list[tuple[int, int, int]] = []  # (start, end, term) in text
    phrases = [p for g in query.groups for p in g if not p.column]
    for term, phrase in enumerate(phrases):
        n = max(len(tokens(phrase.text)), 1)
        hits += [(found[i][1], found[i + n - 1][2], term) for i in _matches(words, phrase)]
    if not hits:
        return _cut(text, 0, width)
    hits.sort()
    best, best_count = (hits[0][0], hits[0][1]), 0
    counts: dict[int, int] = {}
    furthest: deque[int] = deque()  # of hits lo..i, those ending after all later ones
    lo = 0
    for i, (_start, end, term) in enumerate(hits):  # windows of hits lo..i
        counts[term] = counts.get(term, 0) + 1
        while furthest and hits[furthest[-1]][1] <= end:
            furthest.pop()
        furthest.append(i)
        # drop the earliest hits until the window fits; a hit wider than width stands alone
        while lo < i and hits[furthest[0]][1] - hits[lo][0] > width:
            counts[hits[lo][2]] -= 1
            if not counts[hits[lo][2]]:
                del counts[hits[lo][2]]
            lo += 1
            if furthest[0] < lo:
                furthest.popleft()
        if len(counts) > best_count:
            best, best_count = (hits[lo][0], hits[furthest[0]][1]), len(counts)
    first, last = best
    lead = max(0, (width - (last - first)) // 3)  # some text before the first word found
    start = max(0, min(first - lead, len(text) - width))
    end = min(len(text), start + width)
    return _cut(text, start, end, (first, last if last <= end else first))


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


def render(
    hit: Hit, folder: Path | None, offload: Offload | None, snippet: str | None = None
) -> list[str]:
    """
    A result's lines: date and sender; subject; the snippet, if given; file;
    how to read it; if offloaded, how to restore it.
    """
    date, path = _date(hit), _path(hit, folder)
    lines = [
        f"{date}  {hit.sender or '(no sender)'}",
        f"            {hit.subject or '(no subject)'}",
        *([f"            {snippet}"] if snippet else []),
        f"            {path}",
        f"            read it with: mailcellar show {hit.account} {hit.gmail_id}",
    ]
    if offload:
        lines.append(
            f"            offloaded ({offload.rule}, batch {offload.batch}); bring it back with: "
            f"mailcellar restore {hit.account} --id {hit.gmail_id}"
        )
    return lines


def render_tsv(
    hit: Hit, folder: Path | None, offload: Offload | None, snippet: str | None = None
) -> str:
    """
    A result as one tab-separated line: date, sender, subject, account, Gmail
    ID, file, offload rule, offload batch (both empty if not offloaded),
    snippet. Tabs and line breaks in the sender and subject become spaces.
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
        snippet or "",  # whitespace already collapsed
    ]
    return "\t".join(fields)


def hit_fields(
    hit: Hit,
    folder: Path | None,
    offload: Offload | None,
    snippet: str | None = None,
    thread_id: str = "",
) -> dict:
    """A result's fields for JSON: those of render_tsv(), and its thread (null if unknown)."""
    fields = {
        "date": _date(hit),
        "sender": hit.sender,
        "subject": hit.subject,
        "account": hit.account,
        "id": hit.gmail_id,  # the backup's ID: Gmail's, or an IMAP account's
        "path": str(_path(hit, folder)),
        "offloaded": {"rule": offload.rule, "batch": offload.batch} if offload else None,
        "thread_id": thread_id or None,
    }
    if snippet is not None:
        fields["snippet"] = snippet
    return fields


def render_json(
    hit: Hit,
    folder: Path | None,
    offload: Offload | None,
    snippet: str | None = None,
    thread_id: str = "",
) -> str:
    """A result as one JSON object on one line (hit_fields)."""
    return json.dumps(hit_fields(hit, folder, offload, snippet, thread_id), ensure_ascii=False)


# ── reading ──────────────────────────────────────────────────────────────────


def find(
    con: sqlite3.Connection,
    match: str,
    accounts: list[str],
    after_ms: int | None = None,
    before_ms: int | None = None,
    order: str = "date",
    exclude: str = "",
) -> list[Hit]:
    """
    Every indexed message of the accounts that matches (every one when match
    is "") and doesn't match exclude: newest first, or by "relevance", best
    first by bm25() with WEIGHTS, then newest first (newest first without a match).
    """
    if order not in ORDERS:
        raise ValueError(f"order must be one of {ORDERS}, not {order!r}")
    columns = "d.account, d.gmail_id, d.path, d.internal_date, d.sender, d.subject"
    if match:
        sql = [f"SELECT {columns} FROM text JOIN docs d ON d.doc = text.rowid WHERE text MATCH ?"]
        params: list = [match]
    else:
        sql, params = [f"SELECT {columns} FROM docs d WHERE 1"], []
    sql.append(f"AND d.account IN ({', '.join('?' * len(accounts))})")
    params += accounts
    if exclude:
        sql.append("AND d.doc NOT IN (SELECT rowid FROM text WHERE text MATCH ?)")
        params.append(exclude)
    if after_ms is not None:
        sql.append("AND d.internal_date >= ?")
        params.append(after_ms)
    if before_ms is not None:
        sql.append("AND d.internal_date < ?")
        params.append(before_ms)
    by_rank = order == "relevance" and match
    rank = f"bm25(text, {', '.join(map(str, WEIGHTS))}), " if by_rank else ""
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


THREAD_CHUNK = 500  # IDs per query: well under SQLite's limit on parameters


def read_threads(folder: Path, account: str, ids: Iterable[str]) -> dict[tuple[str, str], str]:
    """
    The threads meta.sqlite records for these of the backup's messages,
    read-only; a message it records none for ('' or no row) is left out.
    """
    path = sidecar.meta_path(folder)
    wanted = list(dict.fromkeys(ids))
    if not wanted or not path.is_file():
        return {}
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        found = {}
        for i in range(0, len(wanted), THREAD_CHUNK):
            chunk = wanted[i : i + THREAD_CHUNK]
            found |= {
                (account, gid): thread
                for gid, thread in con.execute(
                    "SELECT gmail_id, thread_id FROM messages WHERE thread_id != '' "
                    f"AND gmail_id IN ({', '.join('?' * len(chunk))})",
                    chunk,
                )
            }
        return found
    except sqlite3.Error as exc:
        logger.warning(f"{path}: cannot read threads ({exc}); run mailcellar meta")
        return {}
    finally:
        con.close()


def read_snippet(hit: Hit, folder: Path, query: Query) -> str:
    """
    A result's snippet, from its .eml: the body as the index holds it. ""
    and a warning when the file can't be read.
    """
    path = folder / hit.path
    try:
        body = index.document(path.read_bytes()).body
    except Exception as exc:  # a damaged message mustn't fail the search
        logger.warning(f"Cannot read {path} for a snippet: {exc}")
        return ""
    return snippet(body, query)

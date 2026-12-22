---
name: empty-sentinel-lookups
description: mailcellar stores '' as "unknown" (meta.sqlite thread_id); check that no lookup can be keyed on '' and match every unknown row
metadata:
  type: project
---

meta.sqlite's `messages.thread_id` is `''` when unknown (schema comment in `backup/sidecar.py`;
`imap.thread_of` never returns `''` for that reason). Found 2026-12-12 reviewing threads
(`show/thread.py`, `members()`): with an empty ID the function fell through to
`WHERE thread_id = ''` and returned every unthreaded message as one "thread". The MCP
argument check stripped and refused empties; the CLI path (`show ACCOUNT "" --thread`) didn't.

**How to apply:** wherever code selects by a column that uses `''` as a sentinel (thread_id,
and any similar "'' if unknown" column), check every entry point (CLI and MCP) for an empty
or whitespace key, and probe it with a throwaway `sidecar.open_meta` folder in the scratchpad
(`upsert_message` needs `fields` of `""`, not `None`: the columns are NOT NULL).

**Superseded IDs, the same family (2026-12-12, re-review of the same branch):** code that
filters `sidecar.superseded_ids()` out of a lookup's result must also handle the key itself
being superseded. `members()` kept `asked` = an old restored ID, filtered it from `ids`, and
showed the thread without it, silently; a thread of one gave "no thread T". `show OLD_ID`
alone still loads it, so the ID is reachable. Probe: `record_restored(con, old, new, ...)`
then ask by `old`. Probe as a temporary test file in `tests/`, deleted afterwards: only
`tests/conftest.py` pins the data root and config folder, and a project hook refuses pytest
elsewhere. The Minnel bash guard blocks the literal text "DROP TABLE".

**A missing provider reads as Gmail (2026-12-22, checked at 89089cd).** `sidecar.provider()` and
`held_id_kind()` answer `gmail` when meta.sqlite records neither, and only `backup` and restore's
indexing record them. So a non-Gmail IMAP backup whose meta.sqlite was recreated (by `meta`, or
by a refused `backup`) is then refused by `backup` and by `restore` into its own account. For
any recovery step or code that creates meta.sqlite, probe it with the `server` fixture of
`tests/test_imap_backup.py`: move meta.sqlite aside, run the step, then `backup` and `restore`.

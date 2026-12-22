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

**A missing provider is worked out from the messages (2026-12-22).** `sidecar.provider()` and
`held_id_kind()` once answered `gmail` when meta.sqlite recorded neither, so a non-Gmail IMAP
backup whose meta.sqlite was recreated was refused by `backup` and by `restore` into its own
account. Now `id_kind_by_messages()` recomputes a sample of IDs from the `.eml` files; `gmail`
still means "no ID could be recomputed", which a server reporting inexact sizes also gives. For
any recovery step or code that creates meta.sqlite, probe it with the `server` fixture of
`tests/test_imap_backup.py`: move meta.sqlite aside, run the step, then `backup` and `restore`.

**Provider isn't ID kind (2026-12-22, checked at 2ad7acf).** Gmail over IMAP has provider `imap`
but ID kind `gmail`. Restore's check of the backup it indexes into (`--to`, `--from-mbox`,
`--from-folder`; now `mixing_problem()` in `restore/cli.py`) once compared providers, so it let
Gmail's IDs into a backup of header IDs, then recorded it as `gmail`. In any guard, compare
`sidecar.id_kind` with the signed-in mailbox's `id_kind`; probe with `as_gmail(server)` after a
header-ID backup, with meta.sqlite kept (`set_state(id_kind=None)`) and lost. A restore's
predicted IDs (`imap.appended_id`) don't get into a Gmail backup's index: `_index_new_ids` skips
an ID `message_details` can't find.

**A label ID the catalogue lacks reads as "no label" (2026-12-22, checked at c56a183).**
`holds.read_facts` inner-joins `message_labels` to `labels`, so an ID with no catalogue row isn't
unknown (which would hold) but absent. Restore once indexed new mail without touching the
catalogue: after a move between Gmail's routes, or when it created the label, a label hold missed
that mail until `backup`. It now calls `sidecar.add_to_label_catalogue`. Probe any code that writes
`message_labels` with a label hold and `holds.held(folder, now)`. `replace_label_catalogue` outside
a backup can itself drop a hold (it deletes names the mailbox doesn't list now): check mail held
before as well as the new mail.

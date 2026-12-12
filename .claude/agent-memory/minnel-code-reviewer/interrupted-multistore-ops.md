---
name: interrupted-multistore-ops
description: forget/undo and similar span msg-db, meta.sqlite and run folders; probe a retry after a crash between commits, and a selection where nothing moves
metadata:
  type: project
---

Operations that change several stores in turn (msg-db.sqlite via `gyb.prune`/`unprune`,
meta.sqlite, the run folder under `_forgotten/`, the hash chain) each commit separately, so
an interrupt between them leaves a mixed state that the next run must finish.

Found 2026-12-12 reviewing `forget --undo` restoring meta.sqlite details (`offload/forget.py`,
`undo()`, `restore_details()`):

- **Retry keyed on "what this step did".** `gyb.unprune` returns only the IDs it put back
  *now*; a rerun after a crash (or Ctrl-C during the per-message parse) gets `[]`, so every
  later step keyed on that list (meta rows, the `forgotten` DELETE) does nothing, and the
  final `rmtree` of the run folder destroys what the later steps needed. Fix shape: key later
  steps on the manifest's IDs now in the index, with an idempotent skip (`restorable`'s
  `in_meta`). Probe: monkeypatch the later step to raise `KeyboardInterrupt`, rerun, compare.
- **Nothing moved.** `gyb.prune` creates the run folder only when its manifest is non-empty.
  Code that writes beside the manifest (`write_details`) must handle a selection none of
  which is in the index (reachable after a forget stopped between the msg-db and meta
  commits). Probe: `forget.forget()` with an `Offloaded` whose ID isn't indexed.

**How to apply:** for any change to forget, undo, repair, prune or empty, list the commit
points in order, and for each gap ask what a rerun sees. Probe with a temporary test file in
`tests/` (only `tests/conftest.py` pins the data root), deleted afterwards. Don't `git stash`
the tree under review to compare against base: read the base code instead.

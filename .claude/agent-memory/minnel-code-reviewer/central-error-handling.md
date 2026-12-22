---
name: central-error-handling
description: Errors reported once in cli.main - check the commands that worked with the bad input before, and the sibling expanduser/TOML reads that bypass it
metadata:
  type: project
---

Found 2026-12-22 reviewing a7b0db5..cefe856 (`SettingsError`, caught in `cli.main`):

- **A shared step before every command can block one that never needed it.** `_make_data_root()`
  stopped ignoring a bad settings.toml, so `schedule remove` and `backup ACCOUNT --folder DIR`,
  which don't read the data root, were refused. The new test tried only commands that do read it.
- **Siblings bypass the shared helper.** `paths._path` turns `~nosuchuser` into an error, but each
  `Path(...).expanduser()` elsewhere (options, `cafile` in imap.toml) still gives a traceback. Grep
  `expanduser` and `tomllib.load` whenever one of them is fixed.

**How to apply:** run the same probe on old and new code: put the old `src` in the scratchpad with
`git archive`, then `PYTHONPATH=<old>/src uv run pytest tests/...`. The tests stay in the
checkout, so `tests/conftest.py` still pins the data root. This also shows that a new test fails
without its fix, and runs the suite for a commit in the middle of a branch.

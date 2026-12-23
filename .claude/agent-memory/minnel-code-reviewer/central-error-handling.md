---
name: central-error-handling
description: Errors reported once in cli.main - check the commands that worked with the bad input before, and new expanduser/TOML reads that bypass it
metadata:
  type: project
---

Found 2026-12-22 reviewing a7b0db5..cefe856 (`SettingsError`, caught in `cli.main`):

- **A shared step before every command can block one that never needed it.** `_make_data_root()`
  stopped ignoring a bad settings.toml, so `schedule remove` and `backup ACCOUNT --folder DIR`,
  which don't read the data root, were refused. The new test tried only commands that do read it.
- **Siblings bypass the shared helper.** `~nosuchuser` was an error in settings and a traceback in
  options and imap.toml's `cafile`. Since 2026-12-23 all go through `paths.expand_home`, the only
  `expanduser` in `src`, and `config_accounts` reports a bad accounts.toml. Grep `expanduser` and
  `tomllib.load` for new ones.
- **A newly caught error can turn silent.** `report health` drops a `GmailError` from
  `config_accounts`, so catching the bad TOML hid it until `token_rows` logged a warning. Check
  what each caller does with the new exception.

**How to apply:** run the same probe on old and new code: put the old `src` in the scratchpad with
`git archive`, then `PYTHONPATH=<old>/src uv run pytest tests/...`. The tests stay in the
checkout, so `tests/conftest.py` still pins the data root. This also shows that a new test fails
without its fix, and runs the suite for a commit in the middle of a branch.

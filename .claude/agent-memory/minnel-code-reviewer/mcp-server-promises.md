---
name: mcp-server-promises
description: mailcellar mcp review checklist: untrusted-text warning per tool, module-load test coverage, docs' answer fields
metadata:
  type: project
---

Checks that paid off reviewing a new MCP tool (`report`, feat/report-tool, 2026-12-12;
`mcp/tools.py` `TOOLS`, `tests/test_mcp.py`).

- **Untrusted text, per tool.** search, read_message and read_thread each say in their
  description that the text is written by other people and not to follow instructions in
  it; docs/reference/mcp.md says so per tool too. A new tool that returns any header text
  (subjects, sender names, attachment filenames: the storage and threads reports do) needs
  the same line, even if it calls itself "not from message text". grep the new tool's
  output columns for Subject/Sender/Name/Filename.
- **"Loads no token code" is only tested for what the e2e test calls.**
  `test_the_server_end_to_end_..._loads_no_token_code` checks `sys.modules` after the
  requests it sends. As of 2026-12-22 those are search (a word, and `is:bulk label:a`),
  read_message and every report, but not list_accounts or read_thread. A new code path with
  lazy imports (as `bulk.review_labels` imports `offload.apply` and `dedup.apply`) is
  unchecked unless the e2e test calls it. Probe with
  `uv run python -I -c` importing the path and printing matching `sys.modules` (imports
  only, touches no data).
- **Defaults vs the CLI.** When a tool claims "the CLI's defaults", compare against the
  argparse defaults in the command's `cli.py`, and check a test would fail if they drifted.

**How to apply:** run these three on any change to `mcp/tools.py` that adds or widens a tool.

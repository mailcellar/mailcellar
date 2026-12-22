---
name: sidecar-reading-patterns
description: Recurring pitfalls when code reads meta.sqlite through report.db.open_sidecars; check in any review touching sidecar reads, search operators or the MCP server
metadata:
  type: project
---

First noted 2026-12-12 (feat/search-operators, search/filters.py); rechecked against the code
2026-12-22.

- `report.db.open_sidecars` attaches each meta.sqlite as `s{i}` and builds
  views (`all_messages`, `all_message_labels`, ...) that drop a restored
  message's old ID (`restored.source_id` with `target = ''`, new_id differs).
  Code that queries `s{i}.messages` directly while also using a view-based
  helper (bulk.prepare_messages builds temp `bm` from `all_messages`) gets two
  different message sets. Ask which set each read uses.
- The search index leaves a restored message's old ID out when it is brought up
  to date (`sidecar.superseded_ids` in search/index.py). One not updated since the
  restore can still hold it: `filters.read` counts such an ID as unrecorded.
- MCP "loads no token code" is checked only for what the end-to-end test calls:
  see [[mcp-server-promises]].
- IMAP labels: special-use folders become Gmail system names (SENT, DRAFT,
  SPAM, TRASH via imap.SPECIAL / BY_NAME), so docs saying "label: matches a
  folder" need that caveat.

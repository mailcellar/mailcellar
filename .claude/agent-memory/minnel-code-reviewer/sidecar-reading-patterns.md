---
name: sidecar-reading-patterns
description: Recurring pitfalls when code reads meta.sqlite through report.db.open_sidecars; check in any review touching sidecar reads, search operators or the MCP server
metadata:
  type: project
---

Checked 2026-12-12 (feat/search-operators, search/filters.py).

- `report.db.open_sidecars` attaches each meta.sqlite as `s{i}` and builds
  views (`all_messages`, `all_message_labels`, ...) that drop a restored
  message's old ID (`restored.source_id` with `target = ''`, new_id differs).
  Code that queries `s{i}.messages` directly while also using a view-based
  helper (bulk.prepare_messages builds temp `bm` from `all_messages`) gets two
  different message sets. Ask which set each read uses.
- The search index (search/index.py) does not drop restored source IDs either,
  so a search can return both IDs of one restored file.
- MCP "loads no token code" is checked by
  test_the_server_end_to_end_speaks_only_protocol_on_stdout_and_loads_no_token_code
  with an `invoice` query only. A new code path in the MCP tools (e.g. is:bulk
  lazily importing dedup.apply/offload.apply via bulk.review_labels) is not
  covered unless that test's queries are extended. Verify by importing and
  listing sys.modules.
- IMAP labels: special-use folders become Gmail system names (SENT, DRAFT,
  SPAM, TRASH via imap.SPECIAL / BY_NAME), so docs saying "label: matches a
  folder" need that caveat.

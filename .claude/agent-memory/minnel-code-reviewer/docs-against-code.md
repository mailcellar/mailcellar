---
name: docs-against-code
description: Reviewing doc corrections - check absolute links to this repo's own headings, lists of exit statuses, and the same claim in other pages
metadata:
  type: project
---

Found 2026-12-22 reviewing a docs audit (6cc5b0a..89089cd):

- **Absolute links to our own pages.** The strict site build and a relative-link check skip
  `github.com/mailcellar/mailcellar/blob/main/X.md#anchor` and the site's own URLs. One stale
  SECURITY.md anchor was fixed in a workflow and left in a guide. Grep the old anchor
  everywhere, and compare every absolute self-link with the headings.
- **Exit status lists.** `docs/reference/stability.md` makes each command's page the promise,
  so "the exit status is 1 when ..." is read as complete. Compare with every `sys.exit` and
  `return 1` in the command.
- **One claim, several pages.** When a page is corrected, grep the others for the old claim
  (what `forget --deleted` protects was right in architecture.md, wrong in the dedup guide).
- **Recovery steps.** Run them, for an IMAP account too: see [[empty-sentinel-lookups]].

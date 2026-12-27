---
name: workflow-script-tests
description: Reviewing shell or awk inside a GitHub workflow and its test - mutate each branch of the script, feed it Markdown the changelog doesn't use yet
metadata:
  type: project
---

Found 2026-12-26 reviewing the step in `release.yml` that takes a version's notes from `CHANGELOG.md`:

- **Mutate each condition.** The test's sample passed with the "line after a blank line or
  heading" condition removed, because every such line in it was the first line or a list item.
- **Try forms the input doesn't use yet.** Running the whole changelog proves only today's
  Markdown. Numbered and `*` lists, tables, quotes and code blocks were joined into one line,
  with exit status 0.
- **Then try prose the wider pattern now matches.** Once numbered markers counted as list items, a
  wrapped line starting `7. Accounts` (the end of "defaults to 7.") kept its break. The changelog
  ends sentences in numbers, so only where the wrap falls prevents it.
- **How to probe.** The repo's hook blocks pytest from a scratch copy. Extract the `run: |` text,
  change it, and run it with `bash -e` in the scratchpad on the test's sample instead.
- **Relative links in release notes work:** GitHub points them at the tag (seen on v0.32.2).

See [[guard-hook-review]] for the hooks themselves.

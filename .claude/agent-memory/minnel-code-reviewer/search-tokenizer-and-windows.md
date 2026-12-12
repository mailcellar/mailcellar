---
name: search-tokenizer-and-windows
description: mailcellar search: probe Python re-implementations of FTS5 unicode61 against fts5vocab, and sliding windows over variable-length hits
metadata:
  type: project
---

Patterns seen reviewing `search/query.py` snippets (feat/search-snippets, 2026-12-12).

- **Re-implemented tokenizer vs FTS5.** The index uses `unicode61 remove_diacritics 2`. A
  Python `fold()` built on NFKD + `casefold()` diverged: unicode61 keeps `ß`, `ﬁ`, `²` and
  only lowercases `ǅ`; NFKD/casefold turn them into `ss`, `fi`, `2`, `dz`. NFD + strip
  combining + `lower()` matched every probe but one: unicode61 folds final `ς` to `σ` (both
  `σοφος` and `ΣΟΦΟΣ` index as `σοφοσ`), which `casefold()` did and `lower()` doesn't, so
  `lower()` needs `.replace("ς", "σ")` (found 2026-12-12 re-review). Include Greek in probes. Check any such code by inserting samples into
  an in-memory fts5 table and reading terms back through `fts5vocab(t, row)`; it takes seconds.
  **How to apply:** whenever code claims to compare words "as the index does", run that probe.

- **Sliding window over hits of varying length.** A two-pointer sweep sorted by start
  assumed every hit fits in the width. A quoted phrase longer than the width made the pointer
  run past the current hit (IndexError / KeyError on the counts dict), and the call sat outside
  the `read_snippet` try, so the whole search failed. **How to apply:** for any window code,
  try one hit longer than the window, a hit nested inside a longer one, and a hit at each end
  of the text. When a too-wide hit falls back to a cut, check the test pins a word-boundary
  end (a bare `endswith("…")` passes a mid-word cut).

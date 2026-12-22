---
name: guard-hook-review
description: Reviewing a Claude Code PreToolUse guard hook in this repo (e.g. .claude/hooks/pytest-in-tests.py) - worktree paths, text-lexing pitfalls, how to probe
metadata:
  type: project
---

Pitfalls found reviewing `.claude/hooks/pytest-in-tests.py` (reviewed 2026-12-12; the
rewrite those reviews led to landed as 5d56eae, and the hook's docstring lists the gaps it
leaves on purpose):

- **Worktrees.** The user works in desktop-app worktree sessions under `.claude/worktrees/<name>/`.
  There, per Claude Code's worktree docs ("What worktrees share with the main checkout"),
  `CLAUDE_PROJECT_DIR` is the main checkout and only the input JSON's `cwd` is the worktree. The
  same holds after `EnterWorktree`. Only `claude --worktree` sets it to the worktree. So a hook that
  builds paths from `CLAUDE_PROJECT_DIR` misjudges the worktree's own files. Probe with
  `cwd` = a path under `.claude/worktrees/`, and the reverse: a main-checkout `cwd` that cds into
  a worktree (a git root taken only from the starting cwd misses it).
- **Text lexing with shlex.** Newlines are whitespace to shlex, so `cd X\ncmd` is one segment.
  Heredoc bodies get parsed as commands. Quoting a word doesn't hide it (shlex strips the quotes).
  Probe all three, plus `grep`/`rg`/`git log` with the guarded word as a search pattern.
  A fix that turns newlines into `;` breaks backslash-newline continuation (`pytest \` then the
  path on the next line): strip `\\\n` first. With `punctuation_chars=True`, a run such as `);`,
  `)&&` or `;(` is one token, so a separator set of single operators misses it. `''` yields an
  empty token, so `token[0]` raises (macOS `sed -i ''` hits it).
- **Command position.** Shell keywords (`do`, `then`, `else`, `!`) start a segment, so a loop body
  hides the command. Wrappers have value-taking options (`nice -n 10`, `env -u X`); `uvx tool@ver`
  and `uv run --directory D` (changes cwd) are easy misses.
- **Path filters.** A "looks like a path" filter for option values must still fall back to the
  cwd check when every candidate was dropped (`cd scratch && pytest --color yes`).
- **Interpreter.** `#!/usr/bin/env python3` may resolve to macOS's /usr/bin/python3 (3.9). PEP 604
  annotations then crash at def time. Any exit other than 0 or 2 is a non-blocking error, so the
  guard silently fails open. Probe with `PY=/usr/bin/python3`, and probe any uncaught exception
  path (empty tokens, odd JSON) for the same reason.
- **Fail modes.** Malformed input JSON makes it exit 1, which fails open. Check the docs' "Exit code
  output" section rather than memory.

**How to apply:** the hook is live in the reviewer's own session. Write case lists as JSON with the
Write tool (escaping is simpler than in a shell), and drive the hook with a small scratchpad
script that pipes `{"tool_input":{"command":...},"cwd":...}` into it. Compare against the
committed version (`git show <commit>:<path>` into the scratchpad) to tell regressions from
pre-existing gaps.

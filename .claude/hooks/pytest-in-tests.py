#!/usr/bin/env python3
"""
PreToolUse hook for Bash: refuse pytest on a test outside tests/.

Only tests/conftest.py pins the data root and config folder to each test's
directory, so a test file elsewhere (the scratchpad, say) runs against the
real backups and tokens. Reads the tool call as JSON on stdin; exit 2 blocks
it and returns stderr to Claude. A tripwire for slips, not a sandbox: it
reads the command as text, so a command hidden in a variable or sh -c gets
past it.
"""

import json
import os
import shlex
import sys
from pathlib import Path

TAKES_VALUE = {"-m", "-k", "-p", "-o", "-c", "-n", "-W", "--rootdir", "--confcutdir"}
SEPARATORS = {"&&", "||", ";", "|", "&", "(", ")"}


def segments(command: str) -> list[list[str]]:
    lex = shlex.shlex(command, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    out, current, redirected = [], [], False
    try:
        for token in lex:
            if redirected:  # the file or descriptor a redirection names
                redirected = False
            elif token[0] in "<>" or token in ("&>", "&>>"):
                if current and current[-1].isdigit():
                    current.pop()  # the 2 of 2>&1
                redirected = True
            elif token in SEPARATORS:
                out.append(current)
                current = []
            else:
                current.append(token)
    except ValueError:
        return []  # unbalanced quotes: leave it to the shell
    return [*out, current]


def pytest_args(words: list[str]) -> list[str] | None:
    """The arguments after pytest in one segment, or None if it doesn't run pytest."""
    for i, word in enumerate(words):
        if Path(word).name in ("pytest", "py.test"):
            return words[i + 1 :]
        if word == "-m" and i + 1 < len(words) and words[i + 1] == "pytest":
            return words[i + 2 :]
    return None


def outside(args: list[str], cwd: Path, tests: Path) -> str | None:
    """The first test path outside tests/, or the directory pytest runs from."""
    paths, skip = [], False
    for arg in args:
        if skip:
            skip = False
        elif arg in TAKES_VALUE:
            skip = True
        elif not arg.startswith("-"):
            paths.append(arg)
    if not paths:
        return None if cwd.resolve().is_relative_to(tests.parent) else str(cwd)
    for p in paths:
        target = (cwd / os.path.expanduser(p.split("::")[0])).resolve()
        if not target.is_relative_to(tests):
            return p
    return None


def main() -> int:
    call = json.load(sys.stdin)
    command = call.get("tool_input", {}).get("command", "")
    cwd = Path(call.get("cwd") or os.getcwd())
    tests = Path(os.environ.get("CLAUDE_PROJECT_DIR") or cwd).resolve() / "tests"
    for words in segments(command):
        if len(words) >= 2 and words[0] == "cd":
            cwd = cwd / os.path.expanduser(words[1])
            continue
        args = pytest_args(words)
        if args is None:
            continue
        where = outside(args, cwd, tests)
        if where:
            print(
                f"Blocked: pytest on {where}, outside {tests}. Only tests/conftest.py pins the "
                "data root and config folder; put a probe in tests/ as a temporary "
                "test_zz_*.py and delete it afterwards.",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

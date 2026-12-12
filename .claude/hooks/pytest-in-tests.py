#!/usr/bin/env python3
"""
PreToolUse hook for Bash: refuse pytest on a test outside tests/.

Only tests/conftest.py pins the data root and config folder to each test's
directory, so a test file elsewhere (a scratch folder, say) runs against the
real backups and tokens. Reads the tool call as JSON on stdin; exit 2 blocks
it and returns stderr to Claude. Any other failure exits 1, which Claude Code
treats as a non-blocking error, so a broken hook never stops a session.

The repo's tests/ is the one beside $CLAUDE_PROJECT_DIR or beside the git
root of the call's working directory (a worktree's own, when the session
runs in one). pytest counts only as a command, after any VAR=value and known
launchers (uv run, uvx, env, timeout, python -m, ...), never as a word in
grep or a heredoc's body.

A tripwire for slips, not a sandbox: it reads the command as text, so sh -c,
xargs, env -S, a command in a variable, PYTEST_ADDOPTS, -o testpaths=...,
pytest.main(), a directory changed by uv run --directory or env -C, and a
versioned uvx pytest@... get past it. From the main checkout, a worktree's
own tests are refused (a session in the worktree runs them). Kept to
Python 3.9, macOS's own python3.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
from pathlib import Path

OPERATOR_CHARS = set("();&|")  # a token of only these separates commands: ), ); &&, ...
# Shell words that come before a command without being one.
KEYWORDS = {"!", "{", "do", "then", "else", "elif", "if", "while", "until"}
# pytest options whose value is never a test path: skipped with it.
TAKES_VALUE = {
    "-m", "-k", "-p", "-o", "-c", "-n", "-W", "-r",
    "--rootdir", "--confcutdir", "--basetemp", "--junitxml", "--junit-xml",
    "--durations", "--maxfail", "--tb", "--log-cli-level", "--log-level",
    "--log-file", "--import-mode", "--capture", "--hypothesis-seed",
    "--hypothesis-profile", "--cov-report", "--cov-config", "--deselect",
    "--ignore", "--ignore-glob",
}  # fmt: skip
# Options of uv run and uvx that take a value.
UV_TAKES_VALUE = {
    "--from", "--with", "--with-editable", "--with-requirements", "--python", "-p",
    "--directory", "--project", "--package", "--env-file", "--extra", "--group",
    "--index", "--default-index", "--cache-dir", "--config-file",
}  # fmt: skip
# Commands that run the command after them, and their options that take a value.
WRAPPERS = {
    "env": {"-u", "--unset", "-C", "--chdir", "-P", "-S", "--split-string"},
    "time": {"-o", "--output", "-f", "--format"},
    "nice": {"-n", "--adjustment"},
    "nohup": set(),
    "command": set(),
    "exec": {"-a"},
}
HEREDOC = re.compile(
    r"(<<-?[ \t]*(['\"]?)([A-Za-z_][\w.-]*)\2[^\n]*)\n.*?^[ \t]*\3[ \t]*$", re.S | re.M
)
ASSIGNMENT = re.compile(r"[A-Za-z_]\w*=")


def segments(command: str) -> list[list[str]]:
    """The command's simple commands as words, heredoc bodies and redirections left out."""
    text = HEREDOC.sub(lambda m: m.group(1), command)
    text = text.replace("\\\n", "").replace("\n", " ; ")  # join continued lines, then split
    lex = shlex.shlex(text, posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    out, current, redirected = [], [], False
    try:
        for token in lex:
            if redirected:  # the file, descriptor or heredoc delimiter a redirection names
                redirected = False
            elif token[:1] in ("<", ">") or token in ("&>", "&>>"):
                if current and current[-1].isdigit():
                    current.pop()  # the 2 of 2>&1
                redirected = True
            elif token and set(token) <= OPERATOR_CHARS:
                out.append(current)
                current = []
            else:
                current.append(token)
    except ValueError:
        return []  # unbalanced quotes: leave it to the shell
    return [*out, current]


def _skip_options(words: list[str], i: int, with_value: set[str]) -> int:
    while i < len(words) and words[i].startswith("-"):
        i += 2 if words[i] in with_value else 1
    return i


def pytest_args(words: list[str]) -> list[str] | None:
    """The arguments pytest gets, if this simple command runs it; else None."""
    i = 0
    while i < len(words):
        word = words[i]
        name = Path(word).name
        if ASSIGNMENT.match(word):
            i += 1
        elif name in ("pytest", "py.test"):
            return words[i + 1 :]
        elif name in WRAPPERS:
            i = _skip_options(words, i + 1, WRAPPERS[name])
        elif name == "timeout":
            i = _skip_options(words, i + 1, {"-s", "--signal", "-k", "--kill-after"}) + 1
        elif name == "uvx":
            i = _skip_options(words, i + 1, UV_TAKES_VALUE)
        elif name == "uv":
            j = _skip_options(words, i + 1, UV_TAKES_VALUE)
            if words[j : j + 1] == ["run"]:
                i = _skip_options(words, j + 1, UV_TAKES_VALUE)
            elif words[j : j + 2] == ["tool", "run"]:
                i = _skip_options(words, j + 2, UV_TAKES_VALUE)
            else:
                return None
        elif re.fullmatch(r"python[\d.]*", name):
            j = i + 1
            while j < len(words) and words[j].startswith("-"):
                if words[j] == "-m":
                    tool = words[j + 1] if j + 1 < len(words) else ""
                    return words[j + 2 :] if tool in ("pytest", "py.test") else None
                if words[j].startswith("-m"):  # -mpytest
                    return words[j + 1 :] if words[j][2:] in ("pytest", "py.test") else None
                j += 2 if words[j] in ("-X", "-W") else 1
            return None  # a script, or nothing
        else:
            return None
    return None


def git_root(start: Path) -> Path | None:
    for d in (start, *start.parents):
        if (d / ".git").exists():
            return d
    return None


def inside(path: Path, roots: list[Path]) -> bool:
    return any(path == r or r in path.parents for r in roots)


def refusal(args: list[str], cwd: Path | None, roots: list[Path]) -> str | None:
    """Why this pytest run is refused, or None. roots: the repo roots whose tests/ count."""
    if "--noconftest" in args:
        return "--noconftest turns off tests/conftest.py, which pins the data root"
    if not roots:
        return "pytest with no repo found ($CLAUDE_PROJECT_DIR unset, no git root)"
    given, i = [], 0
    while i < len(args):
        arg = args[i]
        if arg in TAKES_VALUE:
            i += 2
            continue
        if arg == "--cov" and i + 1 < len(args) and not args[i + 1].startswith("-"):
            if not args[i + 1].endswith(".py") and "::" not in args[i + 1]:
                i += 2  # --cov SOURCE
                continue
        if not arg.startswith("-"):
            given.append(arg)
        i += 1
    tests = [r / "tests" for r in roots]
    paths = []  # the arguments that are test paths, not an unknown option's value
    for p in given:
        path = os.path.expandvars(os.path.expanduser(p.split("::")[0]))
        looks = "/" in p or "::" in p or path.endswith(".py") or "$" in path
        if cwd is None:
            if looks:
                return f"pytest on {p} after a cd to somewhere unknown"
            continue
        target = (cwd / path).resolve()
        if not (looks or target.exists()):
            continue  # an option's value, not a path
        paths.append(p)
        if "$" in path or not inside(target, tests):
            return f"pytest on {p}, outside {' and '.join(map(str, tests))}"
    if not paths and (cwd is None or not inside(cwd.resolve(), roots)):
        return (
            f"pytest from {cwd or 'an unknown directory'}, outside {' and '.join(map(str, roots))}"
        )
    return None


def moved(cwd: Path | None, words: list[str]) -> Path | None:
    """The working directory after cd or pushd; None once it can't be known."""
    target = os.path.expandvars(os.path.expanduser(words[1] if len(words) > 1 else "~"))
    if cwd is None or "$" in target or target == "-":
        return None
    return cwd / target


def main() -> int:
    call = json.load(sys.stdin)
    command = (call.get("tool_input") or {}).get("command") or ""
    if not isinstance(command, str) or "py" not in command:
        return 0
    start = Path(call.get("cwd") or os.getcwd())
    roots = [Path(os.environ["CLAUDE_PROJECT_DIR"])] if os.environ.get("CLAUDE_PROJECT_DIR") else []
    root = git_root(start.resolve())
    if root is not None:
        roots.append(root)
    roots = list(dict.fromkeys(r.resolve() for r in roots))  # once each
    cwd: Path | None = start
    for words in segments(command):
        while words and words[0] in KEYWORDS:
            words = words[1:]
        if words and words[0] in ("cd", "pushd"):
            cwd = moved(cwd, words)
            continue
        args = pytest_args(words)
        if args is None:
            continue
        why = refusal(args, cwd, roots)
        if why:
            print(
                f"Blocked: {why}. Only a tests/conftest.py pins the data root and config "
                "folder; put a probe in your checkout's tests/ as a temporary test_zz_*.py "
                "and delete it afterwards.",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())

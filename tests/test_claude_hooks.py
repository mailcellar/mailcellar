"""The Claude Code hook that refuses pytest outside tests/ (.claude/hooks/pytest-in-tests.py)."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HOOK = Path(__file__).parents[1] / ".claude" / "hooks" / "pytest-in-tests.py"


@pytest.fixture
def places(tmp_path):
    """A repo with tests/, a worktree inside it, and a scratch folder with a probe."""
    repo = tmp_path / "repo"
    (repo / ".git").mkdir(parents=True)
    (repo / "tests").mkdir()
    worktree = repo / ".claude" / "worktrees" / "w"
    (worktree / "tests").mkdir(parents=True)
    (worktree / ".git").write_text("gitdir: elsewhere\n")
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    (scratch / "probe.py").write_text("def test_probe(): pass\n")
    return {"repo": repo, "worktree": worktree, "scratch": scratch}


def run_hook(command, cwd, project=None, python=sys.executable, raw=None):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if project is not None:
        env["CLAUDE_PROJECT_DIR"] = str(project)
    text = (
        raw
        if raw is not None
        else json.dumps({"tool_input": {"command": command}, "cwd": str(cwd)})
    )
    return subprocess.run(
        [python, str(HOOK)], input=text, capture_output=True, text=True, env=env, timeout=30
    )


ALLOWED = [
    "uv run pytest -q",
    "uv run pytest tests/test_a.py -q",
    "uv run pytest -m mcp_client tests/test_a.py::test_x[1-2]",
    "HYPOTHESIS_PROFILE=ci uv run pytest",
    "uv run pytest -q 2>&1 | tail -1",
    "uv run ruff check && uv run pytest -q > out.txt 2>&1",
    "uv run pytest --cov src/mailcellar --cov-report term-missing",
    "uv run pytest --durations 10 --tb short --maxfail 1 -r a tests",
    "uv run pytest --hypothesis-seed 1234 --hypothesis-profile ci tests/test_a.py",
    "uv run pytest --basetemp /tmp/x --junitxml out.xml tests",
    "uv run python -m pytest tests",
    "uv run pytest --timeout 30 tests",  # an option it doesn't know: 30 is no path
    "cd tests && uv run pytest test_a.py",
    "grep -rn pytest src docs",
    "git log -S pytest --oneline -- src",
    "echo pytest /tmp/x.py",
    "cat > tests/test_zz_probe.py <<'X'\nimport pytest\npytest /tmp/a.py\nX",
    "git commit -q -F - <<'EOF'\nuv run pytest /tmp/a.py passes\nEOF\ngit log -1",
    "uv run pytest \\\n  tests/test_a.py -q",
    "sed -i '' 's/a/b/' src/mailcellar/cli.py",
    "git commit -m '' -- src/x.py",
    "for f in tests/test_a.py; do echo $f; done",
]

BLOCKED = [
    "uv run pytest {scratch}/probe.py",
    "uv run pytest ../scratch/probe.py -q 2>&1 | tail -1",
    "uv run pytest tests/../../scratch/probe.py",
    "cd {scratch} && uv run pytest probe.py",
    "cd {scratch}\nuv run pytest probe.py",
    "cd {scratch}\nuv run pytest",
    "(cd {scratch} && uv run pytest probe.py)",
    "pushd {scratch} && uv run pytest probe.py",
    'cd "$NO_SUCH_VARIABLE_ZZ" && uv run pytest',
    "uv run python -m pytest ../scratch/probe.py",
    "uv run python3 -mpytest ../scratch/probe.py",
    "uvx pytest {scratch}/probe.py",
    ".venv/bin/pytest ../scratch/probe.py",
    "env X=1 timeout 60 uv run --with pytest-xdist pytest ../scratch/probe.py",
    "uv run pytest --noconftest tests",
    "cat > tests/test_zz.py <<'X'\nx = 1\nX\nuv run pytest {scratch}/probe.py",
    "uv run pytest \\\n  ../scratch/probe.py",
    "uv run pytest -q \\\n ../scratch/probe.py \\\n -k foo",
    "uv run pytest -k '' ../scratch/probe.py",
    "cd {scratch} && uv run pytest --color yes",
    'cd "$NO_SUCH_VARIABLE_ZZ" && uv run pytest --color yes',
    'for f in {scratch}/probe.py; do uv run pytest "$f"; done',
    "if true; then uv run pytest ../scratch/probe.py; fi",
    "if true; then cd {scratch}; fi; uv run pytest probe.py",
    "! uv run pytest ../scratch/probe.py",
    "{{ uv run pytest ../scratch/probe.py; }}",
    "nice -n 10 uv run pytest ../scratch/probe.py",
    "env -u FOO uv run pytest ../scratch/probe.py",
    "(cd /tmp && ls); uv run pytest ../scratch/probe.py",
]


@pytest.mark.parametrize("command", ALLOWED)
def test_ordinary_commands_pass(places, command):
    got = run_hook(command, places["repo"], places["repo"])
    assert got.returncode == 0, got.stderr


@pytest.mark.parametrize("command", BLOCKED)
def test_pytest_outside_tests_is_refused_and_says_where_probes_go(places, command):
    got = run_hook(command.format(scratch=places["scratch"]), places["repo"], places["repo"])
    assert got.returncode == 2
    assert got.stderr.startswith("Blocked: ") and "tests/ as a temporary test_zz_" in got.stderr
    assert got.stderr.count(str(places["repo"].resolve() / "tests")) <= 1


def test_a_worktree_s_own_tests_count_where_the_project_dir_is_the_main_checkout(places):
    worktree, repo = places["worktree"], places["repo"]
    for command in ("uv run pytest tests/test_a.py", "cd tests && uv run pytest test_a.py"):
        assert run_hook(command, worktree, repo).returncode == 0, command
    got = run_hook(f"uv run pytest {places['scratch']}/probe.py", worktree, repo)
    assert got.returncode == 2


def test_the_repo_s_tests_named_by_full_path_pass_from_anywhere(places):
    tests = places["repo"] / "tests"
    got = run_hook(
        f"cd {places['scratch']} && uv run pytest {tests}/test_a.py", places["repo"], places["repo"]
    )
    assert got.returncode == 0, got.stderr


def test_with_no_repo_to_find_pytest_is_refused(places):
    assert run_hook("uv run pytest -q", places["scratch"]).returncode == 2
    assert run_hook("ls -la", places["scratch"]).returncode == 0


def test_a_call_it_can_t_read_is_left_alone_not_blocked(places):
    assert run_hook(None, places["repo"], raw="not json").returncode == 1  # non-blocking
    assert run_hook(None, places["repo"], raw="{}").returncode == 0
    assert run_hook("", places["repo"]).returncode == 0


@pytest.mark.skipif(not shutil.which("python3", path="/usr/bin"), reason="no /usr/bin/python3")
def test_it_runs_on_macos_s_own_python(places):
    """/usr/bin/python3 may be 3.9: a crash there would let every call through."""
    blocked = run_hook(
        "uv run pytest ../scratch/probe.py",
        places["repo"],
        places["repo"],
        python="/usr/bin/python3",
    )
    assert blocked.returncode == 2, blocked.stderr
    allowed = run_hook(
        "uv run pytest -q", places["repo"], places["repo"], python="/usr/bin/python3"
    )
    assert allowed.returncode == 0, allowed.stderr

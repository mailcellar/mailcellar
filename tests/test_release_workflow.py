"""The release workflow's step that takes a version's notes from CHANGELOG.md."""

import os
import subprocess
from pathlib import Path
from textwrap import dedent

import pytest

ROOT = Path(__file__).parent.parent
STEP = "      - name: CHANGELOG.md has a section for this version\n"

CHANGELOG = """\
# Changelog

## 1.1.0 (2026-01-02)

**Upgrading:** nothing to do, whatever
version you have.

A second paragraph, also
wrapped.

1. A step, wrapped
   too.
2. Another.

### Removed
These go in a later
release:
- An item.
  - A nested item, wrapped
    too.
* Another marker.
### Added
- A short line.
- A long line, wrapped, with a
  ([guide](docs/guide/x.md)) and
  #12 in it.
- Another, wrapped before
  0.9.0 and before
  **bold** text.

### Fixed
- Another.

## 1.0.0 (2026-01-01)

- The first.
"""

NOTES = """\
**Upgrading:** nothing to do, whatever version you have.

A second paragraph, also wrapped.

1. A step, wrapped too.
2. Another.

### Removed
These go in a later release:
- An item.
  - A nested item, wrapped too.
* Another marker.
### Added
- A short line.
- A long line, wrapped, with a ([guide](docs/guide/x.md)) and #12 in it.
- Another, wrapped before 0.9.0 and before **bold** text.

### Fixed
- Another.
"""


def notes(folder: Path, changelog: str, tag: str) -> subprocess.CompletedProcess:
    """The step's own script run on `changelog`, as Actions runs it."""
    workflow = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
    step = workflow.split(STEP)[1].split("\n      - ")[0]
    script = dedent(step.split("        run: |\n")[1])
    (folder / "CHANGELOG.md").write_text(changelog, encoding="utf-8")
    return subprocess.run(
        ["bash", "-e", "-c", script],
        cwd=folder,
        env=os.environ | {"TAG": tag},
        capture_output=True,
        text=True,
    )


def test_release_notes_have_one_line_for_each_paragraph_and_entry(tmp_path):
    assert notes(tmp_path, CHANGELOG, "v1.1.0").returncode == 0
    assert (tmp_path / "notes.md").read_text(encoding="utf-8").rstrip("\n") == NOTES.rstrip("\n")


@pytest.mark.parametrize("tag", ["v1.2.0", "v1.1"])
def test_a_version_with_no_section_stops_the_release(tmp_path, tag):
    out = notes(tmp_path, CHANGELOG, tag)
    assert out.returncode == 1
    assert f"no section '## {tag[1:]}'" in out.stdout

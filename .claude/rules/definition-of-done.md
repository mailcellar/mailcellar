# Definition of Done

A change is not done until every item that applies to it holds. Do not report
a task complete until you have checked each one and can say which command or
evidence confirms it. The commands are in `CLAUDE.md` under Commands.

## Every change

- [ ] Formatted and linted: `uv run ruff format && uv run ruff check`, with
      no new violations. CI runs `ruff format --check`, so an unformatted
      file fails there.
- [ ] Tests pass: `uv run pytest`, run from the repository so that
      `tests/conftest.py` pins the data root and config folder. New or changed
      behaviour has tests, using the fakes in `tests/` (`FakeMailbox`,
      `FakeService`, `FakeBackup`); nothing calls the real Gmail API or an
      IMAP server outside the opt-in `imap_server` tests.
- [ ] A bug fix comes with a test that fails without the fix and passes with
      it. The proposal names the paths `.claude/rules/fixing.md` asks for.
- [ ] No real mail, addresses, names, contacts, setup or credentials in the
      change, its tests or its commit messages: placeholders such as
      `example.com` only.
- [ ] Anything that changes Gmail or an IMAP mailbox is a dry run by default
      and never deletes permanently.
- [ ] The invariants in `CLAUDE.md` still hold: the data root outside the
      repo, gyb byte-compatibility, a hash-chain link before any change to
      a backup's messages, one package with `main(argv, prog)` per command,
      the style, output and dependency rules.
- [ ] `minnel:code-reviewer` run as Review below says, with no Critical
      finding outstanding. Until the branch is ready to merge, report this
      item as *pending*, not FAIL.

## When the change touches them

- [ ] **Real backups.** A change whose output depends on real mail is
      checked against the real backups, read-only.
      A matching change needs that evidence before it lands. The commit body
      gives what was found as counts only; committed files (code, tests,
      README, docs) never quote figures from the real backups.
- [ ] **Parser.** `message.PARSER_VERSION` is bumped whenever
      `parse_message()` output changes.
- [ ] **Schema.** A schema change goes through `SCHEMA_VERSION` and
      `MIGRATIONS` (`backup/sidecar.py`, `dedup/db.py`, `search/db.py`), and
      each migration is safe to repeat. The commit body names it
      (`meta.sqlite schema 9 → 10`).
- [ ] **Options.** Every option `--help` lists is named in its command's page
      under `docs/reference/` (`tests/test_reference_docs.py` fails
      otherwise).
- [ ] **Docs.** A new guide goes in `docs/guide/`, `mkdocs.yml`'s `nav` and
      the README's Documentation list; the README stays a landing page.
      Markdown renders alike on the site and on GitHub (CONTRIBUTING.md, "The
      documentation site"; `tests/test_docs_markdown.py` checks most of it).
      The strict build passes:
      `uvx --exclude-newer 2026-10-11 --from zensical==0.0.69 zensical build --strict`.
      Check the change in the built `site/`, not a Markdown preview.
- [ ] **Behaviour or design.** README, CONTRIBUTING.md, `docs/reference/` or
      `docs/architecture.md` updated if behaviour or design changed.
- [ ] **Changelog.** A change a user would notice has a line under
      `## Unreleased` in `CHANGELOG.md`, in the same commit, under Added,
      Changed, Fixed, Removed or Security. Tests, CI and refactors don't.
- [ ] **IMAP wording.** Public text (README, docs, posts) about offloading,
      dedup or restore covers IMAP too: "mailbox", "mail client" and
      "marked", not "Gmail", "label" or "Gmail's web UI", unless the point is
      Gmail-only. Over IMAP the review uses a keyword or a folder, and a
      Google Cloud project comes only with the Gmail API. Grep README.md,
      `docs/index.md`, `docs/guide/` and `docs/reference/` for `Gmail API`,
      `another provider`, `other provider`, `as for Gmail`, `in Gmail`,
      `Gmail's Trash` and `from Gmail`, and judge every hit; a read-through
      misses them.

If an item cannot be met, stop and say so rather than working around it.

## Review

Run the `minnel:code-reviewer` subagent once on the final branch diff before
merging to `main`, not after every change. It runs before the user's own
review of each commit and push. Commit its memory notes
(`.claude/agent-memory/`) on the branch: in a worktree, uncommitted notes are
lost when the worktree is removed.

Before it runs, record each command this list names that you ran, with its
result and the commit it ran on (for a run made before committing, the commit
that holds that tree), in the PR description. While the files a command
checks are unchanged, the reviewer cites that record rather than run the
command again.

Choose its depth by the change, and take the deepest when a change fits more
than one:

- **Light** (`effort: low`, the default): prose, docs, config, and a release
  PR (version and changelog only).
- **Standard** (`effort: medium`): an ordinary code change.
- **Thorough** (`effort: high`, asking for a thorough review): a hook, guard,
  script or CI workflow; anything that changes Gmail, a mailbox or the
  backups, or could lose or alter mail; access (OAuth scopes, tokens,
  `setup`); the backup format, the hash chain, a schema migration or a parser
  change; or a large diff across modules.

Re-run it only where its description says: on the new commits only, always
after a Critical fix, otherwise once at most per branch. Check any other fix
against its finding yourself, and later new work against this list.

**Trivial branches** skip the review: typo, spelling or grammar fixes to prose
or comments that change no command, option, figure or described behaviour,
and commits that only add or edit the reviewer's memory notes. A release PR
is not trivial: it gets a light review.

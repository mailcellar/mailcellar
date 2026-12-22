---
description: "How mailcellar works inside: one command over one Python package, the gyb-compatible backup on disk, the databases beside it, and what each command does."
---

# Architecture

One command, `mailcellar`, over one Python package, `src/mailcellar/`:

- **`mailcellar setup`** adds an account: a Gmail account from a
  downloaded OAuth client (checked, copied into the config folder, listed
  in `accounts.toml`, then a read-only sign-in) or a Workspace domain's
  service-account key; an IMAP account from its server and password.
- **`mailcellar backup | count | meta`** keeps a local backup of each
  account, Gmail through its API or any mailbox over IMAP, in
  Got-Your-Back's (gyb) on-disk format; **`verify`** checks,
  read-only, that its files are still intact; **`schedule`** runs backups
  regularly, unattended.
- **`mailcellar dedup`** finds duplicate messages within and across the
  backed-up accounts, decides which copies to remove, and removes them
  from the mailbox — in stages, with checks, never permanently.
- **`mailcellar offload`** takes old mail out of the mailbox by rule,
  keeping it in the backup, in the same stages; `offload suggest` drafts
  rules from the bulk report.
- **`mailcellar forget`** deletes mail from the backup on purpose:
  offloaded mail, mail deleted in the mailbox, or what a rule's retention
  makes due, held 30 days first. **`mailcellar hold`** places legal holds,
  mail nothing may remove.
- **`mailcellar restore`** puts mail back: offloaded mail out of the
  mailbox's Trash while it's still there, otherwise uploaded from the
  backup; a whole backup, into its own account or another one.
- **`mailcellar export`** copies a selection of the backup out, read-only,
  as an mbox file for a mail client, a maildir, a zip of the `.eml` files
  with a CSV index, or the attachments alone.
- **`mailcellar search`** finds mail in the backups, offloaded mail included,
  by words in the sender, recipients, subject and body, from a full-text
  index in the data root; **`mailcellar show`** prints one of them to read,
  or copies out one attachment.
- **`mailcellar mcp`** serves the backups to an AI client over the Model
  Context Protocol, read-only: search, reading a message or thread, reports.
- **`mailcellar report`** (storage, bulk mail, volume, threads, labels,
  correspondents, protections, backup health, senders) reports on the
  backups from the per-message sidecars.

This page describes the system as it is. The maintainers' design notes
and real-data measurements are kept outside the repository.

## Data flow

The mailbox is read from one place and changed from another, and the
backup sits between them. Everything else reads the backup, not the
mailbox.

```
   the mailbox (Gmail API or IMAP)
     │  ▲
     │  └─────────────────────────────── changes it (modify access) ────────┐
     │ reads (read-only access)                                             │
     ▼                                                                      │
   backup · count · meta                                                    │
     │ add to                                                               │
     ▼                                                                      │
   ┌───────────────────────────────────────┐                                │
   │ THE BACKUP   <data>/<email>/          │ ◄── verify · export · report   │
   │   msg-db.sqlite + .eml   (gyb format) │     (read only)                │
   │   meta.sqlite            (sidecar)    │                                │
   │   chain.jsonl            (hash chain) │                                │
   └───────────────────┬───────────────────┘                                │
                       │ read by                                            │
                       ▼                                                    │
   dedup index · match · plan      ──► dedup-plan.csv ──┐                   │
   offload plan                    ──► offload-plan.csv ┤                   │
                                                        ▼                   │
                      dedup apply · offload apply · restore --yes ──────────┘
                      (review marks, Trash, untrash, upload)
                                  │
                                  ▼
               logs and records: dedup-apply-log.csv, offload-apply-log.csv,
               restore-log.csv, and meta.sqlite (`offloaded`, `restored`)
```

Reading the picture from the top: `backup` copies the mailbox into the
backup and changes nothing there. The planning commands only read the backup
and write their own plan file. Only the three steps at the bottom change the
mailbox, and only when run for real (`--label`/`--trash`, or `--yes`): on
Gmail with the broader `gmail.modify` scope; over IMAP the password allows
both, so the server's abilities (MOVE, a marked Trash) are the check. Their
dry runs still read the mailbox, to check each message, but change nothing. Each takes its instructions from a plan or a
selection you can see first. The `apply` steps record what they did in a
log and, for offload, in `meta.sqlite`, and `restore` also indexes the
messages it uploads in the backup of the account they went into.

Who touches what:

| Command | Reads | Writes | Mailbox |
|---|---|---|---|
| `setup` | the client JSON or key you name; `accounts.toml` | the account's `client_secrets.json`, `accounts.toml`, a readonly token; or `imap.toml` and the password; or the domain's service-account key | read-only sign-in; over IMAP a sign-in that changes nothing |
| `auth` | the config folder | the account's token (a Gmail API account; nothing for IMAP) | sign-in |
| `config` | the config folder, the backups | nothing | none |
| `backup` | the mailbox | the backup; `search.sqlite`, where it exists | read-only |
| `schedule install`, `remove` | the config folder | the launchd agent (macOS) or nothing (a cron line is printed); `logs/backup.log` when it runs | none |
| `schedule status` | the backups' `runs`, the token files | nothing | none |
| `count` | the mailbox, the backup | nothing (a line in `runs`) | read-only |
| `meta` | the `.eml` files; the mailbox, for label and thread details | `meta.sqlite` | read-only |
| `verify`, `export`, `report` | the backup | `export`, and `report` with `--output` or `--csv`: the files you name; `verify`, nothing | none |
| `hold add`, `release` | the backup | `meta.sqlite` (`holds`), `chain.jsonl` | none |
| `hold list`, `show` | the backup | nothing | none |
| `search` | the backups | `search.sqlite` | none |
| `show` | the backup | nothing; with `--part`, the file you name | none |
| `mcp` | the backups, `search.sqlite` | nothing | none |
| `dedup index` | the backups | `dedup.sqlite` | none |
| `dedup match`, `plan` | `dedup.sqlite` | `dedup.sqlite` (groups); `dedup-plan.csv` | none |
| `offload plan` | the backup, `rules.toml`; Gmail's search, for rules with a `query` | `offload-plan.csv`, `plans/` | none, or read-only for a `query` |
| `offload suggest` | the backup, `rules.toml` | nothing (prints rules); with `--append`, `rules.toml`, commented out | none, or read-only for a `query` |
| `dedup apply`, `offload apply` | the plan; the mailbox, to check each message | logs, dry runs included; with `--label`/`--trash`: review marks and Trash in the mailbox; `meta.sqlite` (offload) | read-only for a dry run, modify with `--label`/`--trash` |
| `restore` | the backup; the mailbox, to look each message up | `restore-log.csv`, dry runs included; with `--yes`: the mailbox; `meta.sqlite`; for uploads, the index, files and `chain.jsonl` of the backup restored into | read-only for a dry run, modify with `--yes` |
| `forget` | the backup; the mailbox, to confirm mail is gone | with `--yes`: the backup (files moved to `_forgotten/`, rows deleted), `chain.jsonl`, the search index, dedup catalogue, plans and logs; `--empty` deletes held runs | read-only |

## Modules

All under `src/mailcellar/`; installed by `uv sync` (editable), so `uv run
mailcellar` and `python -m mailcellar` both work.

| Module | Role |
|---|---|
| `cli.py` | The `mailcellar` command: dispatches `setup`, `backup`, `count`, `meta` (every configured account by default), `verify`, `auth`, `schedule`, `dedup`, `offload`, `forget`, `restore`, `export`, `hold`, `search`, `show`, `mcp`, `report` (plus `senders`), and `config`, which shows paths and each account's state without printing secrets; sets up logging (stderr; `-v`/`-q` anywhere on the line) |
| `progress.py` | Progress for long steps: done of total, rate and time left, rewritten on a terminal or logged now and then; Gmail's batches advance the innermost open `Progress` |
| `paths.py` | Where things are: `config_root()`, `data_root()` and where each was set, `backup_folder()`, `find_backups()` |
| `mailbox.py` | What the commands need from a mail account: the `Mailbox` protocol (listing, history, raw messages, labels, trash and untrash, Message-ID lookup, import), which `GmailAccount` and `ImapAccount` provide, and `open_mailbox()`, the one place backup, dedup, offload and restore open an account, choosing by the account's config (`imap.toml` or not). `auth` and `setup` use `gmailapi` directly, since they manage the credentials |
| `gmailapi.py` | Accounts (`<config>/accounts.toml`), an IMAP account's settings (`imap.toml`, `imap_settings`), OAuth tokens and scopes, a Workspace domain's service-account key for read-only access (`<config>/service-accounts/<domain>.json`, `delegated_credentials`), `GmailAccount`: adaptive batching, retries with backoff, listing, history, labels, trash and untrash, batched Message-ID searches, `messages.import` |
| `imap.py` | An IMAP account as a `Mailbox`: a scan reads folders, UIDs, flags and new headers (EXAMINE, BODY.PEEK) and decides with pure functions over frozen values (IDs from Message-ID, date and size or content, folders and flags as labels, what is gone); the UID map, with each message's flags and each folder's counters, is kept in `meta.sqlite` (`imap_map`, `imap_folder`) and written only through backup's connection (`save_state`). Backup and count read incrementally: a folder whose counters (CONDSTORE) are as saved is read from the map, a changed one fetches only what changed (on Gmail the counter is the account's, so nearly every folder counts as changed), and `save_state` writes only the rows that changed. On Gmail a query is Gmail's own search (`UID SEARCH X-GM-RAW` in All Mail), its UIDs named through the scan's map; other servers refuse one. The same search gives Gmail's categories, which X-GM-LABELS leaves out: the scan runs `category:…` for each in All Mail, Trash and Spam; where it can't, `has_categories()` is False and backup keeps the categories the backup holds. Backup and count only read (EXAMINE, BODY.PEEK, so not even `\Seen` is set). The writes, for offload, dedup and restore, read every folder in full first: a review mark is a `$mailcellar-` keyword or a move into a `mailcellar/review/` folder, Trash a MOVE to the folder marked `\Trash` (refused on a server without MOVE or a marked Trash), and an upload an APPEND with the message's flags and date; nothing is ever expunged |
| `message.py` | Message parsing: `parse_message()`, `content_hash()`, `header_key()`, `extract_address()`, `PARSER_VERSION`; the readable body's parts (`readable_parts()`: the plain text, or the HTML when that holds none) and HTML as text (`html_text()`, `html_lines()`), for search and show |
| `setup/cli.py` | `setup`: from a downloaded OAuth client to a configured, signed-in account; or a Workspace address read through the domain's service-account key (`--service-account`); or an IMAP account from its server and password (`--imap`, checked with `--check`; `--review` sets how its mail is marked for review). `check_client`, `accounts_entries`, `pick_name`, `add_account`, `latest_download` are pure; `accounts.toml` is only appended to, the client is written owner-only, and the sign-in is `mailcellar auth`'s read-only one |
| `setup/auth.py` | `auth`: obtains or renews each account's Gmail token, for every command; changes nothing in the mailbox. It was `dedup auth` until 0.21.0 |
| `backup/commands.py` | `backup` (history-based or full listing), `count`, `meta` (sidecar backfill); the runs log |
| `backup/gyb.py` | gyb's format: writes `msg-db.sqlite` and `<y>/<m>/<d>/<id>.eml`, reads them back (`iter_backup`, `backup_account`), `prune` (moving files out, with a manifest) for `forget` |
| `backup/schedule.py` | `schedule`: installs `backup --unattended` as a launchd agent on macOS (a cron line elsewhere), `status` from the sidecars' runs and the token files, `remove`. The decisions (`describe`, `launchd_plist`, `cron_line`, `overdue`) are pure |
| `backup/verify.py` | `verify`: for each backup, every indexed message's `.eml` exists, parses and matches the content hash in `meta.sqlite`; the two databases agree on which messages exist (`--offloaded`, `--sample`). `backup`'s check of a slice after each run (`verify_next`) also compares each file's bytes with the hash chain (`judge_bytes`), and records its place and a `verify` run in `meta.sqlite`. The checks themselves open both read-only; the decisions (`judge`, `judge_bytes`, `select`, `disagreements`) are pure |
| `backup/chain.py` | The hash chain (`chain.jsonl`): one link per command that adds to or removes from a backup, appended before the change is committed, and its anchor in `<config>/anchors/`, only to the chain the anchor names (`anchor_problem`); `verify --chain` replays it against every file. `next_link`, `replay`, `compare`, `check_anchor` are pure |
| `backup/sidecar.py` | The per-account sidecar `meta.sqlite`: schema, migrations, runs, the offload record |
| `dedup/cli.py` | argparse and one `cmd_*` per subcommand (`index`, `match`, `plan`, `apply`) |
| `dedup/db.py` | `dedup.sqlite` schema and migrations |
| `dedup/index.py` | Catalogue backups into `dedup.sqlite`, from the sidecars where possible |
| `dedup/match.py` | Group copies of the same message |
| `dedup/rules.py`, `dedup/plan.py` | Keep / remove / review decisions; the plan CSV |
| `dedup/apply.py` | Live checks against Gmail, then label or trash; the audit log. Shared with offload. `apply_plan()` reads Gmail's state, `check_row()`/`checked()` decide, and `act()` carries out one account's rows; each returns new frozen `Result`s (the plan rows are never changed) |
| `dedup/report.py`, `dedup/paths.py` | Text reports; default output locations |
| `offload/` | `rules.py` (TOML rules), `plan.py` (selection, plan CSV, summary; the messages each protection keeps), `review.py` (`plan --review`: a local HTML page per rule from the plan's results; samples, largest messages, busiest threads and the page itself are pure), `apply.py` (backup checks, the offload record, batch manifests on top of dedup's label → trash loop), `forget.py` (what `forget` can forget, the 30-day hold, scrubbing every derived store; retention, `--due` by the rules' `forget_after`), `suggest.py` (`offload suggest`: draft rules from the bulk report), `cli.py` (`offload`), `forget_cli.py` (the `forget` command) |
| `restore/` | `sources.py` and `mbox.py` (`--from-mbox`, `--from-folder`: candidates from an mbox file or another gyb folder), `apply.py` (which offloaded messages, narrowed by date, label and sender; backup checks; each message's way back: untrash, already in the mailbox, found by Message-ID, or import; indexing a new ID in the backup), `cli.py` (the command, and the selection options `export` shares), `export.py` (`export`: the same selection copied out read-only as an mbox file, a maildir or a zip of `.eml` files with an index; the mbox entry, label header and index row are pure), `attachments.py` (`export --attachments`: the attached files alone, with an index), `takeout_labels.py` (Takeout's system-label names in each language, from gyb) |
| `hold/` | `holds.py` (legal holds: `Criteria`, `Hold` and `Facts`; `covers()`, `holding()` and `held_now()` decide, pure; `read_facts()` and `held()` read the sidecar; `HoldCheck` is the `local_check` that keeps held mail in Gmail on `offload apply` and `dedup apply`; `add()` and `release()` write the `holds` table and the hash chain), `cli.py` (the command). `forget` (`--deleted` too) and `--empty` ask `held()` before removing anything |
| `search/` | `index.py` (each message's sender, recipients, subject and readable body into the index, incrementally: `document()` and `changes()` are pure), `query.py` (the query language translated to FTS5 by `fts_query()`; `keep()` for the offload filters and `render()` for a result are pure; `find()` reads), `filters.py` (operators such as `label:` and `has:attachment`, answered from `meta.sqlite`), `db.py` (`search.sqlite` schema and migrations), `cli.py` (the command) |
| `mcp/` | `protocol.py` (the Model Context Protocol over stdio, pure: `respond()` turns a line into a reply or a `ToolCall`), `tools.py` (the tools' schemas and argument checks, pure; the reads, all `mode=ro`, through `search.query.find()`, `show.view`, `show.thread` and the `report` modules' `build()`, never updating the index), `cli.py` (the command and the stdin loop). Imports nothing that reaches Gmail, IMAP or a token |
| `show/` | `view.py` (`load()` reads one message's file and what `meta.sqlite` records about it, read-only, importing nothing that reaches Gmail, IMAP or a token; `view()` and the renderers are pure), `thread.py` (`members()` reads a thread's messages from `meta.sqlite`; `chosen()` and `share()`, pure, fit their bodies to one budget), `cli.py` (the command, `--thread` and `--part`) |
| `report/` | Reports over all accounts' sidecars, attached read-only (`db.py`): `storage` (with each offload batch's space freed, from `offloaded.gone_ms`), `bulk`, `volume`, `threads`, `labels`, `correspondents`, `protections`, `health`; `senders.py` for one backup; `output.py` formats tables |

## Files on disk

```
<config>/                    credentials, owner-only: $MAILCELLAR_CONFIG, else
                             ~/.config/mailcellar, else ./config (the old place);
                             paths.config_root()
  accounts.toml              folder name → address (work = "alex@example.org")
  <name>/client_secrets.json the account's OAuth client (Desktop app)
  <name>/token-readonly.json  # + authorised_at: when consent was last given
  <name>/token-modify.json    # only with keep_modify_token; otherwise held per run
  <name>/imap.toml           an IMAP account instead: host, port, username, review mode
  <name>/imap-password       its password, owner-only
  <name>/service-account     marks an account that reads through its domain's key
  service-accounts/<domain>.json  a Workspace domain's service-account key, owner-only
  anchors/<email>.json       each backup's hash-chain anchor: the last link's number and hash
  settings.toml              data_dir: the data root; token_warn_days, keep_modify_token (optional)
<data root>/                 everything derived from mail: $MAILCELLAR_DATA, else
                             data_dir in <config>/settings.toml, else ~/mailcellar
                             (or an existing ./data, the old default); paths.data_root()
  <email>/
    msg-db.sqlite            gyb index (db_version 6)
    <year>/<month>/<day>/<gmail_id>.eml
    meta.sqlite              sidecar (schema v14), with legal holds
    chain.jsonl              the hash chain: a link per change to the backup
  _forgotten/<email>/<run>/     messages forget deleted, held 30 days, + forgotten.csv
                                and meta-details.json (their mailbox details, for undo)
  logs/
    backup.log               output of the scheduled backup (schedule install); not rotated
  offload/
    rules.toml               offload rules (user-written)
    offload-plan.csv         the latest offload plan, input of offload apply
    plans/<utc time>.csv     every plan made, named by its planned time
    offload-apply-log.csv    one row per plan row per apply run, with the plan's time
    batches/<batch>/offloaded.csv  manifest of each trash batch: plan row + batch + trashed
    review/<rule>.html       offload plan --review: a page per rule (senders, subjects)
  restore/
    restore-log.csv          a row per message per restore run (dry run or --yes); last counts
  search/
    search.sqlite            full-text index (schema v1); rebuilt if deleted
  dedup/
    dedup.sqlite             dedup index (schema v5)
    dedup-plan.csv           output of plan, input of apply
    dedup-apply-log.csv      one row per planned removal per apply run; keep it
```

### Databases

| Database | Owner | Contents | Versioning |
|---|---|---|---|
| `msg-db.sqlite` | `backup/gyb.py` | gyb's exact schema: `messages`, `uids`, `labels` (names), `settings` | fixed (gyb `db_version` 6) — never extended |
| `meta.sqlite` | `backup/sidecar.py` | per message: parsed fields (incl. sender name, Reply-To, content hash, header key, list headers, In-Reply-To), thread ID, UTC date, size, `parser_version`; attachments (name, type, size, hash) and recipients; label IDs; label catalogue; `history_id`; a `runs` log of every backup, its file check and count (and prune, before it ran forget); `offloaded`, mail removed from Gmail on purpose; `forgotten`, mail `forget` took out of the backup (no sender, subject or content); `restored`, mail put back and its ID now; `holds`, legal holds and their criteria; for an IMAP account, the UID map with each message's flags (`imap_map`), each folder's counters (`imap_folder`) and what review folders hold (`imap_review`) | `SCHEMA_VERSION` + `MIGRATIONS`; rows go stale by `parser_version` |
| `search.sqlite` | `search/db.py` | per message: account, Gmail ID, path, size, date, sender, subject, `text_version`; an FTS5 index of sender, recipients, subject and body that stores no text (`contentless_delete`, SQLite 3.43+) | `SCHEMA_VERSION` + `MIGRATIONS`; `index.TEXT_VERSION` forces a re-read, independent of `PARSER_VERSION` |
| `dedup.sqlite` | `dedup/db.py` | all accounts' messages (paths relative to `backups.folder`), labels, match groups | `SCHEMA_VERSION` + `MIGRATIONS`; `meta.parser_version` forces a re-parse |

The gyb format is kept exactly (verified byte-for-byte against gyb
1.97), so gyb and anything else that reads it can still use the backups;
`mailcellar restore` replaced gyb's restore (2026-10-25). Anything gyb has
no room for goes in `meta.sqlite`.

## Backup

- **First run** (or `--full`, `--search`, `--refresh-labels`, or expired
  history): list every message, download what's missing (`format=raw`),
  and store the mailbox `historyId` taken before the listing. The first
  run after an account moves between the Gmail API and IMAP also reads
  every message's labels again (`labels_stale`), and label IDs held under
  the other route's names are renamed by name.
- **Later runs:** read Gmail's history since that ID (kept at least a week), look
  up the current state of each changed message, and download new mail,
  update labels, and skip Spam/Trash/Chat — from current state, so a
  repeated run is harmless. The new `historyId` is stored only after a run
  with no failures. Over IMAP the UID map takes the place of history: see
  `imap.py` under Modules.
- **Parse once:** each downloaded message is parsed and written to
  `meta.sqlite` in the same pass; `meta` backfills older mail.
- **Never deletes**: taking mail out of the backup is `forget`'s, asked for
  by hand. Its `--deleted` takes messages permanently gone from Gmail
  (Trash and Spam count as present; `forget.gone_from`), behind a typed
  count and a 10% guard (`forget.deleted_decision`), holding them 30 days.
  Messages recorded in `offloaded` always stay, and count neither toward the
  guard nor as deleted in `count` or a backup run.

## Deduplication

**Matching** (`dedup/match.py`): two copies are the same message when they
have the same **content hash** — the visible text (HTML tags, URLs and
addresses removed) plus every attachment's hash — **and** either the same
**Message-ID** or the same **header key** (From, Date, Subject). Groups are
connected components; each is `cross` (spans accounts) or `within`.
Message-IDs reused for different content are reported, not grouped.
The rule was chosen by checking candidates against real backups: sender,
date and subject alone grouped different messages (two invoices, two
tickets); a hash of the whole body missed re-sends that differ only in
tracking links; and identical visible text is common across genuinely
separate mail, so the content hash is never used on its own.

**Planning** (`dedup/rules.py`), per group, `keep` / `remove` / `review`:

- cross-account: `--keep <account>` keeps that account's copies, or
  `--keep origin` removes only copies auto-forwarded from another account
  (`X-Forwarded-For`), leaving independent deliveries alone;
- within an account: keep one copy from the largest set with the same
  labels; copies with other labels go to review;
- safety rules on every removal: sent/draft copies, a keeper in
  Trash/Spam, stars or user labels the keeper lacks → review.

**Applying** (`dedup/apply.py`): dry run by default. `--label [NAME]` adds
a review label in Gmail; `--trash [NAME]` moves labelled copies to Trash
(recoverable for 30 days). Before touching a message it checks that the
local backup copy exists, the message and its keeper are still in Gmail,
the keeper isn't in Trash/Spam, and the message's labels haven't changed
since the plan. Removing the label in Gmail vetoes a message.

## Restore

`restore/apply.py`, in two steps, passing frozen values (`Candidate` →
`Decision` → `Result`):

1. **`plan()`** (read-only) checks each backup copy (the `.eml` parses and
   matches the sidecar's content hash), reads Gmail's state (one lookup
   per message, or two ID listings above 1,000 messages) and searches for
   matching Message-IDs, comparing the content of a copy found by the hash
   the mailbox's own backup holds for it, else by reading it. Then
   **`decide()`**, a pure function of what was read, picks each message's
   way back: `untrash`, `in gmail`
   (offloaded, already out of Trash), `present` (never offloaded, still
   there), `found` (same Message-ID and content under another ID, from a
   batched `rfc822msgid:` search), `move into` (with `--into`, over IMAP:
   restored before, now in another folder), `import`, or `skipped`
   (unusable backup copy, or the Message-ID held by other content).
2. **`apply()`** (or, for the dry run, the pure `dry_run()`) returns a
   `Result` per decision. It untrashes, moves mail for `--into`, then
   uploads with `messages.import` (Date header as the internal date, spam classifier off) 200 messages at a
   time. Each success is recorded in the source backup's `restored` table
   at once, so a rerun carries on. Imported messages are indexed under
   their new IDs with `gyb.add_copy()` (a hard link to the old `.eml`) in
   the backup of the account restored into.

Gmail matches an import to the message already holding its Message-ID, so
a retried upload returns the same message rather than a copy. A message
with no Message-ID has nothing to match, so `import_messages` sends it
again only after a rate limit, which Gmail refuses before acting on; after
a server error or a timeout it is reported as possibly imported. The old ID
of an imported message stays in the backup, and `superseded_ids()` keeps it
out of reports and dedup. `sidecar.kept_ids()` protects it from
`forget --deleted` if the message was offloaded; otherwise `--deleted` can
take the old ID, and the copy under the new one stays. With `--to`,
restored rows carry the target account and leave the source's offload record alone.

**Other sources** (`restore/sources.py`, `restore/mbox.py`): `--from-mbox`
and `--from-folder` build the same `Candidate`s from an mbox file (a candidate's `span` is where its entry
is; `read_raw()` reads it back) or another gyb folder, parsed once for the
sender, date and content hash. `plan()` and `apply()` are unchanged apart
from that: every message takes the other-account way back (`found` by
Message-ID and content, or `import`), and `apply()` with no source folder
records nothing; each upload is indexed in the target's backup, as for
`--to`, an mbox entry by its bytes (`gyb.add_copy`), since it has no file
to link. The mbox reader splits at `From ` lines at the
start of the file or after a blank line, undoes mboxrd escaping, drops the
headers Takeout adds, and maps Takeout's label names to Gmail's IDs; all of
that is pure.

## Safety model

- Read-only by default: backups, `count`, `meta`, `index`, `match`,
  `plan` and dry-run `apply` use `gmail.readonly`, read-only IMAP
  (EXAMINE, BODY.PEEK), or no mailbox at all.
- On Gmail, `gmail.modify` is requested only for the account
  `apply --label/--trash` or `restore --yes` changes, and held in memory
  for that run, never stored, unless `keep_modify_token` is set; a stored
  modify token also serves read-only requests. It isn't revoked at Google
  afterwards, since that would revoke the read-only token too.
- Over IMAP the password allows everything, so `open_mailbox` refuses a
  change the server can't make safely (`imap.write_refusal`): offload and
  dedup need MOVE and a folder marked `\Trash`.
- Nothing is ever permanently deleted from the mailbox (no `batchDelete`,
  no EXPUNGE), and the backup keeps everything unless `forget` is asked
  for. Restore only adds, and skips what the mailbox already has.
- Opening an account through the Gmail API checks it reached the expected
  mailbox. Over IMAP the only check is that the server accepts the sign-in.

## Testing

`uv run pytest` — no network. Gmail is replaced by fakes:
`FakeMailbox` (`tests/fake_mailbox.py`: one account, providing `Mailbox`,
with history computed from mailbox snapshots) and `FakeService` (the googleapiclient surface, for batching and retries);
`FakeImap` (`tests/fake_imap.py`) stands in for an IMAP server, Gmail's
extensions included; `FakeBackup` builds gyb folders. The `imap_server`
tests (`uv run pytest -m imap_server`, opt-in) run against Dovecot in a
container. Changes are also checked against real
backups, read-only, before they are relied on.

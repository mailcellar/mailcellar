# Changelog

What changed for users in each release. Releases and their dates are on the
[releases page](https://github.com/mailcellar/mailcellar/releases); the format
follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). mailcellar is
in beta, so commands and options may still change before 1.0; what 1.0 will
keep stable is in [What stays stable](docs/reference/stability.md).

## Unreleased

### Changed
- The FAQ says Google's terms appear to rule out Gmail MCP servers that call
  the Gmail API directly from 2027-02-01
  ([FAQ](docs/guide/faq.md#how-does-it-compare-with-other-tools)).
- The reference gives the exit status of more commands; `dedup apply` and
  `offload apply` exit 0 even when some messages failed.

### Fixed
- `backup`, and `restore` into the same account, no longer refuse the backup
  of an IMAP account other than Gmail after its `meta.sqlite` was lost and
  made again ([guide](docs/guide/recovery.md)).
- `backup` refuses an IMAP backup of Gmail made with 0.24.0 or earlier after
  its `meta.sqlite` was lost too, rather than download every message again.
- `restore` with `--to`, `--from-mbox` or `--from-folder` refuses to add mail
  to such a backup, which made the next `backup` download everything again
  ([reference](docs/reference/restore.md)).
- The same options restore into a Gmail account moved between the Gmail API
  and IMAP without a `backup` first.
- A legal hold on a label covers mail `restore` uploads straight away, rather
  than from the next `backup`, where restore made the label or the account had
  moved between the Gmail API and IMAP.
- The recovery guide says how to replace a damaged `.eml` file, and that a
  lost `meta.sqlite` takes your legal holds with it
  ([guide](docs/guide/recovery.md)).
- The guides say to run `schedule install` again after moving the data root.
- The dedup guide says a later `apply --label` puts back a label you removed.
- The `forget` reference says a `meta.sqlite.pre-vN` copy keeps the details of
  forgotten mail until you delete it.
- `hold add` and `hold list` count every message in the backup a hold keeps,
  not only those no earlier hold covers. Forgotten mail it may cover stays
  held but isn't in the count; `hold show` gives its number.
- A data root that can't be created, as on a disk that isn't mounted, gives an
  error naming it rather than a traceback. So does a mistake in
  `settings.toml`.
- `mailcellar --help` lists `offload suggest`, `report protections`,
  `forget --deleted` and `export` to a maildir.
- A Google sign-in cancelled, or with the Gmail permission left unticked, says
  "Google did not grant gmail.…" and what to do, rather than a traceback, and
  the other accounts still run.
- Any other Google sign-in that fails, or that grants more than mailcellar asked
  for, gives an error with the reason, and the other accounts still run. So
  does a `client_secrets.json` that isn't a complete OAuth client, or a machine
  with no browser, for which the [guide](docs/guide/recovery.md) says how to sign
  in on another one.
- A read-only command that finds only a stored modify token, and can't use it,
  signs in for read-only access. It used to ask for modify access and store that
  token whatever `keep_modify_token` said. The warning that such a token is
  getting old names the command that signs in for read-only access.
- A damaged token file, such as an empty one, leads to a new sign-in rather than
  a traceback; an unattended run reports it with the command to run.
- A path such as `~name/mail`, for a user there isn't, gives an error in every
  option that expands `~` and in `cafile` in `imap.toml`, rather than a
  traceback. For a folder from the settings, it says where the path was set.
- A mistake in `accounts.toml` gives an error naming the file, rather than a
  traceback.
- The `fzf` example restores the right message when a sender or subject is
  empty.

## 0.32.1 (2026-12-12)

**Upgrading from 0.32.0:** no database's schema changes. A run that
`forget` held before 0.32.1 still undoes, leaving its rows to
`mailcellar meta`.

### Added
- A guide to asking an AI client about your mail through `mcp`
  ([guide](docs/guide/ai-client.md)).
- The FAQ compares `mailcellar mcp` with Google's Gmail MCP server and
  with ones you run yourself
  ([FAQ](docs/guide/faq.md#how-does-it-compare-with-other-tools)).

### Changed
- The FAQ has a page of its own, apart from Troubleshooting
  ([FAQ](docs/guide/faq.md)).
- The README and the documentation site group the guides by task; the
  README puts the quick start first and says what `mcp` offers.

### Fixed
- `forget --undo` puts back each message's thread, date, size and labels.
  Before, mail the mailbox had already deleted came back without them, so
  `report storage` counted it as freeing nothing
  ([reference](docs/reference/forget.md)).
- The upgrade instructions say what to run when uv finds nothing to
  upgrade just after a release
  ([guide](docs/guide/scheduling.md#after-upgrading)).

## 0.32.0 (2026-12-12)

**Upgrading from 0.31.0:** no database's schema changes.

### Added
- `search --sort relevance` puts the best matches first, a word in the
  subject or sender counting most ([reference](docs/reference/search.md)).
- The MCP `search` tool takes `offset`, to page past the first results.
- `search --snippets` shows a line of each result's body around the words
  found; `--format tsv` and `json`, and the MCP `search` tool, always
  include it ([reference](docs/reference/search.md)).
- Search operators `label:`, `has:attachment`, `filename:`, `cc:`, `list:`
  and `is:bulk`, which work without words too
  ([reference](docs/reference/search.md#operators)).
- `show --thread` prints a message's whole conversation, and the MCP server
  has a `read_thread` tool; search's JSON results carry `thread_id`
  ([reference](docs/reference/search.md#reading-a-thread)).
- The MCP server has a `report` tool, giving the correspondents, volume,
  threads, labels, bulk and storage reports
  ([reference](docs/reference/mcp.md#tools)).

### Changed
- The MCP `search` tool puts the best matches first by default;
  `sort: date` gives the newest first, as before
  ([reference](docs/reference/mcp.md)).
- The MCP server answers in compact JSON, without indentation, so answers
  take less of a model's context.

### Fixed
- The guide to finding mail covers IMAP mailboxes too, rather than
  speaking only of Gmail.

## 0.31.0 (2026-12-12)

**Upgrading from 0.30.0:** no database's schema changes.

### Added
- `mailcellar --version` (or `mailcellar version`) shows the installed
  version.
- The README and the scheduling guide say how to upgrade, and that the
  scheduled backup needs no change afterwards
  ([guide](docs/guide/scheduling.md#after-upgrading)).

## 0.30.0 (2026-12-11)

**Upgrading from 0.29.0:** no database's schema changes.

### Changed
- `backup` adds the new mail to the search index, where one exists, so a
  scheduled backup keeps `search` and `mcp` current
  ([reference](docs/reference/backup.md)).
- `search` takes less time to check an index that is already up to date.

### Fixed
- `backup` reports one message deleted from the mailbox as "1 backed-up
  message was", not "1 backed-up messages were".
- The README and the docs' home page no longer say mailcellar has no mail
  reader, and the README lists `show` and `mcp`.

## 0.29.0 (2026-12-11)

**Upgrading from 0.28.0:** no database's schema changes.

### Added
- `mailcellar mcp` serves the backups to an AI client such as Claude Code
  or Claude Desktop over the Model Context Protocol: read-only tools to
  list the accounts, search the mail and read one message
  ([reference](docs/reference/mcp.md)).

## 0.28.0 (2026-12-11)

**Upgrading from 0.27.4:** no database's schema changes. The first
`search` after upgrading reads every message again, to index the HTML of
mail whose plain-text part is empty (see Fixed); expect it to take a few
minutes on a large backup.

### Added
- `mailcellar show ACCOUNT ID` prints one backed-up message to read,
  offloaded mail included, or as JSON (`--format json`); `--part N --to
  FILE` copies out one attachment.

### Changed
- `search`'s text output gives each result's `mailcellar show` command.

### Fixed
- `search` finds a message by the words in its HTML when its plain-text
  part is empty.

## 0.27.4 (2026-12-11)

**Upgrading from 0.27.3:** no database's schema changes.

### Fixed
- `schedule status` flags an IMAP account with no IMAP password, naming
  the `setup` command that sets one, rather than saying it signs in
  with its password.
- `offload plan` no longer keeps mail as `labelled` for the mark an
  earlier `offload apply --label` or `dedup apply --label` gave it.

## 0.27.3 (2026-12-10)

**Upgrading from 0.27.2:** no database's schema changes.

### Fixed
- A backup that can't reach Google to refresh an account's token reports
  a one-line error for that account and goes on to the others, rather
  than stopping the whole run with a traceback.

## 0.27.2 (2026-11-21)

**Upgrading from 0.27.1:** no database's schema changes.

### Fixed
- `schedule install` no longer refuses an IMAP account, or one read
  through a service account, for having no OAuth token: each is checked
  for what it signs in with, its password or the key, and the error
  names the command that sets up what is missing.

## 0.27.1 (2026-11-21)

**Upgrading from 0.27.0:** no database's schema changes. An iCloud
account's first backup after upgrading reads every folder in full.

### Fixed
- An iCloud account's backup, `count` and `meta` read every folder again.
  Since 0.26.0 each folder was skipped as "Mailbox does not exist":
  iCloud refuses the way mailcellar asked for its change counters when
  opening a folder, so they are now turned on once for each connection
  instead (ENABLE CONDSTORE), on every server that offers that. Nothing
  was taken as deleted from the backup meanwhile.

## 0.27.0 (2026-11-21)

**Upgrading from 0.26.0:** no database's schema changes. `report health`
warns of a Gmail API backup's old start point after a week rather than
four, and `schedule status` with no schedule installed calls a backup
overdue after two weeks rather than eight (see Changed).

### Added
- `report protections` lists, for each message, which of `offload plan`'s
  `keep` names protect it and why `plan` would leave it out, as CSV for
  other tools, with a hash of the Message-ID to join on.

### Changed
- The guides start with Gmail over IMAP, the quickest way in, and say
  "the mailbox" where offloading, dedup and restore work on any account.
  Migrating from gyb shows `setup` for both routes: a gyb backup carries
  on over IMAP with an app password, without downloading anything again.
- `setup --help` no longer says an IMAP account is backed up only, and
  names all three ways to add an account. A server without MOVE is said
  to rule out offload and dedup, not restore.
- `report health` and `schedule status` take Gmail's change history as
  kept for a week, Google's documented minimum, rather than four weeks.
  `health` lists gaps between backups of more than a week, and says the
  next backup "may be a full listing" once its start point is older than
  that; its Runs section still shows whether one was (`expired`).
  `--window-days` defaults to 7. Accounts backed up over IMAP, which has
  no such window, no longer get these warnings. With no schedule installed,
  `schedule status` calls a backup overdue after two weeks, not eight.
- The README and guides give Gmail's change history as kept for at least
  a week, often longer, as Google documents it, rather than about four
  weeks, and say to back up through the Gmail API at least weekly. The
  recovery guide's section is now "A long gap since the last backup".

## 0.26.0 (2026-11-02)

**Upgrading from 0.25.0:** each `meta.sqlite` moves from schema 13 to 14
on first use, with a copy kept beside it as `meta.sqlite.pre-v14`; no
message is parsed again. An IMAP account's first backup reads every
folder in full once, as nothing is saved yet to compare against; a Gmail
account backed up over IMAP gets its categories then too, so expect many
label updates. A backup moved from IMAP to the Gmail API before is
mended by its next backup (see Fixed).

### Added
- Gmail searches over IMAP: an offload rule's `query` and
  `backup --search` work for a Gmail account set up over IMAP, with
  Gmail's own search, and find the same mail as through the API, chats
  aside, which are never backed up. Other IMAP servers still refuse a
  query.
- Gmail's categories over IMAP: a Gmail account backed up over IMAP gets
  each message's category (Primary, Social, Promotions, Updates, Forums)
  from Gmail's own search, kept current, so an offload rule's `category`
  and `report bulk` work for it. Before, only mail backed up through the
  API had one.

### Changed
- An IMAP backup reads only what changed since the last one, where the
  server counts changes (CONDSTORE: Gmail, iCloud, Fastmail and
  Dovecot): folders with no changes are skipped and only changed
  messages fetched. Gmail counts for the whole mailbox, so each folder is
  still asked, briefly. A backup with little new mail is much quicker on
  a large mailbox. `count` does the same; `backup --full` reads every
  folder.

### Fixed
- After a Gmail account moved between the Gmail API and IMAP, the user
  labels its backup already held stopped counting as labels: offload's
  `labelled` keep didn't protect that mail, a rule's `label` and
  `hold add --label` missed it, and `report labels` undercounted. Each
  backup now gives held labels the current route's IDs (`Label_N`
  through the API, the label's name over IMAP), mail no longer in the
  mailbox included, and the first backup after a move to the API reads
  every message's labels again.

## 0.25.0 (2026-11-02)

**Upgrading from 0.24.0:** no database's schema changes. A backup of
Gmail over IMAP made with 0.24.0 or earlier holds IDs made from each
message's headers, and Gmail over IMAP now gives Gmail's own, so
`backup` refuses it: move its folder and the account's anchor
(`<config>/anchors/<email>.json`) aside, keeping both, and back up
again, which downloads everything. A backup put back from an older copy
on purpose is refused too, until its anchor is moved aside
([Recovering](docs/guide/recovery.md#a-damaged-or-lost-data-root)).

### Added
- `setup ACCOUNT --check`, or `setup ADDRESS --imap HOST --check` before
  setting one up, signs in to an IMAP server and says what it offers,
  including the flags each folder keeps, without writing anything. It
  names none of your folders and not your address, so it can go in an
  issue about a server mailcellar hasn't been tried on.
- A restore into Gmail over IMAP of more than about 500 MB, Google's
  daily upload limit for Workspace (it gives none for personal Gmail),
  says so, with a `--limit` that keeps each run under it. Past the limit
  Gmail may slow down or refuse sign-in for up to a day.

### Changed
- Gmail over IMAP (`setup --imap imap.gmail.com`) is now the quick start
  for Gmail, with no Google Cloud project. Its backup is the one the API
  makes, with Gmail's own IDs, threads and labels, but for the
  categories, which only the API gives; a backup moved to IMAP keeps
  those it has. `setup` moves an account either way without downloading
  anything again.
- The check `backup` runs on a slice of the backup after each run also
  compares each file's bytes with the hash chain, as `verify --chain`
  does, so it finds what the content hash misses: a changed header, a
  change to a message with no text or attachments, a change made to
  agree with `meta.sqlite`, and a message no command added.
- A restore's dry run estimates upload time from Google's published
  limit for the Gmail API, at most 4 messages a second, rather than a
  measured 6. Into an IMAP server it gives only the count and size.
- A restore that finds a message already in the mailbox under another ID
  compares their content by the hash the mailbox's backup holds, where
  it has one, rather than downloading the copy.
- `restore --from-mbox` and `--from-folder` add what they upload to the
  backup of the account restored into, as `--to` does, so the next
  `backup` doesn't download it again and a run again skips what it
  uploaded.

### Fixed
- A rewritten hash chain stopped showing once the next command recorded a
  link: `backup`, `restore`, `forget` and `hold` moved the anchor to the
  end of whatever chain they found, so `verify --chain` then checked a
  forged chain clean. They now refuse a chain that doesn't end at the
  link its anchor names. After putting a backup back from an older copy
  on purpose, move its anchor aside first
  ([Recovering](docs/guide/recovery.md#a-damaged-or-lost-data-root)).
  `schedule status` flags a backup the next run would refuse: one whose
  chain doesn't match its anchor, or one missing from where it was.
- `restore --to` into an account whose backup was made with the other
  provider (Gmail through the API, or over IMAP) added the restored mail
  under the other kind of ID. It is now refused, as `backup` refuses
  such a backup.
- A restore run again with `--limit` didn't always carry on where the
  last stopped: into another account, or from `--from-mbox` or
  `--from-folder`, each run took the same oldest messages again, and
  into the same account, messages that couldn't be restored or were
  already back stayed at the front. `--limit` now counts only the
  messages a run uploads or moves.
- A backup of Gmail over IMAP left out archived mail with no label,
  which Gmail keeps only in All Mail. It now reads All Mail for mail in
  no other folder; offload and restore put such mail back there, not in
  a new Archive folder. Copies in several folders are matched by Gmail's
  own message ID rather than downloaded
  ([#181](https://github.com/mailcellar/mailcellar/issues/181)).
- A backup of an IMAP account downloaded each folder whole before saving
  any of it: its progress stood still, the folder was held in memory,
  and a run stopped partway downloaded it again. Messages are now saved
  200 at a time ([#183](https://github.com/mailcellar/mailcellar/issues/183)).

## 0.24.0 (2026-10-31)

**Upgrading from 0.23.0:** no database's schema changes.
An `export --to NAME.mbox` or `NAME.zip` that finds a `NAME.part` left
by an interrupted export now stops; remove it and run the export again.

### Added
- `restore --into FOLDER`, for an IMAP account: everything restored goes
  into that one folder, whatever its labels, and mail an earlier restore
  put back elsewhere is moved there too.
- The FAQ's comparison with other tools includes Thunderbird, and why
  dragging Gmail into its Local Folders frees no space.

### Fixed
- A label with a comma in its name, exported to an mbox file or a maildir
  and restored with `restore --from-mbox`, came back as two labels. The
  export's `X-Gmail-Labels` header now puts such a label in double quotes.
- `export --to NAME.mbox` or `NAME.zip` wrote into a `NAME.part` file
  already there, and deleted it if the export failed, though it might not
  be the export's own. It now refuses one, as a maildir export already
  refused a `NAME.part` folder.

## 0.23.0 (2026-10-31)

**Upgrading from 0.22.0:** no database's schema changes.
A script that passes `restore` or `export` a `--limit` below 1 now stops
with a usage error; leave `--limit` out for no limit.

### Added
- `export --to NAME/` writes a maildir, for mutt, aerc, mu, notmuch or
  Dovecot: every message in `cur/` with its read, starred and draft flags,
  its labels in `X-Gmail-Labels` and in `X-Keywords` as OfflineIMAP
  writes it, and `index.csv`. Like the other formats, it is written under
  another name and renamed when complete.
- `export --attachments` writes the attached files themselves, not the
  messages, to a zip or a folder, each named by its date, sender and
  filename, with `index.csv` naming the message each came from: for
  "every PDF the accountant sent since 2020". `--type` narrows by kind
  (`pdf`), `--inline` adds images shown in the text, and a file sent
  more than once is written once.

### Fixed
- `restore --limit` and `export --limit` refuse a number below 1, as
  `offload apply --limit` and `dedup apply --limit` do: 0 did nothing,
  and a negative number left that many messages off the end.

## 0.22.0 (2026-10-31)

**Upgrading from 0.21.0:** run 0.21.0's `offload plan` once first: rules
with `waive`, `protect` or `except` are now refused, and it shows each
one's rewrite. Scripts and cron lines that call `mailcellar dedup auth`
should call `mailcellar auth`. Make the offload and dedup plans again. In
the header of the apply logs and forget manifests, rename `gmail_id` to
`id` and `keeper_gmail_id` to `keeper_id`; until then `apply`,
`forget --undo` and `forget --empty` stop at them.

### Changed
- The offload plan's `waived` column is `keeps`: the keep names the rule
  applies (`mine;starred;conversations;labelled` by default). Batch
  manifests carry it too; older ones keep `waived`.
- The message ID's column is `id` (a dedup keeper's `keeper_id`), not
  `gmail_id`, in the plans, apply logs, manifests and `dedup match --csv`,
  as in `search` and `export`.
- `dedup apply` upgrades an apply log written with other columns before
  appending to it, as `offload apply` does.
- `offload apply --trash --limit` needs a backup newer than the plan for
  every account in the run, not only those the first N rows are in. To
  trash in one account while another's backup is behind, name it.

### Removed
- Offload rules' `waive`, `protect` and `except`, deprecated in 0.17.0: a
  rule that uses them is refused, and the offload reference shows how to
  write it with `keep` and `keep_if`. A rule that waived only one of
  `thread` and `replied` has no equivalent: `conversations` is both.
- `mailcellar dedup auth`, an alias of `mailcellar auth` since 0.9.0.

### Fixed
- `offload apply --limit` and `dedup apply --limit` counted held mail,
  and (offload) mail not safely in the backup, which every run skips, so
  enough of it at the front of the plan stalled repeated runs. Only mail
  that passes those checks counts now.
- `--limit` refuses a number below 1: 0 did nothing, and a negative
  number left that many rows off the end of the plan.

## 0.21.0 (2026-10-31)

**Upgrading from 0.20.0:** no database's schema changes. A time ago
written as a decimal number of years, in an offload rule's `before` or
`after` (`before = "0.5"`) or in `--before` and `--after`, is now refused
instead of being cut to whole years: write it with a unit (`"6m"`).
`offload plan` stops at such a rule, naming it.

### Added
- `backup` checks the files of part of the backup after each run, as
  `verify` does: an eighth of its messages by default, at least 1,000,
  carrying on from where the last run's check stopped, so a weekly backup
  checks every message in two months. A damaged file makes `backup` exit
  1, `report health` lists each check as a `verify` run, and
  `schedule status` flags damage the last eight checks found.
  `--verify N` checks N messages, `--verify 0` none.
- The backing-up guide has a restic recipe for the second copy of the
  data root: encrypted snapshots, checking one with `verify`, and what
  they keep after `forget`.
- `restore` works into an IMAP server without MOVE, such as iCloud, by
  uploading: mail still in the server's Trash is skipped, saying why,
  until the Trash is emptied. Offload and dedup are still refused there,
  and setup's report says which of them work.
- An offload rule may select by date alone with `scope = "all"`:
  everything from its `after`, if any, to its `before`, less what `keep`
  and `keep_if` keep. A rule with no scope key at all is still refused,
  and `plan` warns about a `scope = "all"` rule that keeps nothing.
- An offload rule's `label`, and `keep_if`'s, may name `INBOX`: mail
  still in the inbox, for an IMAP account that keeps its mail there.
  Any other system label (starred, sent, Trash, a category) is now an
  error instead of silently matching nothing.
- An offload rule's `forget_after` may be written `"7y"`, as `before`
  and `after` write years; it is still whole years, 1 or more.
- `setup --imap` says how offload and dedup will mark mail for review,
  and whether the server keeps keywords in INBOX; where it keeps none,
  it says to review by folder. The dry run of `offload apply` and
  `dedup apply` warns where `--label` would be refused, by a server
  without MOVE or one keeping no keywords.
- `setup ACCOUNT --review MODE` changes an IMAP account's review mode
  alone, without asking for its password. Mail already marked the other
  way stays marked.
- `setup --imap` refuses an Outlook.com, Hotmail, Live or MSN address,
  or Microsoft's servers, before asking for a password, saying why:
  Microsoft takes only OAuth over IMAP.

### Fixed
- Restored mail on iCloud gets its `restored/<date>` keyword: the
  keyword is now written `$mailcellar-restored_<date>`, since iCloud
  refuses a `.` in a keyword. Keywords written the old way still read as
  the same label.
- `report bulk` and `offload suggest` no longer count the label
  `offload apply --label` or `dedup apply --label` adds as one of yours:
  a sender whose mail you had labelled for offloading dropped out of the
  candidates and of `--unsubscribe`'s list.
- `report bulk --unsubscribe` shows a link for mail relayed by a list on
  your own domain, such as a catch-all Google Group, taken from the
  message body, since the relay replaces the sender's List-Unsubscribe
  with its own. It showed none before.
- A time ago in `--before`, `--after` and an offload rule's `before` and
  `after` lost its fraction: `"0.5"` meant now, so a rule with
  `before = "0.5"` selected mail up to today. A decimal is now refused,
  and a time ago may be given in days, weeks, months or years: `90d`,
  `3w`, `6m`, `2y`. A bare whole number is still years (#157).

## 0.20.0 (2026-10-30)

**Upgrading from 0.19.0:** no database's schema changes. Scripts that
still run `backup --prune` or `offload forget` now fail with a usage
error before doing anything; use `mailcellar backup` with
`mailcellar forget --deleted` at a terminal, and `mailcellar forget`, as
0.19.0 said. Nothing reads `<data root>/_pruned/` any more: before
upgrading, put back what you need from it with `restore --from-pruned`,
then delete the folder.

### Removed
- `backup --prune`, with its `--yes` and `--force`: use
  `mailcellar forget --deleted`.
- `restore --from-pruned`, and the pruned batches table in
  `report health`.
- `offload forget`: use `mailcellar forget`.

### Fixed
- A `forget --yes` run stopped part-way left its messages out of the
  backup's hash chain, and some of their files in a folder with no
  manifest: `verify` reported them missing and `verify --chain` failed.
  The next `forget` run with `--yes` or `--undo` now puts them back (#145).
- `restore` into an IMAP account could upload a second copy of a message
  in a folder the server refused, or listed short, in that run: it took
  the message for gone. While a folder is unread, restore now appends
  nothing, and says why (#146).
- `restore` of more than 1,000 messages into an IMAP account stopped with
  "Gmail's search ('in:trash') doesn't apply".

## 0.19.0 (2026-10-29)

**Upgrading from 0.18.0:** no database's schema changes. A script that
runs `backup --prune --yes` now forgets nothing, since forget asks for
the count to be typed and a script has no terminal to type it in: run
`mailcellar forget --deleted` at a terminal when you want that mail
gone. Scripts that run `offload forget` still work, with a
warning; change them to `mailcellar forget`. Batches an earlier
`--prune` moved into `<data root>/_pruned/` are left where they are;
delete the folder once you no longer need them.

### Added
- `forget --deleted` takes out of the backup mail its mailbox has
  permanently deleted and that was never offloaded, as forget does with
  offloaded mail: it is held in `_forgotten/`, `--undo` puts it back
  until `--empty` deletes it (which waits 30 days), and it leaves the
  search index, the dedup catalogue, plans and logs. It lists the
  mailbox itself, stops if more than 10% of the backup would go unless
  `--force`, keeps mail under a legal hold, and combines with `--batch`,
  `--rule` and `--due` in one run.
- The FAQ compares mailcellar with other tools (gyb, Gmvault, mbsync and
  OfflineIMAP, imapsync, MailStore, piler): what each is for, and whether
  it replaces mailcellar or runs beside it.
- The README and the FAQ say that mailcellar is not the paid macOS app
  sold as "Mailcellar" on newmac.app, and where mailcellar comes from.

### Changed
- `offload forget` is now `mailcellar forget`, a command of its own,
  since it acts on the backup rather than the mailbox. Its options are
  unchanged, and its reference is a page of its own (Forgetting mail).
- `backup --prune` now runs `mailcellar forget --deleted` on the account
  after its backup, in place of moving mail into `<data root>/_pruned/`
  for good. Without `--yes` that is forget's dry run, where `--prune`
  used to ask; with `--yes` you type the count, and with no terminal to
  type it in nothing is forgotten. `--prune` can no longer take
  `--folder`.
- `backup` and `count`, when they find mail deleted in the mailbox, now
  point to `forget --deleted` rather than `backup --prune`.
- `forget` and `report health` no longer say a forget run is held "until"
  a date: `--undo` works until `--empty` deletes the run, and the date is
  the first day `--empty` can. `report health`'s column for it is now
  "Can be emptied from" (it was "Held until").
- The documentation site is built with Zensical, Material for MkDocs's
  successor, and has its new look: a plain header and other fonts. The
  addresses of its pages are unchanged.
- The package description on PyPI mentions IMAP accounts as well as
  Gmail.

### Deprecated
These go in a later release:
- `backup --prune`: use `mailcellar forget --deleted`.
- `restore --from-pruned`, which reads the batches `backup --prune` made
  in 0.18.0 and earlier. Mail `forget` takes comes back with
  `forget --undo` while it is held.
- `offload forget`: use `mailcellar forget`.

### Fixed
- `forget --batch`, `--rule` and `--due` took an IMAP account's offloaded
  mail as gone when it sat in a folder the server couldn't read that run;
  it is now listed as couldn't be checked, and left in the backup.

## 0.18.0 (2026-10-29)

**Upgrading from 0.17.0:** no database's schema changes.
`dedup apply --trash` now trashes only removals that a `dedup apply
--label` run labelled: if you added the label to messages by hand, run
`--label` before `--trash`.

### Changed
- `dedup apply --trash` reads only the removals its apply log says a
  `--label` run labelled with that label, and not those a trash run found
  vetoed or trashed, as `offload apply --trash` does: the rest of the plan
  isn't looked up in the mailbox, and `--limit` counts labelled removals
  still to trash. A removal taken out of Trash by hand after a trash run,
  or vetoed, isn't trashed again until a `--label` run labels it again.
  A message labelled by hand, without a label run, is no longer trashed.
  Removals labelled by a version before the log named the label aren't
  trashed either until `dedup apply --label` runs again, which logs them.
  A plan made again after labelling no longer makes `--label` or `--trash`
  refuse the label because the planned messages already carry it.

### Fixed
- A run of `offload forget` or `backup --prune` stopped part-way (a crash,
  Ctrl-C) left a folder with no manifest, and the next run hard-linked its
  files into its own folder: `offload forget --empty` of that run then
  freed no space, and the forgotten mail stayed on disk in a folder
  nothing listed. The next run now moves those files into its own folder,
  so there is one copy under one manifest, and removes the stopped run's
  folder once it is empty.
- `restore` skipped a message it had restored before even when the mailbox
  had lost it since, so `restore --all` after the mailbox was emptied left
  some of the backup out. A restored message now counts as done only while
  the mailbox still has the copy it went back as; one gone since comes back
  like any other, and one still there shows as "already in the mailbox"
  (restored before). `count` reports such mail under "Only in backup", as
  "restored, then deleted", where it hid it before.
- `restore` into an IMAP account shows how far its uploads have got: the
  "Importing" line counts each message as it is appended, and the folder
  reads around each batch keep that line moving rather than replacing it
  with their own, which looked stalled.
- `offload apply --label` and the dry run no longer warn that "the last
  backup ran before the plan was made": that is the normal order (backup,
  plan, label), and only `--trash` needs a backup newer than the plan.
  Both now name the accounts to back up before `--trash` instead; a failed
  or missing backup is still a warning at every step.
- `offload apply --limit` counted messages restored since the plan was
  made, which every run skips (their labels changed with the restore), so
  they took places from messages it could act on. Such messages are now
  left out before the limit, as offloaded ones are, and aren't read.
- `offload apply` said the plan rows it leaves out were "already done",
  which those never labelled or vetoed aren't: it now says they are left
  out and not read, with the reasons as before.

## 0.17.0 (2026-10-28)

**Upgrading from 0.16.0:** each `meta.sqlite` moves from schema 11 to 13
on first use, adding two tables that only IMAP accounts use, with a copy
kept beside it as `meta.sqlite.pre-v13`; no message is parsed again.
Scripts that read `search --format json`, an `export` zip's `index.csv`
or `report --csv` need the new names under Changed (`gmail_id` is now
`id`). Offload rules with `waive`, `protect` or `except` keep working:
`offload plan` warns and shows each in the new keys.

### Added
- Offload rules say what they keep: `keep = ["mine", "starred",
  "conversations", "labelled"]` (the default; `"correspondents"` adds mail
  from anyone you have written to, `keep = []` keeps nothing), and
  `keep_if`, a table of scope keys that must all match, or a list of them
  of which any one keeps a message: `keep_if = [{ sender =
  "@insurer.example" }, { subject = "invoice", larger_than_mb = 1 }]`. The
  plan's Rules table has a Keeps column in place of Waived and Added, and
  kept mail is counted per `keep` name, a conversation once however many
  reasons keep it.
- Offload rules have four more keys. `bulk = true` selects mail sent in
  bulk, by the same signal `report bulk` uses. `to` selects by recipient
  (To, Cc or Bcc), an address or `@domain`. `attachment` selects by
  attachment kind: `any`, `image`, `pdf`, `video`, `audio`, `office` or
  `archive`. `after` sets the oldest date a rule takes, as `before` sets
  the newest; the plan's Rules table shows it. The first three work in
  `keep_if` too.
- `offload plan --try RULE` plans one more rule without editing the rules
  file, written as the inside of a TOML inline table: `--try 'bulk = true,
  before = "2017-01-01"'`. It runs after the file's rules (`--rules none`:
  alone), shows only its own results, writes no plan unless `--plan FILE`
  is given, and ends with the rule as a `[[rule]]` table to paste in.
- `offload suggest` drafts rules from the backup, per account: mailing
  lists and bulk senders the bulk report calls candidates, automated
  senders (`noreply@` and the like) never engaged with, and large mail.
  Each is printed as a `[[rule]]` table, planned after the rules file's
  rules, with what it would take and one line per source; `--append` adds
  them to the rules file, commented out. It never sets `forget_after`.
- `report bulk --unsubscribe` lists where to unsubscribe from each
  candidate, read from its most recent message: the List-Unsubscribe link
  (`https:` only) and address (`mailto:`), whether it offers one-click
  unsubscribe, and a note when the link's domain isn't the sender's.
  Nothing is opened or sent.
- IMAP accounts can be backed up: `mailcellar setup ADDRESS --imap HOST`
  asks for the password, signs in, and keeps the server in the account's
  `imap.toml` and the password owner-only beside it. `backup`, `count`,
  `meta`, `verify`, `schedule`, `search`, `export`, holds and the reports
  work on it as on Gmail. Read-only: nothing on the server changes, not
  even a message's read state. Folders and flags become labels; Junk and
  Trash are left out, as Spam and Trash are for Gmail. A new guide
  covers it.
- `offload apply` and `dedup apply` work on IMAP accounts whose server has
  MOVE and a special-use Trash: `--label` marks each candidate with a
  `$mailcellar-` keyword (clear it in a mail client to keep the message),
  `--trash` moves what is still marked to Trash and confirms it there.
  Nothing is expunged; other servers are refused, saying what's missing.
  A folder that keeps no keywords fails its own mail; a server that keeps
  none is told to review by folder.
- `restore` works on IMAP accounts: an IMAP backup goes back into its
  account, or another IMAP account. Mail still in Trash is moved back to
  the folders it lived in; mail the server no longer has is appended with
  its flags and date, under the same ID where the server stores it
  unchanged; restore reads each message's ID back from what the server
  stored. `restore --to` also goes between
  Gmail and IMAP accounts: Gmail labels become folders (archived mail
  into Archive, Important and the categories left out), IMAP folders
  become labels.
- `setup --imap --review keyword|folder` chooses how offload and dedup
  mark an IMAP account's mail for review: a `$mailcellar-` keyword, or a
  move into a `mailcellar/review/` folder (moving it out keeps it), the
  folders it came from recorded in the backup. Setting an IMAP account up again
  keeps its port, username, CA file and review mode unless given.

### Changed
- Report columns that named Gmail name the mailbox, for IMAP accounts:
  `report health`'s "Deleted in Gmail" and "Not yet gone from Gmail" are
  "Deleted in mailbox" and "Not yet gone from mailbox", and `report
  storage`'s "Gmail ID" is "ID". `report --csv`'s headers change with them.
- The message ID's field is `id`, not `gmail_id`, in `search --format json`
  and in an `export` zip's `index.csv`: it is the backup's ID, Gmail's or
  an IMAP account's. Plans, apply logs and manifests, which mailcellar
  reads back, keep calling it `gmail_id`, and the restore log `source_id`.
- Offload rules' `waive`, `protect` and `except` are deprecated, to be
  removed at 1.0. They still work, can't be mixed with `keep` and `keep_if`
  in one rule, and `offload plan` warns about each rule that uses them with
  the rule in the new keys: `except = { a = …, b = … }` is `keep_if = [{ a
  = … }, { b = … }]`. A rule that waives one of `thread` and `replied` but
  not the other can't be written with `keep`; it keeps working, and its
  warning says so. The plan's kept rows say "kept: yours", "kept: a
  conversation you were in", "kept: labelled", "kept: keep_if", and
  `--csv`'s rules table has Keeps in place of Waived and Added; the plan
  CSV's `waived` column is unchanged.

### Fixed
- A new data root is created owner-only (mode 700), as the config folder
  is: it used to take the umask's mode, usually 755, so other users on the
  machine could read the backed-up mail. A root that already exists keeps
  its mode; `chmod 700` it to close it.
- `restore`'s notes reach its log. A restored message whose restore label
  couldn't be added (or, on an IMAP account, whose offload mark couldn't be
  taken off) gets a second row with the note; the note used to be lost,
  the message's row having been written before it.
- Output names the account's mailbox rather than always Gmail: on an IMAP
  account, offload, dedup and restore speak of "the server". Reasons that
  hold for either kind of account now say "its mailbox": a skipped
  message is "no longer in its mailbox" or "couldn't read it from its
  mailbox", and restore's outcome "already in the mailbox" (they were
  "… Gmail"). Commands' help, the reports' notes and the
  docs cover IMAP accounts.

## 0.16.0 (2026-10-27)

**Upgrading from 0.15.2:** nothing to do: no database's schema changes,
and accounts set up before keep signing in as they did; the service
account applies only to an address set up with `--service-account`.

### Added
- Workspace accounts can be backed up through a service account with
  domain-wide delegation, so backups run unattended with no sign-in and
  no token to renew: `mailcellar setup ADDRESS --service-account KEY`
  installs the key once for the domain, owner-only, marks that address
  to read through it (others in the domain keep their own sign-in), and
  checks it.
  Read-only, and only that: anything that changes Gmail still needs the
  user's own sign-in. `config` and `schedule status` show it, and a
  scheduled backup the key is refused for is recorded as a failed run
  (`access-refused`). A new guide covers the Admin console and Google
  Cloud steps.

### Fixed
- `restore` no longer uploads a message with no Message-ID a second time
  after a server error or a timeout, when Gmail may have stored the first
  upload: it reports it as possibly imported instead, so a second copy
  isn't made. It is still retried after a rate limit.
- `setup` creates a new config folder readable only by you; it was left
  open to other users (listing the account names) when `setup` made it.

## 0.15.2 (2026-10-27)

**Upgrading from 0.15.1:** nothing to do: no database's schema changes.

### Changed
- `offload plan` and `offload forget --due` warn about a rule whose
  `forget_after` is no longer than its `before`, which would make all it
  offloads due to be forgotten as soon as Gmail has deleted it.

### Fixed
- `restore --from-folder` reads only files inside the gyb folder: an entry
  in its index naming a file outside it (an absolute path, or one through
  `..`) is skipped with a warning, where it would have been read and
  uploaded into Gmail. `backup --prune` likewise moves nothing outside the
  backup.
- The crontab line `schedule install` prints escapes `%`, which cron reads
  as the end of the command, so a data root or log path holding one no
  longer stops the scheduled backup.
- A token or OAuth client written by two commands at once (the scheduled
  backup and one typed by hand) is no longer left broken: each write has
  a temporary file of its own.
- `restore --to ACCOUNT` refuses an account that has been backed up before
  when its backup isn't there (a volume not mounted), as `backup` does,
  where it started a new backup in its place holding only the restored
  messages, which then kept `backup` from noticing.
- `dedup apply` and `offload apply` ask the legal-hold check about every
  planned message, so one the sidecar doesn't know (a gyb-era backup that
  hasn't been through `mailcellar meta`) counts as held where a hold
  could cover it, where it was never looked at and could be trashed.
- The hash chain's file is locked while a link is appended, so two
  commands running at once (the scheduled backup and one typed by hand)
  no longer write links to the same previous link, which `verify --chain`
  reported as a broken chain; a second genesis appends nothing.
- `backup --prune` and `offload forget` change the backup's index only
  when they finish, so one stopped part-way (Ctrl-C, a crash) leaves it as
  it was, and the next run finds the files already moved and lists them
  as moved, so `restore --from-pruned` can bring them back, where it said
  "was missing".
- `backup --prune --force` counts the messages by year in chunks, so it
  no longer fails with "too many SQL variables" above about 32,000.
- A legal hold naming parties now holds a message whose addresses weren't
  read (a parse that failed), as it does other mail whose facts aren't
  known, where it let such a message go.
- `report health` and `schedule status` warn when the offload rules can't
  be read, where they showed nothing due under retention.
- A number of years (`--before 5`, `forget_after`) counted from 29 February
  lands on the 28th in a year without one, where it failed.
- Removing the `offload-candidate` label after a restore finds a label
  whose name differs only in case, as adding it does.

## 0.15.1 (2026-10-27)

**Upgrading from 0.15.0:** nothing to do: no database's schema changes.

### Fixed
- A full backup (`--full`, `--refresh-labels`, or a history too old to
  use) no longer downloads every chat only to skip it: it lists the chats
  by their label and leaves them out. Chats are still not backed up.
- `export` writes Gmail's system labels by Takeout's English names
  (`Inbox`, `Important`, `Category Updates`) rather than their IDs
  (`INBOX`, `IMPORTANT`, `CATEGORY_UPDATES`), in the mbox's
  `X-Gmail-Labels` header and in `index.csv`, and puts your own labels
  first. Readers of Takeout's mbox didn't know the IDs: Bichon filed
  every message under a system label and dropped the user labels.
  `restore --from-mbox` reads both forms, so older exports still restore.

## 0.15.0 (2026-10-27)

**Upgrading from 0.14.0:** nothing to do: no database's schema changes.

### Added
- Retention: an offload rule's `forget_after = N` forgets the mail it
  offloaded once it is more than N years old (from the message's date),
  with `offload forget --due` (`--rule` to narrow it), through forget's
  checks and 30-day hold; mail still in Gmail and mail under a legal hold
  are never forgotten. `offload plan`, the review pages, `report health`
  and `schedule status` show the policy and what is due, and the hash
  chain's forget link names the rules.

### Fixed
- `backup` refuses an account it has backed up before (its hash chain
  anchor is in the config folder) when the backup isn't there, creating
  nothing, where it started a new full backup in its place: on a data
  root whose volume wasn't mounted, that meant the wrong disk, and
  unencrypted. The other accounts still run, and the exit status is 1.

## 0.14.0 (2026-10-27)

**Upgrading from 0.13.1:** each backup's `meta.sqlite` moves to schema 11
the first time a command writes to it (`backup`, `meta`, `hold add`); until
then the reports ask you to run `mailcellar meta`. 0.13.1 can't read schema
11: mailcellar copies the old file to `meta.sqlite.pre-v11` next to it first,
so to go back, put that copy back.

### Added
- Legal holds: `mailcellar hold add NAME --reason TEXT` with `--party`,
  `--after`, `--before`, `--label`, `--id` and `--until` keeps the mail it
  covers, now and as more arrives: `offload apply` and `dedup apply` leave
  it in Gmail, and `backup --prune`, `offload forget` and `--empty` leave it
  in the backup. `hold list`, `show` and `release`; placing and releasing
  are recorded in the hash chain. `export --hold NAME` copies the mail out,
  and `report health` lists the holds, warning when backups lapse.

## 0.13.1 (2026-10-27)

**Upgrading from 0.13.0:** nothing to do: no database's schema changes.

### Fixed
- `report health` prints each hash chain's head hash in full, so it can be
  noted down; the text report cut it at 42 characters.
- `auth --scope readonly` makes a read-only token when the account has a
  stored modify token, where it reported "OK (via gmail.modify)" and made
  none, so backups kept running with modify access.
- `verify` counts messages with no text or attachments to hash (a body of
  only links, images or nothing) apart, as having nothing to compare,
  instead of as unchecked with advice to run `mailcellar meta`, which
  changed nothing; one recorded empty that has text now is reported as
  changed.
- `restore` checks each backup copy's bytes against the SHA-256 its hash
  chain recorded before uploading (for `--from-pruned`, the one the prune
  recorded; for `--from-folder`, that folder's own chain), and skips one
  that differs. It compared only the content hash, which leaves out
  headers and links and is empty for a message of only links or images,
  so such changes went through.
- `verify --help` and the reference say that plain `verify` checks a
  message's content, not every byte, and that `--chain` checks the bytes.

## 0.13.0 (2026-10-27)

**Upgrading from 0.12.0:** no database's schema changes. The first `backup`
of each account starts its hash chain by reading every `.eml` once, which
adds a little time to that run; `verify --chain` can check it from then on.

### Added
- Tamper evidence ([#70](https://github.com/mailcellar/mailcellar/issues/70)):
  each backup folder keeps a hash chain, `chain.jsonl`, recording what
  every `backup`, `restore`, `--prune` and `offload forget` added or
  removed, with each file's SHA-256, and its latest link is kept in the
  config folder too. `verify --chain` checks every file against it and
  fails on a change, a loss or an addition no command made, even if
  `meta.sqlite` was changed to agree. `report health` shows each chain's
  head. The first `backup` after upgrading starts the chain by hashing
  every file once.

### Fixed
- `restore` creates a user label whose name Gmail reserves (`Muted`,
  `Archive`, `Bin` and others) as `_Muted` and so on, as gyb does;
  Gmail refuses those names (HTTP 400), as gyb's users found.
- `restore --from-mbox` maps a Takeout's system label names in any of the
  73 interface languages to Gmail's own (from gyb's list), where only
  English names were mapped and others became user labels such as
  "Posteingang".
- `restore` uses an existing label whose name differs only in case
  (`Furniture` for `furniture`), as Gmail treats them as one, where it
  stopped with "Label name exists or conflicts". A label Gmail still
  refuses now costs that message the label, noted in the log, instead of
  stopping the restore.
- `restore --from-mbox` reads non-ASCII label names written as plain UTF-8
  in `X-Gmail-Labels`, where they became labels of replacement characters.
- `restore`'s summary names the label restored mail carries (`--label`),
  not always `restored/`.
- `restore --from-mbox` finds the end of a message's headers when a header
  line ends in LF and the blank line after it in CRLF, where it took the
  whole message for headers and could drop a body line that looked like
  `X-Gmail-Labels`.
- `restore` gives a message with no Date header, or an unreadable one, a
  Date from the backup's recorded date, where Gmail dated it at the moment
  of the restore (and dropped an unreadable header). The backup's file is
  unchanged; `--from-mbox` is left as it was.
- `restore` writes its log a row per message as it goes, so a run that is
  interrupted or fails leaves a log of what it did; it wrote nothing until
  the end.

## 0.12.0 (2026-10-26)

**Upgrading from 0.11.0:** nothing to do: no database's schema changes.

### Added
- Offload rules take `query`, a Gmail search written as in Gmail's search
  box (`"has:attachment filename:pdf"`). `offload plan` asks Gmail which
  messages it finds, read-only, and selects those the backup has; the
  rule's cut-off, exceptions and protections still apply. `offload plan`
  takes `--config` for it ([#73](https://github.com/mailcellar/mailcellar/issues/73)).
- Each `offload plan --review` page opens with what its rule selects, in
  one line: its scope keys, cut-off and exception.
- `report health` lists the forget runs held in `_forgotten/`, with when
  each hold ends and which are due for `offload forget --empty`; `offload
  forget` says when runs are due, so held mail isn't kept by oversight.

## 0.11.0 (2026-10-26)

**Upgrading from 0.10.0:** each backup's `meta.sqlite` moves to schema 10
the first time any command opens it, and 0.10.0 can't read schema 10.
mailcellar copies the old file to `meta.sqlite.pre-v10` next to it first;
to go back to 0.10.0, put that copy back.

### Added
- `offload forget` deletes offloaded mail from the backup once Gmail has
  deleted it too, for mail that shouldn't be kept at all. It takes only
  messages a backup recorded gone and Gmail confirms gone, holds their
  files 30 days in `_forgotten/` (`--undo` puts them back, `--empty`
  deletes them), and removes every trace from the backup's databases,
  the search index, the dedup catalogue, plans, logs and manifests. A dry
  run unless `--yes`, which asks for the count to be typed.
- A command reference on the documentation site, one page per command, with
  every option listed. A test fails when `--help` lists an option the
  reference doesn't name.
- Guides for backing up and keeping the backup safe, removing duplicate mail,
  restoring mail, and finding mail and deciding what to offload.
- `search --format tsv|json` prints one line per result, with the account and
  Gmail ID, for scripts and pickers such as fzf; the finding-mail guide has
  a recipe.

### Changed
- Before a schema migration, `meta.sqlite` is copied to `meta.sqlite.pre-vN`
  next to it, untouched, so the old version survives a migration that goes
  wrong. An existing copy is never overwritten.
- `backup --sync` is now `backup --prune`, which says what it does: move mail
  permanently deleted from Gmail out of the backup, into `_pruned/`, the name
  `restore --from-pruned` already used. `--sync` is no longer accepted.
- Long steps show their progress the same way everywhere: how many of how
  many, the rate, the time so far and about how long is left, on one line
  that a terminal rewrites in place, or logged about once a minute when
  stderr isn't a terminal. Reading Gmail before an apply and trashing,
  which showed nothing before, now show it too; `-q` turns it off. The
  estimate waits for ten seconds of work, and leaves out time spent waiting
  for Gmail's rate limit.
- `restore --id` and `export --id` find a message anywhere in the backup,
  not only among offloaded mail; before, a message that was never offloaded
  needed `--all` as well. `--offloaded --id` still looks only at offloaded
  mail. Mail Gmail still has is left alone, as with `--all`.
- The README is now a landing page: a short quick start, with the guides and
  the command reference on the documentation site.
- `report --help` lists `senders`, which it left out before.
- `report senders --help` no longer lists `--folder`, which the command fills in
  from the account.
- `offload apply --trash` and `dedup apply --trash` move messages to Trash a
  thousand per Gmail call (adding the `TRASH` label with `batchModify`)
  instead of one call per message, which Gmail held to about 5 a second.
  Each message is then read back, and only one Gmail shows in Trash is
  recorded as trashed. `restore --yes` moves offloaded messages out of Trash
  the same way, removing the label and reading each back.
- `backup --refresh-labels`, and a backup that finds labels changed on
  thousands of messages, read labels by listing the mailbox label by label,
  500 messages per Gmail call, instead of one lookup per message: about a
  minute for 50,000 messages instead of about 14.

### Removed
- `run.sh`, a wrapper around `mailcellar backup`, `count` and `meta`. Run
  `mailcellar` directly.

### Fixed
- `search` no longer stops with an SQLite error on a query containing a NUL
  character; the NUL counts as a space. Found by the new property tests.
- `offload apply` and `dedup apply` no longer stop the whole run when Gmail
  won't answer for a few messages: those are skipped, with the reason in the
  log, and the next run tries them again. Gmail's transient 400
  "Precondition check failed" is now retried like a rate limit.
- `offload apply --trash` reads from Gmail only the messages a `--label` run
  labelled, not every remaining plan row; with nothing labelled, it says so
  at once instead of reading the whole plan.

### Security
- mailcellar requires certifi 2026.10.19 or later, the CA bundle its
  connections to Google trust. Earlier versions trust emSign root
  certificates whose intermediates' keys were compromised
  ([GHSA-6q48-6c7w-9gw2](https://github.com/certifi/python-certifi/security/advisories/GHSA-6q48-6c7w-9gw2)),
  which would let someone on the network impersonate Google. Upgrade an
  existing install with `uv tool upgrade mailcellar`.
- The `gmail.modify` token, which can label and trash mail, is no longer
  stored. `dedup apply`, `offload apply` and `restore --yes` sign in when
  they run and hold the token in memory until they end, so a copy of the
  config folder can read the mailbox but not change it. A stored
  `token-modify.json` is used once more by the next of those commands, then
  deleted; if the account has no read-only token, it says to run
  `mailcellar auth ACCOUNT --scope readonly` before the next unattended
  backup. `keep_modify_token = true` in `settings.toml` stores it as before,
  and `auth --scope modify` only stores a token with that setting.
- Token files and `client_secrets.json` are owner-only from the moment they
  are written. Before, a token was written with the umask's permissions,
  often readable by other users, and made owner-only just after; replacing
  a client kept the old file's permissions until then. Each is now written
  to a new owner-only file and renamed into place, so an interrupted write
  also leaves the old file whole.

## 0.10.0 (2026-10-26)

### Added
- `mailcellar setup` adds an account from a downloaded OAuth client: it
  copies the client into the config folder, lists the account in
  `accounts.toml` and signs in, read-only.
- A documentation site on GitHub Pages, built from `docs/`.

### Changed
- Token files are named `token-<scope>.json`, not `dedup-token-<scope>.json`.
  mailcellar renames existing ones on first use.

## 0.9.0 (2026-10-25)

The first release, classified beta. It brings together:

- **Backup** in gyb's format, incremental by Gmail's change history, for
  several accounts, with `count`, `meta` and `verify`, and `backup --sync` to
  move mail permanently deleted from Gmail into `_pruned/`.
- **Scheduled backups** (`schedule install`, `status`, `remove`) and
  `backup --unattended`; a warning before Testing-status OAuth tokens expire,
  and `auth --renew`.
- **Deduplication** within and across accounts (`dedup index`, `match`,
  `plan`, `apply`), staged through a review label and Trash.
- **Offloading** old mail by rule (`offload plan`, `apply`), with review
  pages per rule and the space each batch freed in `report storage`.
- **Restore** of offloaded mail, whole backups, mail into another account,
  and mail from a pruned batch, an mbox file or another gyb folder; selections
  narrowed by date, label or sender.
- **Search** of the backups, offloaded mail included, and **export** as an
  mbox file or a zip.
- **Reports**: storage, bulk, volume, threads, labels, correspondents,
  health and senders.
- Guides for setting up Google Cloud, migrating from gyb, offloading,
  recovery and troubleshooting.
- The data root defaults to `~/mailcellar`, not `./data`.

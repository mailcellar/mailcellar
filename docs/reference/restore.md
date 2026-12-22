---
description: "Reference for mailcellar restore: every option for putting backed-up mail back into Gmail or an IMAP mailbox, or restoring from an mbox file or a gyb folder."
---

# Restoring mail: restore

`restore` puts backed-up mail back into its mailbox, Gmail or IMAP:
offloaded messages, or a whole backup, into its own account or another
configured one. Without `--yes` it is a dry run, which checks the backup
and the mailbox and says what it would do. IMAP accounts restore the same
way, and mail goes between
Gmail and IMAP accounts with `--to`, labels and folders mapped by the
target; see [Backing up an IMAP account](../guide/imap.md#4-restore).

```bash
mailcellar restore personal --batch 2026-01-15-093000   # dry run of one offload batch
mailcellar restore personal --batch 2026-01-15-093000 --yes
mailcellar restore personal --rule "old work mail" --limit 100 --yes
mailcellar restore personal --id 18c0ffee0000abcd --yes
mailcellar restore personal --offloaded                 # everything offloaded
mailcellar restore personal --all                       # the whole backup
mailcellar restore work --all --to personal --label-prefix work   # into another account
```

Batch names are the folders in `<data root>/offload/batches/`. `--limit`
takes the oldest messages first, and repeated runs carry on where the
last one stopped: mail already in the mailbox, or that can't be restored,
doesn't count toward it. Into Gmail over IMAP, a restore that would upload
more than about 500 MB says so, with a `--limit` that stays under it, and
uploads all the same with `--yes`. That is Google's daily limit for
Workspace accounts; it gives none for personal Gmail.

<a id="narrowing-a-selection"></a>**Narrowing a selection.** Any of the
selections above can be narrowed, so "last year's mail from one sender"
needs no ID lookup first:

```bash
mailcellar restore personal --all --after 2025-01-01 --before 2026-01-01 --sender @example.com
mailcellar restore personal --offloaded --has-label projects --sender alex@example.org
```

- `--before DATE` keeps mail older than the date, `--after DATE` mail from
  that date on. A date is `YYYY-MM-DD` (UTC) or a time ago (`90d`, `3w`, `6m`, `2y`).
- `--has-label NAME` keeps mail with that user label, by name, ignoring case
  (system labels such as `INBOX` don't count). It is not `--label`, which
  names the label that restored mail gets.
- `--sender` keeps mail from an address, or from any address at a `@domain`,
  ignoring case; it goes by the From address, so a relayed message counts as
  from its relay. `--has-label` and `--sender` can be repeated: mail matching
  any one of the values stays.

Everything given has to hold at once, and none of them is a selection by
itself: name `--all`, `--offloaded`, `--batch`, `--rule` or `--id` too.

**How each message comes back** (the first that applies):

- **restored before, and the mailbox still has that copy:** left alone
  ("restored before" in the log); restored before and gone again since, it
  comes back by the ways below, like any other;
- **still in the mailbox's Trash** (on Gmail, within 30 days of the
  offload): moved out, keeping its ID, labels and thread;
- **offloaded, but already out of Trash** (moved by hand): recorded and
  relabelled;
- **never offloaded and still in the mailbox** (with `--all` or `--id`): left
  alone;
- **gone, but the mailbox has the same Message-ID and content** under another
  ID: recorded as that message;
- **gone:** uploaded from the backup with its labels, apart from those
  the mailbox won't take (on Gmail: Trash, Spam, chat, superstars) and the
  offload and dedup labels. The upload keeps the original date; Gmail
  threads it by its headers.

Mail deleted from the backup by `forget` can't be restored; a
selection by `--batch`, `--rule` or `--id` that includes some says so.

Restored messages lose the offload label and gain `restored/<date>`
(`--label NAME` to choose another), so a restore can be found and undone.
Over IMAP that label is a `$mailcellar-` keyword, added only where the
server keeps keywords.
On Gmail, a user label whose name Gmail reserves (such as `Muted`,
`Archive` or `Bin`) is created as `_Muted` and so on, as gyb does; a label the account
already has is used as it is. A message with no Date header, or one Gmail
can't read, is given one from the date the backup recorded, since Gmail
would otherwise date it at the moment of the restore; the backup's file is
left as it is, and the log says so (not for `--from-mbox`, which records
no date). First, each selected message's backup copy is checked against the SHA-256 its
hash chain recorded, so a copy changed or damaged since it was backed
up, headers and links included, is skipped and logged; a backup from before the chain is checked
by its content hash only. A message that fails the check is skipped even if
it is still in Trash and needs no upload. So is one with no current row in
`meta.sqlite` ("sidecar row is stale" or "not in the sidecar" in the log):
run `mailcellar meta`, then restore again. The backup indexes each new ID, sharing the existing `.eml`, so the
next backup doesn't download it again. On Gmail, a message whose Message-ID
Gmail already holds with *other* content is skipped: Gmail would match the
upload to that message instead of storing this one. A message with no
Message-ID is uploaded again after an error only if Gmail refused it for
its rate limit: after a server error or a timeout Gmail may have stored
it, and a second upload would store a second copy. Such a message is
reported as failed, "it may have been imported"; look for it in Gmail
before running the restore again, which would upload it again.

**Into another account** (`--to`): every message is looked up by
Message-ID there, and new IDs go into that account's backup. With `--yes`
it asks for modify access to that account when it runs (for a Gmail
account). `--label-prefix P` nests the backed-up user labels under `P/`;
`--strip-labels` restores none, so the messages arrive archived with only
the `restored/` label.

<a id="into-one-folder"></a>**Into one folder** (`--into FOLDER`, IMAP only):
every message restored goes into that folder instead of the folders its
labels map to, with its read and starred state. Running it after a restore
by labels gathers that restore's mail:

- mail restored before and still on the server is moved into the folder:
  one copy of each, the others left where they are (the log says how
  many);
- mail still in Trash is moved into the folder, not back to its own folders;
- mail no restore put on the server is left alone, and so is restored mail
  you have put in Trash since.

Restore knows what it put back from its records, in the backup restored
from and in the target account's own backup. Moving needs MOVE: on a server
without it, `--into` only uploads. Into a Gmail account,
`--strip-labels --label NAME` gives every message one label instead.

**How long it takes:** the dry run checks every `.eml` file and looks each
message up in the mailbox, so on a large backup it takes minutes. On Gmail,
messages still in Trash come out a thousand per call, then each is read back to
confirm it left Trash, so thousands take about a minute. Uploads through
the Gmail API go at most 4 a second, Google's limit for one account (6,000
quota units a minute, 25 an upload), so the dry run's estimate for 4,500
messages is about 19 minutes and for 50,000 about 3½ hours; large messages
take longer. An IMAP server sets its own pace, so there the dry run gives
only the count and size. Progress lines go to stderr (`-q` turns them off); run
large restores in the background.

Runs are logged in `<data root>/restore/restore-log.csv`, a row per message
as it is done, so an interrupted run's log shows how far it got; each
restored message is also recorded in its backup's `meta.sqlite`. A message
restored whose marks then went wrong (its offload mark left on, the
restore label not added) gets a second row with the note; its last row
is the one that counts. How it works:
[docs/architecture.md](../architecture.md#restore).

**From elsewhere.** Two other sources hold mail that isn't in a backup's
index. Each restores every message it holds, narrowed by `--id`, `--before`,
`--after`, `--has-label`, `--sender` and `--limit`, with the same dry run
and `--yes`:

```bash
mailcellar restore personal --from-mbox ~/Takeout/Mail/All.mbox --yes
mailcellar restore personal --from-folder /Volumes/old/GYB-GMail-Backup-old@example.org
```

- `--from-mbox FILE`: a Google Takeout export, or a file `mailcellar export`
  wrote, into ACCOUNT. Labels come from each message's `X-Gmail-Labels`
  header (Takeout's names such as `Inbox` or `Category Updates` become
  Gmail's own; its `Opened` and `Archived` markers are not labels), and that
  header and `X-GM-THRID` are taken off before upload. In the log the
  messages are `mbox-1`, `mbox-2`, … in file order.
- `--from-folder DIR`: a gyb backup folder from elsewhere (another
  machine, an old account), into ACCOUNT. It is only read.

None of these has IDs that mean anything in the account restored
into, so each message is looked up there by Message-ID and content, as
with `--to`: recorded if the mailbox has it, uploaded otherwise. The
source is only read. What is uploaded goes into the backup of the account
restored into, as with `--to`, so a run again finds it there without
reading it back, and the next `backup` doesn't download it. That backup is
refused if it isn't where it was (a disk not mounted) or was last made
through the other provider (the account set up with Gmail since an IMAP
backup, or the other way round); a first backup of the account starts with
what is restored. After moving a Gmail account between the Gmail API and
IMAP, run `mailcellar backup` for it before restoring into it this way or
with `--to`.

## Options

`restore ACCOUNT` takes the backup to read from: an address, config name or
a unique part of an address. With `--from-mbox` or `--from-folder` it is the
account restored into. Without `--yes` it is a dry run.

**Which messages** (at least one, from the backup):

| Option | What it selects |
| --- | --- |
| `--batch BATCH` | An offload batch (repeatable) |
| `--rule RULE` | An offload rule (repeatable) |
| `--id ID` | A message's ID in the backup, offloaded or not (repeatable); with `--offloaded`, only if it was offloaded |
| `--offloaded` | Every offloaded message |
| `--all` | Every message in the backup; those still in the mailbox are left alone |

Different ones given together must all match: `--batch` with `--rule` takes
only that batch's mail from that rule. `--all` can't be combined with
`--batch`, `--rule` or `--offloaded`. `export` selects the same way.

**Narrowing**, combined with any of the above; all must hold:

| Option | What it keeps |
| --- | --- |
| `--before DATE`, `--after DATE` | Mail older than, or from, the date: `YYYY-MM-DD` (UTC) or a time ago (`90d`, `3w`, `6m`, `2y`) |
| `--has-label NAME` | Mail with this user label, ignoring case (repeatable: any of them) |
| `--sender ADDRESS`, `--sender @DOMAIN` | Mail from this From address, or any address at the domain (repeatable: any of them) |

**From elsewhere**, instead of the backup (one of):

| Option | What it reads |
| --- | --- |
| `--from-mbox FILE` | An mbox file: a Google Takeout export, or one `export` wrote |
| `--from-folder DIR` | A gyb backup folder from elsewhere, read as it is |

**Where it goes and what it is labelled:**

| Option | What it does |
| --- | --- |
| `--to ACCOUNT` | Restore into this configured account instead; its backup gets the new IDs (a first backup of it starts with them). Refused if that account has been backed up before and its backup isn't there, as `backup` refuses it |
| `--label NAME` | The label restored messages get (default `restored/<today>`) |
| `--label-prefix P` | Nest the backed-up user labels under `P/` |
| `--strip-labels` | Restore no backed-up labels, only the `restored/` label: the messages arrive archived |
| `--into FOLDER` | IMAP only: put everything restored in this one folder (created if missing), whatever its labels. Not with `--label-prefix` or `--strip-labels`; see [Into one folder](#into-one-folder) |

**Other:**

| Option | What it does |
| --- | --- |
| `--limit N` | Only the first N to restore, oldest first |
| `--yes` | Restore; without it, a dry run |
| `--config CONFIG` | Config folder |
| `--log LOG` | Restore log, appended to (default `<data root>/restore/restore-log.csv`) |

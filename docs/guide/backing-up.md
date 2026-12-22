---
description: "Run, check and keep a local backup of Gmail or IMAP mail: incremental backups, count and verify, and a second copy of the backup on another disk."
---

# Backing up, and keeping the backup safe

mailcellar's backup is a copy of your mailbox on your disk. It is what
lets you take old mail out of the mailbox, so it matters more than any
other part of the setup. This page covers how to run it, how to check it,
and how to keep a second copy of it. Every option is in the reference
([Backups](../reference/backup.md)).

## What the backup does, and what it never does

- **It only adds.** `backup`, `count` and `meta` never delete anything from
  the backup. Mail you delete from the mailbox stays in the backup, and
  `backup` says how many such messages there are.
- **One command deletes, on purpose.** `forget` deletes mail from the
  backup once the mailbox has deleted it too: offloaded mail you shouldn't
  keep at all ([Offloading](offloading.md#deleting-offloaded-mail-for-good)),
  or, with `--deleted`, mail you deleted there yourself (below). It
  asks you to type the count, and holds the files: `--undo` can put them
  back until `--empty` deletes them, which it does only once they have
  been held 30 days.
- **It reads the mailbox, never changes it.** A backup needs read-only
  access, and over IMAP opens folders read-only.

Once you offload mail and the mailbox empties its Trash (Gmail does it
30 days later), the backup holds the only copy of it. Everything below is about not losing that.

## The routine

A backup you set up once and check now and then:

| When | Command | What it tells you |
| --- | --- | --- |
| Once | `mailcellar schedule install` | a weekly unattended backup |
| After the first backup | `mailcellar count` | the mailbox's message count against the backup's |
| Every month or so | `mailcellar report health` | the last run of each account, gaps, tokens that need signing in |
| Before and after an offload | `mailcellar verify --offloaded` | the copies with no other source are intact |

Through the Gmail API, `backup` catches up from Gmail's change history, which
Google keeps for at least a week, often longer. A longer gap still works but
may list the whole mailbox again, so schedule it: see [Scheduled backups](scheduling.md). Over
IMAP it starts from what the last backup saved of each folder, however long
ago, and where the server keeps count of changes it reads only what changed
([Back it up](imap.md#2-back-it-up)).

`count` compares what the mailbox has with what the backup has. Mail missing from
the backup makes it exit 1; run `backup` again and it fetches what failed.
Chats are skipped, so they never show as missing
([Troubleshooting](troubleshooting.md)).

`verify` checks the backup against itself: every message has its `.eml`
file, the file parses, and its content hash matches the one recorded in
`meta.sqlite`. It needs no mailbox access and changes nothing. It is what
catches a failing disk, a sync tool that rewrote files, or an accidental
delete. Each `backup` runs part of it, an eighth of the backup by
default, carrying on from where the last one stopped, and compares that
part with the hash chain below as well, so a weekly backup has checked
every file, byte for byte, after two months; a damaged or changed file
makes it exit 1 and shows as a failed `verify` run in `report health`. Run the full
`mailcellar verify` occasionally too: it parses every message, so on a
large backup it takes a while, and it also checks that the two databases
agree.

`verify --chain` checks the whole backup that way in one run, and also
catches a change made on purpose. Every `backup`,
`restore` and `forget` records what it added or removed,
with a hash of each file, in a chain whose latest link is also kept in
the config folder; the check fails on anything changed, missing or added
outside those commands, even if `meta.sqlite` was changed to agree. Note
the head hash `report health` shows somewhere else now and then: that is
what shows the chain itself wasn't rewritten. See the
[reference](../reference/backup.md#the-hash-chain).

## The second copy

The backup is on one disk. Keep a second copy of the **data root**, the
folder `mailcellar config` shows. It holds:

- one folder per account, with the `.eml` files and the two databases,
  `msg-db.sqlite` and `meta.sqlite`;
- `offload/` (rules, plans and the batch manifests), `restore/`,
  `_forgotten/` (mail `forget` holds for 30 days), and `logs/`.

`meta.sqlite` records which mail was offloaded, restored or forgotten, with
your [legal holds](legal-holds.md), and nothing rebuilds that from the `.eml` files. Copy the whole folder, not just
the mail.

Any of these works:

- **Time Machine** on a Mac, with the data root included. `offload apply
  --trash` checks that it has run since the last backup and tells you if it
  has not.
- **A copy to another disk** with a tool that preserves the folder as it is,
  such as `rsync -a`.
- **Snapshots with restic**, encrypted and with a history: see
  [below](#with-restic).
- **A sync or cloud-backup folder** you trust.

Things to watch:

- **Copy while nothing is running.** The databases are written during a
  `backup`, `offload apply` or `restore`. A file copied half-way through a
  write can be inconsistent. Run the copy after the scheduled backup has
  finished, not during it.
- **Do not point a two-way sync tool at the live data root.** A tool that
  rewrites files or resolves conflicts can damage the databases.
  One-directional copies are safe; so are snapshots.
- **Keep the copy somewhere a single failure cannot take with the original**:
  another disk at least, another place if you can.
- **Do not copy the config folder to a shared place.** It holds OAuth
  tokens, IMAP passwords and any service-account key, each of which opens
  a mailbox. The data root holds none of them.

### With restic

[restic](https://restic.net/) keeps encrypted, deduplicated snapshots of
a folder on another disk or in cloud storage, so the copy also has a
history: a file damaged last month can come back from a snapshot taken
before. Install it (`brew install restic` on a Mac, or your Linux
distribution's package), then:

```bash
export RESTIC_REPOSITORY=/Volumes/Spare/restic-mailcellar
export RESTIC_PASSWORD_FILE=~/.restic-mailcellar   # one line: the repository's password
restic init                          # once
restic backup ~/mailcellar           # the data root, after each backup
restic check --read-data-subset=10%  # now and then: read back a tenth of the snapshots
```

- **The password file** is the only way into the repository: keep it off
  the disk the repository is on, and a copy of the password somewhere
  safe, such as a password manager. Lost, the snapshots can't be read.
- **Snapshot the whole data root**, the folder `mailcellar config` shows,
  while no mailcellar command is running. mailcellar doesn't run restic:
  run it by hand after the scheduled backup, or from a cron or launchd
  entry of your own that runs later.
- **The config folder** holds OAuth tokens and IMAP passwords. Leave it
  out, or snapshot it into a repository of its own that is as private as
  the folder.
- **Snapshots keep what `forget` deletes.** Mail forgotten in the backup
  stays in every snapshot taken before; `restic forget --prune` with a
  retention policy (for example `--keep-weekly 8`) removes old snapshots.

To check a snapshot, restore it somewhere and verify it as below. restic
puts the files under the target at their full path:

```bash
restic restore latest --target /tmp/check
MAILCELLAR_DATA=/tmp/check$HOME/mailcellar mailcellar verify
```

`verify --chain` also checks the snapshot against the hash chain's anchor
in the config folder, so it passes only for a snapshot taken after the
last command that changed the backup; an older one reports that the
anchor doesn't match the chain. Delete `/tmp/check` afterwards: it is a
copy of your mail.

### Checking the copy

A copy you have never opened is a hope. To check one, point mailcellar at it
and verify:

```bash
MAILCELLAR_DATA=/Volumes/Spare/mailcellar mailcellar verify --offloaded
MAILCELLAR_DATA=/Volumes/Spare/mailcellar mailcellar verify --sample 500
```

`verify` reads the backup in that folder and changes nothing in it. Do this
once after setting the copy up, and now and then after.

### If you lose the data root

Restore the whole folder from the copy, then run `backup`: it catches up
with what the mailbox gained since. If a command changed the backup after
the copy was made, `backup` refuses it until you move the account's hash
chain anchor aside: the steps are in
[Recovering](recovery.md#a-damaged-or-lost-data-root). The copy doesn't
know of mail offloaded or legal holds placed after it was made, and that
page says what to do about them.

An `export` is a different kind of second copy: a standard mbox or zip
that any mail client can read, without mailcellar
([Exporting mail](exporting.md)). It is useful for what you have offloaded,
but it does not replace a copy of the data root, which can be restored.

## Encryption

mailcellar doesn't encrypt the backup, and won't: the `.eml` files and
databases stay plain so that gyb, a mail client or any other tool can read
them, and so `verify` can check them. If your mail needs protecting at
rest, and legal, medical or financial mail usually does, encrypt what it
is stored on:

- **The disk.** FileVault on a Mac, or full-disk encryption (LUKS) on
  Linux, covers the data root and the config folder with nothing to set
  up in mailcellar.
- **A volume of its own.** An encrypted disk image (Disk Utility on a Mac)
  or a LUKS container on Linux, with `data_dir` in `settings.toml` (or
  `MAILCELLAR_DATA`) pointing inside it. Mounted, it is an ordinary folder,
  so gyb reads it too. Mount it before any backup runs, the scheduled one
  included. While it isn't, `backup` refuses an account it has backed up
  before rather than starting afresh on the wrong disk.
- **The second copy.** [restic](https://restic.net/) (see
  [With restic](#with-restic)) and [borg](https://www.borgbackup.org/)
  take encrypted, deduplicated snapshots to another disk or to cloud
  storage; take them while no mailcellar command is running. For Time
  Machine, encrypt the backup disk.

Exports are copies outside all of this: see
[Exporting mail](exporting.md).

<a id="mail-deleted-from-gmail-prune"></a>
<a id="mail-deleted-from-gmail-forget-deleted"></a>
<a id="mail-deleted-from-gmail-forget---deleted"></a>

## Mail deleted from the mailbox: `forget --deleted`

Mail you delete in the mailbox and then empty from Trash is permanently gone
there but stays in the backup, so you can undo a mistake. `backup` counts
those messages. To take them out of the backup too:

```bash
mailcellar forget work --deleted         # dry run: how many, by year
mailcellar forget work --deleted --yes   # asks you to type the count
```

It lists the mailbox first (read-only), so only mail it no longer has counts,
and never mail you offloaded. It stops at 10% of the backup unless you add
`--force`, because a large number usually means something else is wrong:
the wrong account, or an old copy of the data root that does not know about
your offloads.

The mail is held in `<data root>/_forgotten/<email>/<run>/`.
`mailcellar forget work --undo RUN` puts a run back into the backup, and
`mailcellar forget --empty --yes` deletes runs held 30 days or more for
good; until you run that, `--undo` still works. See [Forgetting mail](../reference/forget.md#mail-deleted-in-the-mailbox).

Most people never need `--deleted`. Mail stays in the backup if you leave
it alone, at the cost of disk space.

## Adding an account, or moving the backup

- **Another account:** `mailcellar setup`, over IMAP
  ([Backing up an IMAP account](imap.md), Gmail included) or through the
  Gmail API ([Setting up Google Cloud](google-cloud.md)), then
  `mailcellar backup ACCOUNT`. The first backup downloads everything;
  if it stops, run it again and it carries on.
- **Another disk:** quit anything running, copy the data root, set `data_dir`
  in `settings.toml` to the new place, run `mailcellar config` to check that
  each account's state looks right, then `mailcellar verify --sample 500`.
  Then take the steps for moving existing backups in
  [Configuration](../reference/configuration.md#moving-the-data-root). If backups are scheduled,
  run `schedule install` again, with the options you chose, before the next
  one is due. Until you do, the schedule keeps backing up to the old folder,
  and after such a run `backup` refuses the new one.
  Keep the old copy until `verify` passes.
- **From gyb:** see [Migrating from gyb](from-gyb.md).

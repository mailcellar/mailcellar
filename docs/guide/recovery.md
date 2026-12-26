---
description: "What to do, case by case, when a token expires, backups fall too far behind Gmail's history, an offload is interrupted, the data root is lost or a token leaks."
---

# Recovering when something goes wrong

What to do, case by case, when a run fails or something is lost. Each case
says what you see, what it means, and what to do. None of the first three
needs more than re-running a command; the fourth is about the data root
itself, and the fifth about a leaked credential.

The commands below are dry runs or only add to the backup unless they say
otherwise. A failed run leaves the backup as it was, apart from what it had
already saved.

## A token expired or was revoked

**What you see.** A command that talks to Gmail prints, then opens your
browser:

```
Stored readonly token for work@example.org was rejected (...); authorising again.
```

(`modify` in place of `readonly` for `dedup apply`, `offload apply` and
`restore --yes`.)

**What it means.** Google no longer accepts the saved token. Either you
revoked access, or the Google Cloud project's consent screen is in
*Testing* status, where Google expires tokens after 7 days. See
[Setting up Google Cloud](google-cloud.md#testing-or-in-production).
If it says `is damaged` in place of `was rejected`, the token file itself can't
be used; the remedy is the same.

**What to do.** Nothing is lost. Sign in as the account in the browser and
tick the Gmail permission; the command then carries on. A scheduled job
can't open a browser, so authorise ahead of time for one:

```bash
mailcellar auth ACCOUNT --scope readonly   # for backup, count, meta, dry runs
```

Apply and `restore --yes` sign in for modify access each time they run, so
they need a browser; with `keep_modify_token = true` in `settings.toml`,
`mailcellar auth ACCOUNT --scope modify` stores that access ahead of time
instead.

On a machine with no browser, such as a server, sign in on another one: set up
the same account there and run the `auth` command. Then copy
`token-readonly.json` over a private connection, such as `scp`, into the
account's config folder on the server (`mailcellar config` shows where the
config is). The file lets whoever holds it read the mailbox, so delete any copy
you don't need. For modify access, set `keep_modify_token = true` on both and
copy `token-modify.json`.

`auth` changes nothing in the mailbox and takes every account if none is
named. To avoid the error, renew a token that is getting old before it runs
out: add `--renew`, which asks for consent again and starts Google's 7 days afresh.
mailcellar warns when a token is 5 days past consent, and `mailcellar config`
and `report health` show how old each one is. If it ends with `Google did not grant gmail.…`, the Gmail
permission box was not ticked, or the sign-in was cancelled; run it again and
tick the box. To stop the weekly
sign-in, publish the app (*In production*) as the Google Cloud guide
describes.

## A long gap since the last backup

**What you see.**

```
Gmail no longer has history back to the last run; listing every message instead.
```

**What it means.** Google keeps Gmail's change history for at least a week,
often longer. A backup normally reads only the changes since the last run.
After a longer gap that history may be gone, and then the run lists every
message in the account instead. It is slower, mostly the listing, but it is safe: it downloads
only the messages the backup does not already hold, and it deletes nothing.
The same listing happens on the first run in a folder and with `--full`.

**What to do.** Let it finish. If it stops partway, run it again; it
carries on, since messages already saved are skipped. The history position
is stored only after a run with no failed downloads, so a failed run is
repeated in full next time, not skipped. A scheduled backup at least weekly
makes this unlikely: `mailcellar schedule install` sets one up (see
[Scheduled backups](scheduling.md)).

## An interrupted offload, restore or forget

An interruption (a crash, a lost connection, closing the terminal) loses
nothing. Offload and restore record each message as they go, so the same
command carries on; forget is put right by its next run.

**`offload apply --trash`.** Run it again, with the same options. Messages
the interrupted run had already trashed but not recorded are found (they are
in Trash, still carry the label, and are not yet recorded) and recorded
after the same backup checks, and the rest of the plan carries on. It says
`Recorded N messages an earlier run trashed without recording`. A dry run
(`offload apply`) reports them without recording. The labelling stage,
`--label`, can simply be repeated.

**`restore --yes`.** Run it again. Each message is recorded in the backup's
`meta.sqlite` as it succeeds, and the next run leaves alone what is already
back, looking each message up in the mailbox again; one restored but deleted
since goes back again. Gmail matches an upload to the
message that already holds its Message-ID, so a retried upload returns the
same message, not a second copy. The one exception is a message with no
Message-ID header; the dry run flags those, because a crash during their
upload can leave a duplicate. Mail restored but not yet indexed when the run
died is picked up by the next `backup`, which downloads it.

**`backup`.** Run it again; see the previous case.

**`forget --yes`.** A run stopped part-way forgets nothing: the backup's
index changes only at the end. But the run has already recorded its
messages as removed in the hash chain, and moved some files into a folder
under `<data root>/_forgotten/` with no manifest, so `verify` reports those
files missing and `verify --chain` fails. The next `forget` run with
`--yes` (or `--undo`) puts them back first, in the chain and in the backup;
a dry run says what it found. To forget them after all, run the same
command again.

To check afterwards, use `mailcellar count ACCOUNT` and, for an offload,
the batch's manifest in `<data root>/offload/batches/`.

## A damaged or lost data root

The data root holds the backups (`<email>/msg-db.sqlite`, `meta.sqlite` and
the `.eml` files), mailcellar's plans and logs, and the dedup index. What
you can rebuild depends on what is left.

**You have a copy of the data root** (a second disk, Time Machine,
whatever you set up). Restore the whole folder from it, as it was, to where
`mailcellar config` says the data root is; do not mix files from the copy
with files from the damaged folder. Then:

```bash
mailcellar config               # the folder is found; each account's state looks right
mailcellar verify --chain       # an older copy: "anchor doesn't match the chain"
mailcellar backup               # catches up with what the mailbox gained since the copy
mailcellar meta                 # fills meta.sqlite for anything it lacks
mailcellar dedup index          # rebuilds the dedup index
mailcellar count                # compare the mailbox with the backup
```

A copy older than the last command that changed a backup has a hash chain
that stops before the link its anchor in the config folder names, and
`backup` refuses that backup, since it can't tell the copy from a chain
someone rewrote. When `verify --chain` reports only that, move each such
account's anchor (`<config>/anchors/<email>.json`) aside, keeping it, and
the next link `backup` records anchors the copy's chain.

`backup` after an older copy reads what changed from where the copy
stopped, or lists everything if the server no longer has that (Gmail's
history through the API, say); either way it catches up. `dedup.sqlite` is only an index, so `dedup index`
rebuilds it from the backups.

One thing an older copy cannot know: mail you offloaded **after** the copy
was made. Those messages are in the backup (they were downloaded earlier)
but not recorded as offloaded, so once the mailbox has emptied its Trash,
`forget --deleted` would offer to take them out of the backup as if you had
deleted them. Do not confirm that. Read what
`backup` and `count` say, and compare against the batch manifests if you
kept them, before using `--deleted`. A legal hold placed after the copy is
missing too: place it again with `mailcellar hold add`.

**Only some files are damaged.** `mailcellar verify` lists them: files that
are missing, do not parse or no longer match their recorded content hash,
and offloaded mail missing from the index (`--offloaded` checks just that
mail, which has no other source). It changes nothing.

- A missing `.eml` file: `backup` downloads it again while the message is
  in the mailbox.
- A damaged `.eml` file: `backup` counts a message as present if its file
  exists, so it doesn't replace a damaged one. Move the file out of the
  data root, keeping it, then run `backup`, which downloads the message
  again while it is in the mailbox. If it isn't, as with offloaded mail,
  put the file back from a copy of the data root.
- A damaged or deleted `meta.sqlite`: restore the file from a copy if you
  have one. Without a copy, move a damaged file aside, and `mailcellar meta`
  rebuilds the parsed fields from the `.eml` files. It cannot rebuild the
  records of what was offloaded, restored or forgotten (the batch manifests
  in `offload/batches/` keep a
  readable copy of the offloads, but nothing reads them back in), or your
  legal holds. Place each hold again with `mailcellar hold add` before you
  offload, remove duplicates or forget anything: until then nothing is held.
  And don't confirm `forget --deleted`, which would offer to take offloaded
  mail out of the backup.
  These steps cover IMAP accounts too: `backup` and `restore` work out from
  the backed-up messages whose message IDs the backup holds. If they still
  refuse an account other than Gmail, saying its backup holds Gmail's message
  IDs, its server probably reports sizes that aren't its messages' exact
  ones, and only a copy of `meta.sqlite` puts that right. Without one, no
  mail is lost, and `mailcellar export` can still copy it out.
- A damaged `msg-db.sqlite`, the gyb index, is the hardest case. Restore it
  from a copy together with its `.eml` files.
- Mail that `forget` took out is held in `<data root>/_forgotten/` until
  `forget --empty` deletes it, at least 30 days later;
  `mailcellar forget ACCOUNT --undo RUN` puts a run back into the backup.
  A Google Takeout export, or another gyb folder, can be restored with
  `--from-mbox` or `--from-folder` (see
  [Restoring mail](../reference/restore.md)).
- Plans and logs are only working files. Make a new plan with `dedup plan`
  or `offload plan`.

**What is lost without a copy.** Mail that is still in the mailbox is not lost: a
new `backup` downloads it again, once you move the account's hash chain
anchor (`<config>/anchors/<email>.json`) aside, since `backup` won't start
afresh where it has backed up before. Mail that was **offloaded** exists only in
the backup once the mailbox has emptied its Trash (Gmail does 30 days after
the offload, an IMAP server when it or a mail client chooses). If
the backup is lost and there was no other copy, that mail is gone. Before
then, open the mailbox's Trash and move the messages back by hand. This is
the reason `offload apply --trash` reminds you to keep a second copy of the
data root, and why you should.

`mailcellar export` is one way to keep such a copy: it writes a selection
(for example `--offloaded`) as an mbox file or a zip of `.eml` files, without
touching the backup. It is a copy of your mail, so store it as carefully as
the data root. See [Exporting mail](exporting.md).

## A leaked token or `client_secrets.json`

Revoke access, delete the token files and, if the client's secrets leaked
too, delete the OAuth client and make a new one. The steps are in
[SECURITY.md](https://github.com/mailcellar/mailcellar/blob/main/SECURITY.md#if-a-credential-may-have-leaked), together with
how to report a vulnerability. Nothing in the backup needs changing.

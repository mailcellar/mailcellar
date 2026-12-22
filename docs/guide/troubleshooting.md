---
description: "Fixing common problems with mailcellar: slow runs, mail missing from the backup, chats, storage still full after offloading, and weekly sign-ins."
---

# Troubleshooting

Short answers for when a run is slow, `count` reports mail missing, storage
stays full or sign-ins keep coming back. For something that has gone wrong
and needs steps to put right (a lost data root, an interrupted run, a
leaked token), see [Recovering when something goes wrong](recovery.md).
Questions about mailcellar itself, such as how it compares with other
tools, are in the [FAQ](faq.md).

## A run is slow or seems stuck

Gmail limits how fast one user can make requests, and mailcellar slows
down when Gmail says so: it shrinks its batches and retries after a wait
that doubles from one second up to about a minute. A large mailbox, a first
backup, `offload apply` and `restore` all meet this.

To see what it is doing, add `-v` to the command:

```bash
mailcellar backup work -v
```

`-v` shows every retry and wait. Waits of 10 seconds or more are shown
without it, as an INFO line naming the account and the reason, so a run
held up by Gmail's quota says so. Progress lines go to stderr; `-q` turns
them off and leaves only warnings and errors.

If the retries are exhausted, the run reports the messages it could not
handle and exits with status 1; running it again carries on. Nothing is
lost, and the next run does not repeat what is already done. For work that
takes more than a few minutes (trashing is about 2,000 messages a minute,
uploading at most four messages a second through the Gmail API), run it in the background.

Over IMAP, Gmail says nothing when an account goes past its daily limit
(about 2,500 MB downloaded): it answers every command slowly, for up to
a day. A first backup of a large mailbox meets it; see
[Gmail's daily limits](imap.md#gmails-daily-limits).

## `count` reports mail missing from the backup

```bash
mailcellar count work
```

The line `Missing from backup` is mail the mailbox has that the backup lacks. Most
often it is mail that arrived since the last backup. Run `backup`, then
`count` again: the number should be zero. It also appears after a failed
or interrupted backup, for the same reason.

`count` prints the other lines only when they are not zero:

| Line | Meaning |
| --- | --- |
| `Chats (never backed up)` | Gmail chats, which are skipped on purpose (below). |
| `Only in backup (not in mailbox)` | The backup holds mail the mailbox does not list: deleted for good, or in Trash or Spam (Junk). Offloaded mail is counted apart. |
| `  of which permanently deleted` | Gone from the mailbox altogether. Only `forget --deleted` takes these out of the backup. |
| `  of which restored, then deleted` | Offloaded mail you restored, which has gone from the mailbox again. `restore ACCOUNT --all` puts it back. |
| `Offloaded (kept in backup)` | Mail you offloaded on purpose. |
| `  of which still in Gmail (Trash)` | Offloaded mail the mailbox's Trash still holds (`on the server` over IMAP). |
| `Restored to Gmail` | Mail `restore` put back (`Restored to the server` over IMAP). |
| `Forgotten (deleted from the backup)` | Mail `forget` took out of the backup. |
| `Indexed but .eml missing` | The backup's index lists a message whose file is gone. The next `backup` downloads it again if the mailbox still has it. |

## Chats are never backed up

Neither mailcellar nor gyb, whose format it keeps, stores Hangouts chats
(the `CHAT` and `CHATS` labels). `count` lists them on their own line so
they do not look like missing mail.

## Storage is still full after offloading

Gmail shares its storage with Google Drive and Google Photos: the free
15 GB, or a Google One plan, covers all three. If most of it is Drive or
Photos, offloading mail frees only Gmail's part. Google's
[storage page](https://one.google.com/storage) shows how it is split.

Offloaded mail also counts until it leaves Gmail's Trash, which Gmail
empties 30 days after the move, and Spam counts too.
`mailcellar report storage work` shows how much each batch has freed so
far and how much is still in Trash ([Offloading, step 8](offloading.md#8-check)).

## Signing in again every week

The Google Cloud project's consent screen is in *Testing* status, where
Google expires tokens after 7 days. Either accept the weekly sign-in (and
renew ahead of it with `mailcellar auth ACCOUNT --scope readonly --renew`), or
publish the app. See
[Setting up Google Cloud](google-cloud.md#testing-or-in-production).
The error you see in the meantime, and how to sign in ahead of time, is in
[the recovery guide](recovery.md#a-token-expired-or-was-revoked).

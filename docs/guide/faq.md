---
description: "Questions about mailcellar: why not Google Takeout, how it compares with other tools, whether anything is ever deleted, and the Mac app of the same name."
---

# FAQ

Questions about what mailcellar is and isn't. For a problem with a run, see
[Troubleshooting](troubleshooting.md).

## Why not Google Takeout?

Takeout is a full export each time, so every backup would copy the
whole mailbox again, and it keeps the labels only in a header inside
each message. mailcellar reads Gmail through the Gmail API or over IMAP
instead; which to choose, and how to move between them, is in
[Gmail over IMAP, or through the API](imap.md#gmail-over-imap-or-through-the-api).
A Takeout file can still be loaded into an account with `restore`
([Restoring mail](restore.md)).

## How does it compare with other tools?

Other tools back up, sync or archive mail. mailcellar backs up, frees
space by rules you review, and keeps the way back; each tool below covers
part of that or a different job, and several run alongside it. As each
describes itself, in its README or on its site, in October 2026, and the MCP
servers in December 2026:

- **[Got Your Back](https://github.com/GAM-team/got-your-back) (gyb)**
  backs up Gmail over the Gmail API and restores it, also into a Google
  Group, and works with Workspace service accounts. mailcellar reads and
  writes gyb's format byte for byte, so it continues a gyb backup, and gyb
  can still read it: see [Migrating from gyb](from-gyb.md).
- **[Gmvault](https://github.com/gaubert/gmvault)** backs up a Gmail
  account, in full or incrementally, and restores it to Gmail. Its
  repository was last changed in May 2022. Its backup is a folder of its
  own (`gmvault-db`), which mailcellar doesn't read.
- **[mbsync](https://isync.sourceforge.io/) (isync) and
  [OfflineIMAP](https://github.com/OfflineIMAP/offlineimap3)** keep an IMAP
  mailbox and a local Maildir in step, so a Maildir mail client can read
  the mail offline. Changes go both ways, deletions included (as mbsync's
  page puts it), which suits reading mail; mailcellar keeps what the
  mailbox deletes until you forget it. Over IMAP, Gmail's labels are
  folders, so a message with three labels is downloaded three times,
  with no single record of its labels; mailcellar keeps it once, with
  all three. Either can run alongside mailcellar.
- **[Thunderbird](https://www.thunderbird.net/)** is a desktop mail
  client for Windows, macOS and Linux. It keeps an offline copy of an IMAP
  account, Gmail included, for reading, which mailcellar leaves to mail
  clients by design. The copy follows the server, so mail deleted in
  Gmail goes from it too. Mozilla's Gmail article says each label is a
  folder with its own copy, and that only moving a message to Trash
  removes all its labels: dragging mail into Local Folders takes away a
  label, not the message, so it frees no space in Gmail by itself. Its
  ImportExportTools NG add-on imports mbox, which `mailcellar export`
  writes.
- **[imapsync](https://github.com/imapsync/imapsync)** copies one IMAP
  account to another, one way and without duplicates, with an option for
  Gmail, for moving to a new provider. It works server to server, with
  no copy of its own; mailcellar's `restore --to` copies between accounts
  from the backup, so the copy stays.
- **[MailStore Home](https://www.mailstore.com/en/products/mailstore-home/)**
  is a Windows program, free for private use, that archives mail from
  Gmail, other IMAP or POP3 accounts, Outlook, Exchange and Thunderbird
  into one searchable archive; MailStore Server is its edition for
  businesses.
- **[Google's Gmail MCP
  server](https://developers.google.com/workspace/gmail/api/guides/configure-mcp-server)**
  lets an AI client such as Claude search and read Gmail, and send, label
  and trash mail, through Google's servers; it needs a Google Cloud
  project. It reaches only what Gmail still holds.
  [`mailcellar mcp`](../reference/mcp.md) serves the backup instead,
  offloaded mail included, from your computer, and can't change anything;
  what the client reads still goes to the model it uses.
- **A Gmail MCP server you run yourself** also lets an AI client read
  live Gmail, with tokens you hold. [From
  2027-02-01](https://developers.google.com/workspace/guides/quota-usage-tiers),
  Google's [terms for AI tools](https://workspace.google.com/terms/ai-tools)
  appear to rule out one that calls the Gmail API directly: AI agents
  must use Google's own MCP servers or command-line tool, unless a
  Workspace administrator certifies the server as internal.
  [gmail-mcp](https://github.com/tcrossland/gmail-mcp) has stopped
  development for that reason. Like Google's server, one you run reaches
  only what Gmail still holds.
- **Google Takeout:** see [Why not Google
  Takeout?](#why-not-google-takeout) above.

## Is anything ever deleted?

- **From the mailbox:** never permanently. The commands that change it
  (`dedup apply`, `offload apply`, `restore --yes`) are dry runs unless you
  add a flag, and the strongest thing any of them does is move mail to
  Trash, which Gmail empties after 30 days (an IMAP server when it or a
  mail client chooses). Nothing is expunged. `restore` only adds.
- **From the backup:** nothing, unless you ask. `forget` deletes mail that
  the mailbox no longer has, offloaded mail or (`--deleted`) mail you
  deleted there, after you type the count. It holds it, and `--undo` can put it
  back until `--empty`, which waits 30 days, deletes it for good;
  `--deleted` refuses to take more than a tenth of the backup unless
  forced.
  Offloaded mail is never taken as deleted.

Because of that, once mail has been offloaded and the mailbox has emptied
its Trash, the backup holds the only copy. Keep a second copy of the data
root.

## Is this the Mac app called Mailcellar?

No. A paid macOS app is sold under the name "Mailcellar" on newmac.app.
It isn't made by this project and has no connection to it.

As its own site described it on 29 October 2026, that app isn't signed
with an Apple Developer ID or notarized by Apple. Its install guide asks
you to override macOS's warning, or to run a script that removes the
quarantine flag so the warning never appears. Its terms and privacy
policy name no company or address. And it asks for an app password to
your email account. Whatever app you use, don't give a password for your
email to software you can't verify, and don't bypass macOS's warnings to
open it.

mailcellar is free and open source (Apache-2.0), and it comes only from
these places:

- the source at [github.com/mailcellar/mailcellar](https://github.com/mailcellar/mailcellar);
- the package `mailcellar` on [PyPI](https://pypi.org/project/mailcellar/),
  installed with `uv tool install mailcellar` or `pipx install mailcellar`;
- these docs, at [mailcellar.github.io/mailcellar](https://mailcellar.github.io/mailcellar/).

It has no paid edition, no license key, no `.dmg` or app to download, and
no install script to pipe into a shell. Nothing in these docs asks you to
open an app macOS warns about, or to remove macOS's quarantine flag. An
IMAP account's password is kept in your own config folder, readable only
by you, and sent only to that account's mail server.

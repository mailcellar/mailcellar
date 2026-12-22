---
description: "The few mailcellar commands that change a Gmail or IMAP mailbox, what each one changes, and the access it needs. Everything else is read-only."
---

# What changes your mailbox

Everything is read-only except these, and each one but `forget --undo` asks
for confirmation or stages its changes:

| Command | What it changes | Access |
|---|---|---|
| `dedup apply --label` / `offload apply --label` | adds a review label to the planned messages | modify |
| `dedup apply --trash` / `offload apply --trash` | moves labelled messages to the mailbox's Trash | modify |
| `auth ACCOUNT --scope modify` | with `keep_modify_token = true`, grants and stores modify access (changes nothing in the mailbox); otherwise only says that the commands above sign in when they run | modify |
| `restore ACCOUNT … --yes` | moves offloaded mail out of Trash, or uploads backed-up mail the mailbox no longer has (into this account or, with `--to`, another), or mail from an mbox file or another gyb folder; adds a `restored/<date>` label (over IMAP a keyword, only where the server keeps keywords) | modify |
| `forget … --yes` | the *backup*: takes mail the mailbox no longer has out of it, held 30 days in `<data root>/_forgotten/`; with `--empty`, deletes runs held that long for good | read-only |
| `forget --undo RUN` | the *backup*: puts a held run back, at once, without `--yes` | none |

- **Nothing is ever permanently deleted from the mailbox.** Removals go to
  Trash, after a review label. Removing the label from a message vetoes it.
  Gmail empties its Trash after 30 days (an IMAP server when it or a mail
  client chooses); until then, a message can be moved back from Trash.
- **Backups only add.** `backup`, `count` and `meta` never delete anything.
  One command takes mail out of the backup, and only when you ask:
  `forget` deletes mail the mailbox has deleted too, offloaded mail or
  (`--deleted`) mail you deleted there yourself, after you type the count,
  holding it 30 days in `_forgotten/` before `--empty` deletes it for good.
  `--deleted` also stops if more than 10% of the backup would go.
- **Offloaded mail stays in the backup**, unless you forget it. Once the
  mailbox empties its Trash, the backup is the only copy, and `restore` uploads it
  from there.
  `offload apply --trash` reports first whether Time Machine covers the
  data root. Keep a second copy of the data root.
- **Restore only adds.** It deletes nothing, in the mailbox or in the
  backup, and skips what the mailbox already has.

On Gmail, backups need only read access; `dedup apply`, `offload apply`
and `restore --yes` ask for modify access to the account they change (the
Access column).

## On an IMAP account

The same commands, and only they, change an IMAP account's server.
Offload and dedup change only one that has MOVE and a special-use Trash;
any other is refused, saying what's missing. Restore uploads to any
server, and moves mail out of Trash only where it has MOVE. Backing up opens folders read-only (`EXAMINE`) and
leaves even the read state alone.

- **`--label`** adds a `$mailcellar-` keyword, or, with review by folder,
  moves the message into a `mailcellar/review/` folder.
- **`--trash`** moves it to the folder the server marks `\Trash`.
- **`restore --yes`** moves it back out of Trash, or appends it where the
  server no longer has it, with its flags and date.
- **Nothing is expunged**, ever: when Trash is emptied is up to the server
  or a mail client, so the backup check before each move is what keeps
  offloading safe.

There are no scopes: the password allows reading and writing, so the
server's abilities are the check. Details:
[Backing up an IMAP account](../guide/imap.md).

---
description: "Search every email backup, including mail no longer in the mailbox, and see where the storage goes and what to offload first. Read-only, with no access to the mailbox needed."
---

# Finding mail, and deciding what to offload

Two read-only commands help you work with what is in the backups. `search`
finds a message, including mail you have offloaded, which the mailbox's own
search no longer sees. `report` shows where the space goes and what to
offload first. Neither needs access to the mailboxes or changes anything.
Every option is in the reference: [search](../reference/search.md) and
[report](../reference/report.md).

## Finding a message

```bash
mailcellar search "invoice 2024"                     # every backup
mailcellar search "from:alex subject:contract" work  # one account
mailcellar search '"quarterly figures"' --offloaded --after 2020-01-01
```

Every word has to be found, whole, ignoring case and accents. It looks in the
sender, recipients, subject and body, but not in attachments. The query
language is small:

| Write | To find |
| --- | --- |
| `invoice 2024` | mail containing both words |
| `"quarterly figures"` | the phrase, as written |
| `from:example.org` | the word in the sender only (a domain works); `to:` and `subject:` likewise |
| `refund OR credit` | either word |
| `-newsletter` | leave out mail containing it (put `--` before a query that starts with one) |
| `invo*` | words starting with `invo` |
| `label:receipts has:attachment` | mail with that label and an attachment: [operators](../reference/search.md#operators) need no words |

Narrow with `--offloaded` (only mail taken out of its mailbox), `--rule`, `--batch`,
`--after` and `--before`. A date is `YYYY-MM-DD` or a time ago (`90d`, `3w`, `6m`, `2y`).
Results are newest first, at most 50 (`--limit`), each with its date,
sender, subject and `.eml` file; `--sort relevance` puts the best matches
first, and `--snippets` adds a line of the body around the words found.
The exit status is 1 when nothing matches.

### From a result to the message

- **Read it.** The result prints the `mailcellar show ACCOUNT ID` command
  that prints the message; add `--thread` for the whole conversation. The
  `.eml` file opens in any mail client.
- **Put it back in the mailbox.** For offloaded mail the result prints the
  `mailcellar restore ACCOUNT --id …` command that does it. See
  [Restoring mail](restore.md).
- **Send it on.** [Exporting mail](exporting.md) copies a selection out as an
  mbox or a zip.

### Picking results with fzf

`--format tsv` prints each result as one tab-separated line: date, sender,
subject, then account, ID, `.eml` path, offload rule and batch, and a
snippet of the body (the columns are in the [reference](../reference/search.md#output-for-scripts-and-pickers)).
Any picker that reads lines can choose from it; with
[fzf](https://github.com/junegunn/fzf):

```bash
mailcellar search "invoice 2024" --format tsv \
  | fzf -m --delimiter '\t' --with-nth 1,2,3 --preview 'cat {6}' \
  | cut -f4,5 \
  | while IFS=$'\t' read -r account id; do
      mailcellar restore "$account" --id "$id"      # a dry run: add --yes to restore
    done
```

`--with-nth 1,2,3` shows the date, sender and subject, `--preview` shows the
message, and `-m` lets you choose several with Tab. `cut -f4,5` keeps the
account and ID of each line chosen. Mail the mailbox still
has is left alone, so the dry run says what is missing from it. `export
"$account" --id "$id" --to …` in the loop copies them out instead. skim,
gum, peco and fzy read the same lines. `--format json` prints one JSON object per line, for
`jq` and scripts.

### The first search is slow

`search` keeps an index in `<data root>/search/search.sqlite`. Each search
first adds new and changed mail to it, so the first one reads every message
once and takes a while. Later ones read only what changed, and each
backup adds its new mail too. `--no-update` searches the index as it is,
which is quicker if you know nothing is new.
The index holds what is needed to find a message, not the text, and
deleting it is safe: the next search builds it again.

## Deciding what to offload

Before you write an [offload rule](offloading.md), look at what the backup
holds.

```bash
mailcellar report storage
```

`storage` shows what takes up space, by year, label (a folder over IMAP),
sender, domain and attachment type, and lists **removal candidates**: large
old mail that nothing protects. By default that means at least 5 MB,
received over 5 years ago, and not sent, starred (flagged, over IMAP) or
labelled; `--min-size`, `--before` and `--include-labelled` change it. It also shows, for each offload batch, how
much space its mailbox freed once its Trash was emptied. The sizes are per
message: Gmail's estimates for an account backed up through the Gmail API,
and each message's own size over IMAP. Neither is the storage figure the
provider shows.

Which report answers which question:

| Question | Report |
| --- | --- |
| What is taking the space? What could go? | `storage` |
| Which mailing lists and bulk senders fill my mailbox? | `bulk` |
| How much mail do I get and send, by year and month? | `volume` |
| Which threads are huge, or are in both accounts? | `threads` |
| Which labels do I use, and what is unlabelled? | `labels` |
| Who do I write to, and who writes to me? | `correspondents` |
| Who sends the most to one account, by sender and domain? | `senders` |
| Which messages would an offload rule's `keep` protect, and why? | `protections` |
| Is the backup complete and recent? | `health` |

A few uses:

- **Writing a rule.** `storage` for the years and senders that dominate, then
  `bulk` for the mailing lists you no longer read. Between them you have the
  senders and the cut-off year for a rule.
- **Before you offload.** `labels` shows mail that is unlabelled, which a
  rule using `label` would never select, and `correspondents` shows the
  people the `correspondents` protection would keep mail from.
- **Checking in.** `health` after a schedule has been running for a while:
  the last run of each account, gaps longer than Gmail's history window
  (for an account backed up through the Gmail API),
  tokens that need signing in, and forget runs due to be emptied.

Reports read only the local backups. Add `--csv DIR` to write every section,
all rows, as CSV files, and `--output FILE` to save the text. Each report
ends with notes on what its columns mean, and `--top N` sets how many rows
each section shows. After writing a rule, `offload plan` shows what it would
select ([Offloading old mail safely](offloading.md)).

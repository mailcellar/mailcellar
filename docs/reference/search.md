---
description: "Reference for mailcellar search: full-text search of email backups, offloaded mail included, by sender, recipients, subject and body."
---

# Searching mail: search

A mailbox's own search no longer finds mail once it has been offloaded.
`search` finds mail in the backups, offloaded or not, by words in the
sender, recipients, subject and body (not attachments). It is read-only
towards the mailboxes and the backups, and needs no access to the
mailboxes.

```bash
mailcellar search "invoice 2024"                     # every backup
mailcellar search "from:alex subject:contract" work  # one backup
mailcellar search '"quarterly figures"' --offloaded --after 2020-01-01
```

Every word must be found, whole and ignoring case and accents. A
`"phrase"` must be found as written; `from:`, `to:` and `subject:` look only
in that field (`from:example.org` finds a domain); `OR` between two words
takes either; `-word` leaves out mail with that word (after `--` if the query
starts with one); and `word*` matches words starting with it. Narrow with
`--offloaded`, `--rule`, `--batch`, `--after` and `--before`, or with the
operators below.

## Operators

Operators narrow by what the backup records about each message in
`meta.sqlite`, rather than by its words:

| Operator | Finds mail |
| --- | --- |
| `label:NAME` | with a label whose name contains NAME, ignoring case. Over IMAP, a folder, `starred` (flagged) or `unread`; the inbox, and the folders the server marks as sent, drafts, junk or trash (or names so), go by `inbox`, `sent`, `draft`, `spam` and `trash` |
| `has:attachment` | with an attachment (not an image shown in the body) |
| `filename:TEXT` | with an attachment whose filename contains TEXT, such as `filename:pdf` |
| `cc:TEXT` | with TEXT in a Cc address or name |
| `list:TEXT` | from a mailing list whose List-Id contains TEXT |
| `is:bulk` | with the bulk signals [`report bulk`](report.md#report-bulk) counts: a List-Id or List-Unsubscribe header, a `Precedence` of bulk, list or junk, or Gmail's Promotions, Updates or Forums category |

Put `-` before an operator to leave its mail out (`-is:bulk`), and quote a
value with spaces (`label:"old receipts"`). A value already matches
what contains it, so it takes no `*`. A query can be operators alone:
`mailcellar search "has:attachment filename:pdf" --after 2023-01-01` lists
every message with a PDF since 2023. Without words, `--sort relevance`
has nothing to rank by, so results come newest first. `OR` works between
words only.

`to:` looks in every recipient, Cc included, as it is indexed; `cc:` looks
only in Cc. Mail that `meta.sqlite` hasn't recorded yet can't match an
operator, even one left out with `-`. A search with operators says how many
such messages it found, and `mailcellar meta` records them.

Results are newest first, at most 50 (`--limit`): the date, sender, subject
and `.eml` file, the `mailcellar show` command that prints the message, and
for offloaded mail the `mailcellar restore … --id` command that puts it
back. The exit status is 1 when nothing matches.

`--sort relevance` puts the best matches first instead: a word found in the
subject or sender counts for more than one in the body, and mail that
matches equally well comes newest first. It helps most with a broad query,
whose best match may not be among the newest 50. `--sort date`, newest
first, is the default.

`--snippets` adds a line under each subject: about 160 characters of the
body around the words found, with "…" where text was cut. When the words
were found only in the sender, recipients or subject, it shows the body's
opening. Each snippet reads that result's `.eml` file, so a long `--limit`
takes longer. `--format tsv` and `json` always have it.

## Output for scripts and pickers

`--format tsv` prints one tab-separated line per result, and `--format json`
one JSON object per line (JSON Lines). Either way stdout holds only the
results; the match count, "No matches." and progress go to stderr. The
exit status, `--limit` and the filters are the same as for the default
`--format text`.

| Column | `tsv` | `json` key |
| --- | --- | --- |
| 1 | date, `YYYY-MM-DD` (UTC) | `date` |
| 2 | sender | `sender` |
| 3 | subject | `subject` |
| 4 | account | `account` |
| 5 | ID in the backup (Gmail's, or an IMAP account's) | `id` |
| 6 | path of the `.eml` file | `path` |
| 7 | offload rule, empty if not offloaded | `offloaded`: `null`, or `{"rule": …, "batch": …}` |
| 8 | offload batch, likewise | |
| 9 | snippet of the body, as `--snippets` shows it; empty if the file can't be read | `snippet` |
| | | `thread_id`: its thread, as [`show --thread`](#reading-a-thread) reads it; `null` if `meta.sqlite` records none |

In `tsv`, tabs and line breaks in the sender and subject become spaces; in
`json` they are kept, escaped. A snippet is on one line in both. The readable columns come first so a picker
can show the whole line, and `cut -f` takes what a script needs from the
end. The account and ID are what `restore ACCOUNT --id` and
`export ACCOUNT --id` take, offloaded or not. A recipe with fzf is in
[Finding mail](../guide/finding-and-sizing.md#picking-results-with-fzf).

The files mailcellar writes and reads back call the same ID `id`: the
offload and dedup plans and apply logs, the batch and forget manifests and
`dedup match --csv`. A dedup row's keeper is `keeper_id`. The restore log
calls it `source_id`, with the restored copy's ID in `new_id`. For an IMAP
account it is that account's ID, not Gmail's.

The index is `<data root>/search/search.sqlite`. Each search first adds new
and changed mail to it for the backups searched, so the first search reads
every message once and takes a while; later ones read only what changed
(`--no-update` skips that). Each [`backup`](backup.md) also adds its new
mail to an index that exists. It holds what is needed to find a message, not
the text itself, so the results show where to look and the `.eml` file
holds the message. Deleting the file is safe: the next search builds it
again.

## Reading one message: show

`show` prints one message from a backup, offloaded or not, given the
account and ID a search printed. Like `search`, it is read-only towards
the mailboxes and the backups.

```bash
mailcellar show alex@example.com 18c2f0a1b2c3d4e5            # to read
mailcellar show alex@example.com 18c2f0a1b2c3d4e5 --format json
mailcellar show alex@example.com 18c2f0a1b2c3d4e5 --part 0 --to ~/invoice.pdf
```

It prints the message's From, To, Cc, Date, Subject, Message-ID and
List-Id, decoded; the backup's date for it and its labels; for offloaded
mail its rule, batch and the `restore` command; any hold on it; then the
body, and the attachments listed with a number each. The body is the
message's plain text, or, when it has none (only HTML, or an empty plain
part beside it), the HTML as text with its paragraphs and lines. `search`
looks in the same text. Nothing remote is fetched: links stay text
and images aren't loaded.

`--max-chars N` cuts the body at N characters and says so; `0` shows it
all. Text isn't cut unless you ask; `--format json` is cut at 20,000
characters unless you pass `--max-chars`, so one long newsletter can't
fill a script's or an agent's input.

`--format json` prints one JSON object: `search --format json`'s
`account`, `id`, `date`, `path` and `offloaded`, then `hold` (the hold's
name or `null`), `labels`, `headers` (an object of the headers present),
`body`, `truncated`, and `attachments`, each with `index`, `filename`,
`type`, `size` in bytes and `inline`.

`--part N --to FILE` writes attachment N, decoded, to a new file only you
can read. It refuses a file that exists and a path inside the backup.

`show` exits with an error for an ID the backup has no file for, and says
why: the message was forgotten from the backup (and when), its file is
missing (run `mailcellar verify`), or the backup has no such ID.

## Reading a thread

`show ACCOUNT ID --thread` prints the conversation the message is in,
oldest first, each message as `show` prints it. The thread is the one
`meta.sqlite` records: Gmail's thread for a Gmail API account, and for an
IMAP account the one mailcellar works out from the References and
In-Reply-To headers, since IMAP gives none. A thread is one account's, so
a conversation backed up in two accounts is two threads. Run
[`meta`](backup.md) first if the message is new.

```bash
mailcellar show alex@example.com 18c2f0a1b2c3d4e5 --thread
mailcellar show alex@example.com 18c2f0a1b2c3d4e5 --thread --format json
```

With `--max-chars N`, or `--format json` and its default of 20,000, the
bodies share the N: each is cut to an even share, and a short body leaves
what it doesn't use to the long ones. No body is cut below 1,000
characters for the sake of the others; when the thread is too long for
that, `show` prints the message you asked for, the first and the newest
that fit, and lists the IDs it left out. Replies keep their quoted text.

A message whose file is missing from the backup is counted, with the
reason, but not shown (run [`verify`](backup.md#verify)); mail forgotten from the
backup has left `meta.sqlite` too, so it is no longer part of the thread.
A message `meta.sqlite` records
no thread for, because it was gone from its mailbox before `meta`
recorded one, or isn't in `meta.sqlite` yet, is shown on its own, saying
so.

`--thread --format json` prints one object: `account`, `thread_id`
(`null` for a message shown on its own), `messages` (how many the thread
has), `shown`, `thread` (the messages shown, oldest first, each as
`--format json` gives one), `left_out` (the IDs not shown, oldest first),
`missing` (each with `id` and `why`), and a `note` when any of those
applies. `--part` reads one message, so it doesn't go with `--thread`.

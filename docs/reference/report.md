---
description: "Reference for mailcellar report: storage, bulk senders, volume, threads, labels, correspondents, protections, health and senders, over the backups."
---

# Reports: report

```bash
mailcellar report storage                 # what takes up space; space freed per offload batch
mailcellar report storage personal --csv ~/reports/storage
mailcellar report bulk                    # mailing lists and bulk senders; unsubscribe candidates
mailcellar report volume                  # received, sent and forwarded mail over time
mailcellar report threads                 # thread sizes; threads in both accounts
mailcellar report labels                  # user labels per account; unlabelled mail
mailcellar report correspondents          # who you write to and hear from; reply rates
mailcellar report protections --csv out   # per message, what offload's keep protects
mailcellar report health                  # completeness, runs, gaps, forgotten mail, holds, chain heads
mailcellar report senders personal --top 30  # top senders and domains in one backup
```

Reports read only the local backups, never the mailboxes. Each takes `--help`,
and prints notes on what its columns mean. An AI client can ask for most of
them through the [MCP server](mcp.md)'s `report` tool.

## Options

Accounts are named by address, config name or a unique part of an address;
with none named, every backup in the data root.

### Every report

| Option | What it does |
| --- | --- |
| `--top N` | Rows per section in the text report (default 15) |
| `--output FILE` | Write the text report to this file |
| `--csv DIR` | Also write every section, all rows, as CSV files in DIR |

### `report storage`

| Option | What it does |
| --- | --- |
| `--min-size MB` | Removal candidates: at least this size (default 5) |
| `--before DATE` | Removal candidates: received before this date (`YYYY-MM-DD`) or this long ago (`6m`, `2y`; default 5 years) |
| `--include-labelled` | Removal candidates: include sent, starred and user-labelled mail |

### `report bulk`

| Option | What it does |
| --- | --- |
| `--min-messages N` | Candidates: sources with at least N messages (default 10) |
| `--active-days DAYS` | "Still sending": a message within this many days (default 90) |
| `--min-bulk-share PERCENT` | A source is bulk when at least this share of its messages has bulk signals (default 50) |
| `--unsubscribe` | Also list where to unsubscribe from each candidate, from its most recent message |

`--unsubscribe` adds a section, "Where to unsubscribe". For each candidate it
reads the most recent message's `.eml` and shows its List-Unsubscribe link
(`https:` only) and address (`mailto:`), whether it offers one-click
unsubscribe (RFC 8058: `List-Unsubscribe-Post` with an `https:` link, so
opening the link is all it takes), the message's date and whether the
source is still sending. The link's host is shown on its own, with a note
when its domain isn't the sender's. Mailing services are common, but the
link comes from the mail itself, so check it before opening it. Relayed
mail's header is your own list's, so for it the link is the first one in
the message body whose wording or URL says unsubscribe (opt out, darse de
baja, email preferences, ...), leaving out the relay's own links. That is
a guess, may be `http:`, and never offers one-click; its note says "from
the body". The `Link`
column is never cut, so it can be copied; with `--csv` it is in
`bulk-unsubscribe.csv`. mailcellar opens no link and sends no mail.

### `report protections`

For tools outside mailcellar: one row per message, saying which of
[`offload plan`'s `keep` names](offload.md) protect it. They are worked
out as `plan` does, across the accounts named (by default all), so your
addresses, the threads you wrote in, the messages you replied to and the
people you wrote to come from every account. Name one account and only
its mail counts. Use `--csv`: the text report shows only `--top` messages.

`protections-messages.csv` has these columns; no address, subject or
thread is written.

| Column | Value |
| --- | --- |
| `account` | the account's address |
| `id` | the backup's ID for the message, as in the plan CSV |
| `message_id_hash` | the first 16 hex digits of SHA-256 of the Message-ID without its angle brackets or whitespace, in lower case; empty when the message has none. Hash another copy of the mail the same way to join on it |
| `mine`, `starred`, `conversations`, `labelled`, `correspondents` | `1` when that protection applies, else `0`; `labelled` is any user label but mailcellar's own review labels, as no rule names one |
| `left_out` | why `plan` never selects it: `offloaded`, `trash` (Trash or Spam), `gone` (no longer in its mailbox) or `unindexed` (not in the backup's index), the first that applies; empty when none does |

One Message-ID can be on several rows, each with its own flags: the same
mail in two accounts, or a duplicate within one.

`protections-summary.csv` counts each column per account.

### `report health`

Also lists the [legal holds](hold.md) in force, with how many messages each
keeps and how many only the backup has, and warns when a backup under a
hold hasn't run for 7 days.

| Option | What it does |
| --- | --- |
| `--window-days DAYS` | Gmail's history retention, which Google gives as at least a week: longer gaps between backups may mean a full listing (default 7). The Runs section shows when one did (`expired`). Backups through the Gmail API only: over IMAP there is no window |

### `report senders ACCOUNT`

Takes one account, not several.

| Option | What it does |
| --- | --- |
| `--top N` | Senders and domains to show (default 25) |
| `--min-count N` | Minimum message count to include a sender or domain (default 1) |
| `--output FILE` | Write the text report to this file |
| `--csv FILE` | Also write every sender's figures to this file (one file, not a folder) |
| `--no-reply-to` | Add a section of senders with no Reply-To header |

`volume`, `threads`, `labels`, `correspondents` and `protections` take only the common options.

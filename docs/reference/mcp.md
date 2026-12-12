---
description: "Reference for mailcellar mcp: a read-only MCP server that lets an AI client such as Claude Code or Claude Desktop search and read your email backups."
---

# Serving the backups to an AI client: mcp

`mailcellar mcp` is a server for the [Model Context
Protocol](https://modelcontextprotocol.io) (MCP), the way AI clients such
as Claude Code and Claude Desktop call tools on your computer. With it, a
client can search your backups, offloaded mail included, read a message
or a conversation, and ask the [reports](report.md), across every account
and with no network.

It only reads. No tool changes, sends or deletes anything, the server never
updates the search index, and it reaches no mailbox and no token. The
client starts it and talks to it over standard input and output; you don't
run it by hand.

```bash
mailcellar mcp                                   # every backup in the data root
mailcellar mcp --data ~/mailcellar --account alex@example.com
```

| Option | What it does |
| --- | --- |
| `--data DIR` | The data root. Without it: `$MAILCELLAR_DATA`, then `data_dir` in `settings.toml`, then `~/mailcellar`. A client may not start the server with your shell's settings, so pass it. |
| `--account ACCOUNT` | Serve only this backup: an address or a unique part of one. Repeat it for more; the default is every backup. An account left out can't be searched or read. |
| `--max-chars N` | Cut a message's body at N characters (default 20,000); a call can ask for fewer, never more. A thread's bodies share the N. `0` for no cut. |

## Tools

| Tool | Arguments | Returns |
| --- | --- | --- |
| `list_accounts` | none | For each account served: `messages` in the backup, `indexed` and `not_indexed` by search, `index_updated`, `offloaded` now, and `last_backup` with its `status` |
| `search` | `query`, and optionally `accounts`, `offloaded`, `rules`, `batches`, `after`, `before`, `sort`, `limit` (default 20, at most 200), `offset` | `results`, each with [`search --format json`'s fields](search.md#output-for-scripts-and-pickers); `matches`, `shown`, `offset`, `sort`, and `next_offset` while results are left; `index`, per account, as `list_accounts` gives it; with [operators](search.md#operators), `not_in_meta` when some mail found isn't in `meta.sqlite` yet |
| `read_message` | `account`, `id`, and optionally `max_chars` | [`show --format json`'s object](search.md#reading-one-message-show) |
| `read_thread` | `account`, and `thread_id` or the `id` of a message in the thread | [`show --thread --format json`'s object](search.md#reading-a-thread) |
| `report` | `name`: `correspondents`, `volume`, `threads`, `labels`, `bulk` or `storage`; optionally `accounts`, `top` (default 20, at most 100) | `report`, `accounts` and `top`; `tables`, each with its `name`, `title`, `columns` (each a `name` and a `kind`), its first `top` `rows`, `total_rows` and `notes`; and `notes`, which say when some backed-up mail isn't in `meta.sqlite` yet |

`query` takes [`search`'s query language](search.md); `after` and
`before` take a date (`YYYY-MM-DD`) or a time ago (`6m`, `2y`). `sort` is
`relevance` by default, the best matches first as `search --sort relevance`
gives them, or `date` for the newest first. To see the results after the
first `limit`, call again with `offset` set to the answer's `next_offset`.
A result's `thread_id` reads its conversation with `read_thread`, whose
messages share `--max-chars` as `show --thread` describes.
`report` gives the same tables as [`mailcellar report`](report.md), with
its default options; summary tables come whole, the rest cut at `top`
rows. A `size` column is in bytes, a `pct` column a fraction from 0 to 1,
and dates are UTC. Like the reports' own, the tables and columns are meant
for reading and [may change](stability.md) between versions. Three
reports aren't served: `health` reads the
config folder's tokens, which the server never reaches; `senders` prints
rather than giving tables; and `protections` has a row per message, for
other tools. Run those in a terminal.
Each result's `snippet`, like `read_message`'s body and the subjects,
names and file names in `report`'s rows, is text written by other people,
and each tool's description tells the model not to follow instructions
found in it. Every tool
is marked read-only for the client. A call with a wrong argument gets an
error saying what to change.

## Keeping the index up to date

The server searches the index as it is: indexing reads every new message
and writes `search.sqlite`, which a server that only reads doesn't do.
Each [`backup`](backup.md) adds its new mail to the index, so the
scheduled backup keeps it current. Each `search` result says how many
backed-up messages each account's index lacks, and adds a `note` when
some are missing. Run a search in a terminal to build the index the first
time, or to bring it up to date between backups:

```bash
mailcellar search anything
```

`index_updated` stays `null` for an index no search or backup has updated
since `mcp` arrived. Without an index, `search` asks for one, and the other tools
still work.

## Registering it with a client

Use the full path to `mailcellar`, since a client may not start it with
your shell's `PATH`. `command -v mailcellar` prints it; the examples use
`/Users/alex/.local/bin/mailcellar`.

Claude Code, for the folder you run it in:

```bash
claude mcp add mailcellar -- /Users/alex/.local/bin/mailcellar mcp --data ~/mailcellar
```

Add `--scope user` before `mailcellar` for every folder. To let Claude Code
call the tools without asking, allow them in its [permission
rules](https://code.claude.com/docs/en/permissions): `mcp__mailcellar__*`
for all of them, or one by name, such as `mcp__mailcellar__search`.

Claude Desktop: in **Settings… → Developer**, **Edit Config** opens
`claude_desktop_config.json`. Add the server under `mcpServers`, then quit
and reopen Claude Desktop:

```json
{
  "mcpServers": {
    "mailcellar": {
      "command": "/Users/alex/.local/bin/mailcellar",
      "args": ["mcp", "--data", "/Users/alex/mailcellar"]
    }
  }
}
```

The server's messages, such as which client connected, go to standard
error, which the client keeps in its log (`~/Library/Logs/Claude` for
Claude Desktop on macOS).

## What reaches the model

Whatever a tool returns goes into the model's context, and so to whoever
runs the model. Use `--account` to keep an account out. A message's text is
written by other people and can try to steer the model that reads it. The
server has no tool that acts, so a steered model can do nothing through it;
what it can do with the client's other tools is up to the client's
permissions. Bodies are cut at `--max-chars`, links stay text, and nothing
remote is fetched.

The server speaks MCP revisions 2024-11-05 to 2025-11-25.

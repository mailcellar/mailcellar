---
description: "Ask an AI client such as Claude Code or Claude Desktop about your email backups, offloaded mail included: set up mailcellar's read-only MCP server, keep its index current, and know what reaches the model."
---

# Asking an AI client about your mail

`mailcellar mcp` lets an AI client search your backups, read a message or
a whole conversation, and see the reports, the way you would with
`search`, `show` and `report` in a terminal. It reaches mail the mailbox
no longer has, offloaded or deleted there, across every account, which a
client connected to the mailbox itself can't. It only reads: no tool can
change, send or delete anything, and the server reaches no mailbox and
no token. Every tool and option is in the reference,
[Serving the backups to an AI client](../reference/mcp.md).

## 1. Build the search index

The server searches the index that `mailcellar search` builds, and never
builds it itself. Run one search in a terminal first:

```bash
mailcellar search anything
```

After that, each `backup` adds its new mail to the index, so a
[scheduled backup](scheduling.md) keeps what the client sees current
([Keeping the index up to date](../reference/mcp.md#keeping-the-index-up-to-date)).

## 2. Register the server with your client

The client starts the server itself, so it needs the full path to
`mailcellar`, which `command -v mailcellar` prints. For Claude Code, in
the folder you run it in:

```bash
claude mcp add mailcellar -- /Users/alex/.local/bin/mailcellar mcp --data ~/mailcellar
```

Claude Desktop takes the same command in its configuration file; the
reference has the file and the other options
([Registering it with a client](../reference/mcp.md#registering-it-with-a-client)).
`--account` serves only the accounts you name, which keeps the rest out
of the model's reach.

## 3. Ask

Ask in your own words; the client chooses the tools. Some questions, and
what answers them:

| Ask | The client uses |
| --- | --- |
| "Find the lease agreement Sam sent in 2023" | `search`, with words and a date range, then `read_message` |
| "Which PDFs did example.org send me last year?" | `search` with `has:attachment filename:pdf` and the sender |
| "Summarise the thread about the kitchen quote" | `search`, then `read_thread` on the result's `thread_id` |
| "What did I offload in the newsletters rule, and is any of it worth keeping?" | `search` with the offloaded mail and the rule |
| "Who do I write to most, and which threads are longest?" | `report`, with `correspondents` and `threads` |
| "What takes up the space in my mailbox?" | `report`, with `storage` and `bulk` |

Search works on whole words and the [operators](../reference/search.md#operators)
(`label:`, `has:attachment`, `filename:`, `cc:`, `list:`, `is:bulk`), so
a client does best with the words a message would contain. Each result
carries the account and ID that `restore ACCOUNT --id` and `export` take,
so the client can give you the command to put a message back; running it
is yours to do, in a terminal.

## What reaches the model

What a tool returns goes into the model's context, and so to whoever runs
the model: with a hosted model, its provider. Choose the accounts you
serve with that in mind. The mail itself is written by other people and
may try to steer the model; the server has no tool that acts, so a
steered model can do nothing through it, and what it can do with the
client's other tools is up to the client's permissions
([What reaches the model](../reference/mcp.md#what-reaches-the-model)).

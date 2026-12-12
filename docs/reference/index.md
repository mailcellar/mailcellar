---
description: "Every mailcellar command and option, by page: backups, configuration, deduplication, offloading, forgetting, restore, export, search, the MCP server, legal holds and reports."
---

# Command reference

Every command and option. For a task from start to finish, see the
[guides](../guide/imap.md); for the design, [How it works](../architecture.md).

| Page | Commands |
| --- | --- |
| [Backups](backup.md) | `backup`, `count`, `meta`, `verify` |
| [Configuration](configuration.md) | the config folder, `accounts.toml`, `settings.toml`; `setup`, `auth`, `schedule`, `config` |
| [What changes your mailbox](what-changes-gmail.md) | the few commands that write to a mailbox, Gmail or IMAP |
| [Removing duplicates](dedup.md) | `dedup` |
| [Offloading old mail](offload.md) | `offload`, and the rule keys |
| [Forgetting mail](forget.md) | `forget`, and retention |
| [Restoring mail](restore.md) | `restore` |
| [Exporting mail](export.md) | `export` |
| [Searching mail](search.md) | `search`, `show` |
| [Serving the backups to an AI client](mcp.md) | `mcp` |
| [Legal holds](hold.md) | `hold` |
| [Reports](report.md) | `report` |
| [What stays stable](stability.md) | what 1.0 promises not to break, and how old names are retired |

## Accounts and output

`backup`, `count` and `meta` take every configured account unless given
some (an address, a config name like `work`, or a unique part of an
address). Each command takes `--help`.

Results go to stdout; progress, warnings and errors go to stderr. Add `-v`
anywhere on the line to also see the server's retries and rate-limit waits
(waits of 10 seconds or more show without it), or `-q` to see only warnings
and errors. `search --format json` (or `tsv`) prints one result per line,
for scripts and pickers such as fzf.

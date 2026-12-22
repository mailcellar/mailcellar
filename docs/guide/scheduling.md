---
description: "Run email backups weekly and unattended: a launchd agent on macOS, a cron line on Linux, and how to check each account's last backup and token."
---

# Scheduled backups

Through the Gmail API, backups read Gmail's change history, which Google keeps
for at least a week, often longer. For any account, `offload apply --trash`
wants a recent backup. Both assume backups
happen on time, so it is worth not depending on remembering.

```bash
mailcellar schedule install     # weekly, Sunday 03:30, every account
mailcellar schedule status      # is it installed; each account's last backup and token
mailcellar schedule remove
```

## What install does

**On macOS** it writes a launchd agent to
`~/Library/LaunchAgents/com.mailcellar.backup.plist` and loads it. The agent
runs `mailcellar backup --unattended` and appends its output to
`<data root>/logs/backup.log` (the log is not rotated). It records where your
config folder and data root are, so it doesn't depend on the folder it runs
from. Installing does not start a backup. Running `install` again replaces
the agent.

**Elsewhere** it prints the line to add to your crontab (`crontab -e`) and
changes nothing; mailcellar never edits a crontab.

`schedule install --print` shows what would be installed, on any system,
without installing it.

Choose when with `--daily` or `--weekly` (the default), `--at HH:MM` (03:30)
and, for weekly, `--weekday` (`sun`). Name accounts to back up only those
(`schedule install work`); with none named, the agent backs up every account
in `accounts.toml`, including ones you add later.

launchd doesn't run an agent while the Mac sleeps. A run that was missed
happens when it wakes, so a laptop that is closed on Sunday backs up on
Monday.

## It can't sign in

An unattended run has nobody to click through Google's consent screen. So
`--unattended` never opens a browser: if a token needs signing in, that
account's backup fails with the command that fixes it, the other accounts
still run, and the failure is recorded as an `error` run. It shows in
`mailcellar schedule status` and in `mailcellar report health` (the run's
reason is `needs-consent`). `schedule install` refuses an account that has no
token yet:

```bash
mailcellar auth work --scope readonly
```

With the Google Cloud consent screen in *Testing* status, a token expires
7 days after consent, which is the weekly schedule's own interval, so
publishing the app is the way to stop this (see
[Setting up Google Cloud](google-cloud.md#testing-or-in-production)).
Otherwise renew before it runs out:
`mailcellar auth work --scope readonly --renew`. The log carries mailcellar's
warning when a token is 5 days past consent.

## Status

```
Scheduled weekly on Sun at 03:30
Agent: ~/Library/LaunchAgents/com.mailcellar.backup.plist
Log:   <data root>/logs/backup.log
Log last written 2026-10-25 03:30 UTC
  alex@example.com: last backup 2026-10-25 03:30 UTC, ok; readonly token, 3 days since consent
```

`schedule status` exits 1 if anything needs attention:

- an account whose last backup failed, is more than two intervals old
  (one missed run is made up when the Mac wakes; with no schedule
  installed, two weeks), or has no backup run recorded;
- an account whose next backup will be refused: its backup isn't where
  it was (a volume not mounted), or its hash chain doesn't match its
  anchor. A refused run isn't recorded, so its last backup can still say
  `ok`;
- damaged files that the checks after the last eight backups found (a
  damaged file is found again each pass until it is repaired:
  [Recovering](recovery.md#a-damaged-or-lost-data-root) says how);
- an account with no token or no IMAP password, or a token more than
  `token_warn_days` past consent;
- an agent that is installed but not loaded.

## After upgrading

Upgrading mailcellar (`uv tool upgrade mailcellar` or `pipx upgrade
mailcellar`) needs no change to the schedule. The agent runs the
`mailcellar` that `install` found on your PATH, and an upgrade replaces the
program at that same path, so the next scheduled backup runs the new
version. A new version migrates the backup's databases itself the first
time it opens them ([What stays stable](../reference/stability.md)).

Just after a release, `uv tool upgrade mailcellar` may say there is
nothing to upgrade. uv keeps a copy of PyPI's list of versions for a
while, and a copy saved before the release doesn't list the new version.
This fetches mailcellar's list again and upgrades:

```bash
uv tool upgrade mailcellar --reinstall-package mailcellar
```

Run `schedule install` again, with the options you chose, only if that path
changes (when you move between uv, pipx and a clone, for instance) or if you
move the data root or the config folder: the agent keeps using the folders it
was installed with. `schedule install --print` shows
the path the agent would run.

## Removing it

`schedule remove` unloads the agent and deletes its file. The log is kept.

"""The mailcellar command, and where config and data are found."""

import os
import re
from pathlib import Path

import pytest

from fake_mailbox import FakeMailbox, raw_response
from mailcellar import cli, gmailapi
from mailcellar.backup import commands, schedule
from mailcellar.paths import (
    CONFIG_ENV,
    DATA_ENV,
    config_root,
    config_setting,
    expand_home,
    make_data_root,
)

A, B = "a@x.com", "b@y.com"


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """Two configured accounts with backups; a's config has a token and a client."""
    monkeypatch.chdir(tmp_path)
    config = tmp_path / "config"
    config.mkdir()
    (config / "accounts.toml").write_text(f'aa = "{A}"\nbb = "{B}"\n')
    (config / "aa").mkdir()
    (config / "aa" / "client_secrets.json").write_text('{"secret": "CLIENT-SECRET"}')
    gmailapi.token_file(config / "aa", "modify").write_text('{"token": "SECRET-TOKEN"}')
    gmails = {}
    for account in (A, B):
        gmails[account] = FakeMailbox({f"{account[0]}1": raw_response(f"{account[0]}1")})
        commands.backup(gmails[account], account, tmp_path / "data" / account)

    def connect(args):
        account, _folder = gmailapi.resolve_account(config, args.account)
        if account in getattr(connect, "broken", ()):
            raise gmailapi.GmailError(f"{account}: token revoked")
        return account, tmp_path / "data" / account, gmails[account]

    monkeypatch.setattr(commands, "connect", connect)
    return tmp_path, connect


def test_help_and_unknown_commands(capsys):
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: mailcellar <command>")
    assert all(f"mailcellar {c}" in out for c in cli.COMMANDS)
    for selection in ("--deleted", "FILE.mbox|FILE.zip|DIR/"):
        assert selection in out
    assert cli.main([]) == 2  # help, but a non-zero exit for scripts
    assert cli.main(["bakup"]) == 2
    assert "Did you mean 'backup'?" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["dedup", "offload", "report", "hold", "schedule"])
def test_help_names_every_subcommand(command, capsys):
    with pytest.raises(SystemExit):
        cli.main([command, "--help"])
    subcommands = re.search(r"\{([a-z,]+)\}", capsys.readouterr().out)[1].split(",")
    cli.main(["--help"])
    out = capsys.readouterr().out
    entry = out.split(f"\n  mailcellar {command} ")[1].split("\n  mailcellar ")[0]
    assert set(subcommands) <= set(re.findall(r"[a-z]+", entry))


def test_version_prints_the_installed_version(capsys):
    from importlib import metadata

    assert cli.main(["--version"]) == 0
    assert capsys.readouterr().out == f"mailcellar {metadata.version('mailcellar')}\n"
    assert cli.main(["-q", "--version"]) == 0  # -v and -q anywhere still apply
    assert capsys.readouterr().out.startswith("mailcellar ")
    assert cli.main(["version"]) == 0  # the bare word, as with help
    assert capsys.readouterr().out == f"mailcellar {metadata.version('mailcellar')}\n"


def test_version_is_unknown_when_not_installed(monkeypatch):
    import mailcellar

    def missing(_name):
        raise mailcellar.metadata.PackageNotFoundError

    monkeypatch.setattr(mailcellar.metadata, "version", missing)
    assert mailcellar.version() == "unknown"


def test_count_runs_every_account_by_default(setup, capsys):
    assert cli.main(["count"]) == 0
    out = capsys.readouterr().out
    assert f"── {A} ──" in out and f"── {B} ──" in out
    assert cli.main(["count", "bb"]) == 0  # by config name
    out = capsys.readouterr().out
    assert B in out and A not in out and "──" not in out


def test_one_failing_account_does_not_stop_the_others(setup, capsys):
    _tmp, connect = setup
    connect.broken = {A}
    assert cli.main(["count"]) == 1
    captured = capsys.readouterr()
    assert f"error: {A}: {A}: token revoked" in captured.err
    assert f"── {B} ──" in captured.out and "In backup" in captured.out
    with pytest.raises(SystemExit, match="token revoked"):  # alone, it fails outright
        cli.main(["count", A])


def test_folder_needs_one_account(setup):
    with pytest.raises(SystemExit, match="exactly one account"):
        cli.main(["backup", "--folder", "x"])


def test_config_shows_paths_and_accounts_but_no_secrets(setup, capsys):
    tmp_path, _connect = setup
    commands.backup(
        FakeMailbox({"c1": raw_response("c1")}), "c@z.com", tmp_path / "data" / "c@z.com"
    )
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    assert "SECRET-TOKEN" not in out and "CLIENT-SECRET" not in out
    rows = {}
    for line in out.splitlines():
        words = line.split()
        if words and "@" in words[0]:
            rows[words[0]] = line
    assert "aa" in rows[A] and "modify" in rows[A] and " yes " in rows[A]
    assert "bb" in rows[B] and "none" in rows[B] and " no " in rows[B]
    assert "not configured" in rows["c@z.com"]
    assert "$MAILCELLAR_CONFIG" in out  # the test fixture sets it


def test_config_shows_how_long_ago_each_token_was_authorised(setup, capsys):
    from datetime import UTC, datetime, timedelta

    tmp_path, _connect = setup
    token = tmp_path / "config" / "aa" / "token-readonly.json"
    ago = (datetime.now(UTC) - timedelta(days=3)).isoformat()
    token.write_text(f'{{"token": "SECRET-TOKEN", "authorised_at": "{ago}"}}')
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    row = next(line for line in out.splitlines() if line.split()[:1] == [A])
    assert "readonly (3 days)" in row  # recorded: its age
    assert "modify (age unknown)" in row  # from before consent was recorded
    assert "SECRET-TOKEN" not in out
    assert "since consent was given" in out and "--renew" in out


def test_config_without_accounts_file(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    assert "accounts.toml not found" in out and "missing" in out


def test_dispatch_to_the_other_tools(setup, capsys):
    with pytest.raises(SystemExit) as done:
        cli.main(["dedup", "--help"])
    assert done.value.code == 0 and "usage: mailcellar dedup" in capsys.readouterr().out
    assert cli.main(["report", "health"]) == 0
    assert capsys.readouterr().out.startswith(f"Backup health report — {A}, {B}")
    assert cli.main(["report", "senders", "aa", "--top", "3"]) == 0
    assert "Top" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="usage: mailcellar report senders"):
        cli.main(["report", "senders"])
    with pytest.raises(SystemExit) as done:
        cli.main(["report", "--help"])
    assert done.value.code == 0 and "senders" in capsys.readouterr().out
    with pytest.raises(SystemExit) as done:
        cli.main(["report", "senders", "--help"])
    out = capsys.readouterr().out
    assert done.value.code == 0 and "--top" in out and "--folder" not in out


def test_config_root_precedence(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv(CONFIG_ENV)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    user = tmp_path / "xdg" / "mailcellar"
    assert config_setting() == (user, "default")  # nothing exists yet: the new place
    (tmp_path / "config").mkdir()
    assert config_setting()[0] == tmp_path / "config"  # the old place, while it is the only one
    user.mkdir(parents=True)
    assert config_root() == user  # once moved, the new place wins
    monkeypatch.setenv(CONFIG_ENV, str(tmp_path / "elsewhere"))
    assert config_setting() == (tmp_path / "elsewhere", f"${CONFIG_ENV}")


@pytest.fixture
def usual_umask():
    """The usual umask, 022, whatever the test runner's: new folders are 755 unless told."""
    old = os.umask(0o022)
    yield
    os.umask(old)


def test_a_command_that_writes_creates_the_data_root_owner_only(tmp_path, monkeypatch, usual_umask):
    data = tmp_path / "home" / "mail" / "data"
    monkeypatch.setenv(DATA_ENV, str(data))
    assert cli.main(["config"]) == 0
    with pytest.raises(SystemExit):
        cli.main(["search", "--help"])
    assert not data.exists()  # reading, or asking for help, leaves it alone
    with pytest.raises(SystemExit, match="no backups found"):
        cli.main(["search", "anything"])
    assert data.stat().st_mode & 0o777 == 0o700


def refused(parent):
    parent.mkdir(mode=0o500)  # as /Volumes is, for a volume that isn't mounted
    return parent / "Backup" / "mail"


def dangling(parent):
    parent.symlink_to(parent.with_name("gone"))
    return parent


def under_a_file(parent):
    parent.write_text("")
    return parent / "mail"


@pytest.mark.parametrize("place", [refused, dangling, under_a_file])
@pytest.mark.parametrize("command", ["backup", "search"])
def test_a_data_root_that_can_t_be_created_is_an_error_not_a_traceback(
    tmp_path, monkeypatch, place, command
):
    data = place(tmp_path / "place")
    monkeypatch.setenv(DATA_ENV, str(data))
    with pytest.raises(SystemExit) as stopped:
        cli.main([command, "x"])
    message = str(stopped.value)
    assert message.startswith(f"error: can't create the data root {data}: ")
    assert "check that it is mounted" in message and "mailcellar config" in message


NO_HOME = "can't find the home folder in '~nosuchuser"


@pytest.mark.parametrize(
    ("variable", "value", "settings", "message"),
    [
        (None, "", "data_dri = 'x'\n", "unknown settings ['data_dri']"),
        (None, "", "data_dir = \n", "settings.toml: "),  # not TOML
        (None, "", "data_dir = '~nosuchuser/mail'\n", f"settings.toml: {NO_HOME}/mail'"),
        (DATA_ENV, "~nosuchuser/mail", "", f"${DATA_ENV}: {NO_HOME}/mail'"),
        (CONFIG_ENV, "~nosuchuser/config", "", f"${CONFIG_ENV}: {NO_HOME}/config'"),
    ],
)
@pytest.mark.parametrize("command", ["backup", "config", "report health", "schedule status"])
def test_a_bad_setting_is_an_error_not_a_traceback(
    tmp_path, monkeypatch, command, variable, value, settings, message
):
    config = tmp_path / "conf"
    config.mkdir()
    (config / "accounts.toml").write_text(f'aa = "{A}"\n')
    (config / "settings.toml").write_text(settings)
    monkeypatch.setenv(CONFIG_ENV, str(config))
    monkeypatch.delenv(DATA_ENV, raising=False)
    if variable:
        monkeypatch.setenv(variable, value)
    with pytest.raises(SystemExit) as stopped:
        cli.main(command.split())
    assert str(stopped.value).startswith("error: ") and message in str(stopped.value)


def test_a_bad_xdg_config_home_is_named(monkeypatch):
    monkeypatch.delenv(CONFIG_ENV)
    monkeypatch.setenv("XDG_CONFIG_HOME", "~nosuchuser/xdg")
    with pytest.raises(SystemExit) as stopped:
        cli.main(["config"])
    assert str(stopped.value) == f"error: $XDG_CONFIG_HOME: {NO_HOME}/xdg'"


IMAP = "setup new@example.org --imap imap.example.org"


@pytest.mark.parametrize(
    ("command", "option"),
    [
        ("mcp --data", "--data: "),
        (f"{IMAP} --no-auth --cafile", "--cafile: "),
        (f"{IMAP} --check --cafile", "--cafile: "),
        ("setup new@example.org --client", ""),
        ("setup new@example.org --service-account", ""),
        ("dedup index", ""),
        ("export aa --all --to", "--to: "),
        ("restore aa --from-mbox", "--from-mbox: "),
        ("restore aa --from-folder", "--from-folder: "),
        ("report senders aa --folder", "--folder: "),
    ],
)
def test_an_option_naming_an_unknown_home_folder_is_an_error_not_a_traceback(
    setup, command, option
):
    with pytest.raises(SystemExit) as stopped:
        cli.main([*command.split(), "~nosuchuser/x.zip"])
    assert str(stopped.value) == f"error: {option}{NO_HOME}/x.zip'"


def test_expanding_the_home_folder_leaves_a_relative_path_relative(tmp_path):
    assert str(expand_home("mail/x.zip")) == "mail/x.zip"  # printed as it was typed
    assert expand_home("~/x.zip") == tmp_path / "home" / "x.zip"


def test_only_expand_home_expands_a_home_folder():
    """Path.expanduser() elsewhere would end a mistyped `~name` in a traceback."""
    src = Path(cli.__file__).parent
    uses = [p.relative_to(src) for p in src.rglob("*.py") if "expanduser(" in p.read_text("utf-8")]
    assert uses == [Path("paths.py")]


def test_a_cafile_with_an_unknown_home_folder_stops_only_its_account(setup, capsys):
    root, _connect = setup
    toml = root / "config" / "aa" / gmailapi.IMAP_SETTINGS
    toml.write_text('host = "imap.example.org"\ncafile = "~nosuchuser/ca.pem"\n')
    problem = f"{toml}: cafile: {NO_HOME}/ca.pem'"
    assert cli.main(["config"]) == 0
    out = capsys.readouterr().out
    assert "imap (can't be used: " in out and B in out  # a long reason is cut in the table
    with pytest.raises(gmailapi.GmailError) as refused:  # what the per-account loops catch
        gmailapi.imap_settings(toml.parent, A)
    assert str(refused.value) == problem


@pytest.mark.parametrize("text", [b"aa = \n", b'aa = "\xff@x.com"\n'])
@pytest.mark.parametrize(
    "command", ["backup", "auth --scope readonly", "schedule status", f"{IMAP} --no-auth"]
)
def test_a_mistake_in_accounts_toml_is_an_error_not_a_traceback(setup, command, text):
    root, _connect = setup
    (root / "config" / "accounts.toml").write_bytes(text)
    with pytest.raises(SystemExit) as stopped:
        cli.main(command.split())
    assert str(stopped.value).startswith("error: ")
    assert "accounts.toml" in str(stopped.value)


def test_config_and_report_health_say_what_is_wrong_with_accounts_toml(setup, capsys):
    root, _connect = setup
    path = root / "config" / "accounts.toml"
    path.write_text("aa = \n")
    assert cli.main(["config"]) == 0
    assert f"{path}: Invalid value" in capsys.readouterr().out
    assert cli.main(["report", "health"]) == 0  # the rest of the report needs no accounts.toml
    assert f"warning: no token ages: {path}: Invalid value" in capsys.readouterr().err


def test_a_bad_setting_does_not_stop_a_command_that_never_reads_it(tmp_path, monkeypatch):
    (config := tmp_path / "conf").mkdir()
    (config / "settings.toml").write_text("data_dri = 'x'\n")
    monkeypatch.setenv(CONFIG_ENV, str(config))
    monkeypatch.delenv(DATA_ENV, raising=False)
    monkeypatch.setattr(schedule.Path, "home", classmethod(lambda cls: tmp_path))
    monkeypatch.setattr(schedule.sys, "platform", "darwin")
    monkeypatch.setattr(schedule, "launchctl", lambda *args: (0, ""))
    plist = schedule.plist_path(tmp_path)
    plist.parent.mkdir(parents=True)
    plist.write_text("")
    assert cli.main(["schedule", "remove"]) == 0
    assert not plist.exists()


def test_an_existing_data_root_keeps_its_mode(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    data.chmod(0o750)
    make_data_root()
    assert data.stat().st_mode & 0o777 == 0o750


def test_verbose_and_quiet_set_the_log_level_anywhere_on_the_line(setup, capsys):
    import logging

    root = logging.getLogger("mailcellar")
    assert cli.main(["count", "-q"]) == 0
    assert root.level == logging.WARNING
    assert cli.main(["-v", "count", "aa"]) == 0
    assert root.level == logging.DEBUG
    assert cli.main(["count", "aa"]) == 0
    assert root.level == logging.INFO
    logging.getLogger("mailcellar.x").warning("disk nearly full")
    assert capsys.readouterr().err.endswith("warning: disk nearly full\n")


def test_backup_status_lines_are_log_output(setup, capsys):
    assert cli.main(["backup", A]) == 0
    captured = capsys.readouterr()
    assert "Using backup folder" in captured.err
    assert "Using backup folder" not in captured.out
    assert cli.main(["-q", "backup", A]) == 0
    captured = capsys.readouterr()
    assert "Using backup folder" not in captured.err + captured.out


def test_backup_listing_summary_is_log_output(setup, capsys):
    assert cli.main(["backup", A, "--full"]) == 0
    captured = capsys.readouterr()
    assert "Gmail has 1 messages" in captured.err
    assert "Gmail has 1 messages" not in captured.out
    assert cli.main(["-q", "backup", A, "--full"]) == 0
    captured = capsys.readouterr()
    assert "Gmail has" not in captured.err + captured.out


def test_fatal_errors_use_the_log_prefix(setup):
    with pytest.raises(SystemExit) as fatal:
        cli.main(["backup", "--folder", "x"])
    assert str(fatal.value).startswith("error: ")


def test_backup_refuses_a_missing_backup_and_goes_on_to_the_next(setup, capsys):
    tmp_path, _connect = setup
    (tmp_path / "data" / A).rename(tmp_path / "elsewhere")  # e.g. a volume not mounted
    assert cli.main(["backup"]) == 1
    captured = capsys.readouterr()
    assert f"{A}: no backup in" in captured.err and "isn't mounted" in captured.err
    assert not (tmp_path / "data" / A).exists()
    assert f"── {B} ──" in captured.out + captured.err and "Downloaded 0 messages" in captured.out

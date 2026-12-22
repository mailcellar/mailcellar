"""restore --from-mbox and --from-folder: mail back from other sources."""

import base64
import sqlite3
from pathlib import Path

import pytest

from mailcellar import cli as mailcellar
from mailcellar import gmailapi
from mailcellar.backup import commands, gyb, sidecar
from mailcellar.hold import holds
from mailcellar.restore import apply as restore
from mailcellar.restore import mbox, sources
from mailcellar.restore.apply import read_raw
from test_index import make_eml
from test_restore import LABELS, A, B, Gmail, message

# ── reading an mbox ──────────────────────────────────────────────────────────


def spans_of(data: bytes, tmp_path) -> list[bytes]:
    path = tmp_path / "box.mbox"
    path.write_bytes(data)
    with path.open("rb") as fh:
        return [data[s:e] for s, e in mbox.entries(fh)]


def test_messages_start_at_from_lines_at_the_start_or_after_a_blank_line(tmp_path):
    data = (
        b"From a Mon Jan  1 00:00:00 2024\nSubject: one\n\nbody\nFrom here on, a body line\n\n"
        b"From b Tue Jan  2 00:00:00 2024\nSubject: two\n\nbody\n\n"
    )
    assert spans_of(data, tmp_path) == [
        b"Subject: one\n\nbody\nFrom here on, a body line\n\n",
        b"Subject: two\n\nbody\n\n",
    ]


def test_crlf_mbox_files_are_split_too(tmp_path):
    data = b"From a\r\nSubject: one\r\n\r\nx\r\n\r\nFrom b\r\nSubject: two\r\n\r\ny\r\n"
    assert spans_of(data, tmp_path) == [
        b"Subject: one\r\n\r\nx\r\n\r\n",
        b"Subject: two\r\n\r\ny\r\n",
    ]


def test_a_file_without_from_lines_has_no_messages(tmp_path):
    assert spans_of(b"Subject: x\n\nbody\n", tmp_path) == []


@pytest.mark.parametrize(
    "entry, expected",
    [
        (b"A: b\n\n>From x\n>>From y\n>Fromage\n", b"A: b\n\nFrom x\n>From y\n>Fromage\n"),
        (b"A: b\n\nbody\n\n", b"A: b\n\nbody\n"),  # the blank line the mbox added
        (b"A: b\r\n\r\nbody\r\n\r\n", b"A: b\r\n\r\nbody\r\n"),
        (b"A: b\n\nbody", b"A: b\n\nbody"),
    ],
)
def test_an_entry_becomes_the_message(entry, expected):
    assert mbox.message(entry) == expected


def test_the_headers_takeout_adds_are_removed_and_nothing_else():
    entry = (
        b"X-GM-THRID: 123\nX-Gmail-Labels: Inbox,\n Work\nSubject: hi\n"
        b"Message-ID: <m@example.com>\n\nX-Gmail-Labels: in the body stays\n\n"
    )
    assert mbox.message(entry) == (
        b"Subject: hi\nMessage-ID: <m@example.com>\n\nX-Gmail-Labels: in the body stays\n"
    )
    plain = b"Subject: hi\n\nbody\n"
    assert mbox.without_added_headers(plain) is plain


@pytest.mark.parametrize(
    "names, expected",
    [
        (
            ["Inbox", "Sent", "Starred", "Important", "Unread"],
            ("INBOX", "SENT", "STARRED", "IMPORTANT", "UNREAD"),
        ),
        (["INBOX", "UNREAD", "work"], ("INBOX", "UNREAD", "work")),  # as export writes them
        (["Category Promotions", "CATEGORY_SOCIAL"], ("CATEGORY_PROMOTIONS", "CATEGORY_SOCIAL")),
        (["Opened", "Archived", "Work", " Work "], ("Work",)),
        (["Drafts", "Spam", "Trash", "Chat"], ("DRAFT", "SPAM", "TRASH", "CHAT")),
        (["Clients/Acme", ""], ("Clients/Acme",)),
        # Takeout in the account's language: German, French, Turkish (dotless ı)
        (["Posteingang", "Gesendet", "Projekte"], ("INBOX", "SENT", "Projekte")),
        (["Boîte de réception", "Messages envoyés"], ("INBOX", "SENT")),
        (["Önemli", "Gelen  Kutusu"], ("IMPORTANT", "INBOX")),
    ],
)
def test_takeout_label_names_become_gyb_labels(names, expected):
    assert mbox.label_names(names) == expected


@pytest.mark.parametrize(
    "raw, end",
    [
        (b"A: 1\r\nB: 2\r\n\r\nbody", 10),
        (b"A: 1\nB: 2\n\nbody", 9),
        (b"A: 1\n\r\nbody", 4),  # an LF header line, then a CRLF blank line
        (b"A: 1\r\n\nbody", 4),
        (b"A: 1\nno blank line", 18),
    ],
)
def test_the_headers_end_at_the_first_blank_line_whatever_its_line_ending(raw, end):
    assert mbox.header_end(raw) == end


def test_a_body_line_like_an_added_header_stays_with_mixed_line_endings():
    raw = b"A: \n\r\nX-Gmail-Labels: in the body\n"
    assert mbox.without_added_headers(raw) == raw


@pytest.mark.parametrize(
    "header, expected",
    [
        # raw UTF-8, as an mbox from elsewhere may hold it
        ("X-Gmail-Labels: Café,Москва,📁 Files".encode(), ("Café", "Москва", "📁 Files")),
        ("X-Gmail-Labels: Entwürfe,Posteingang".encode(), ("DRAFT", "INBOX")),
        # RFC 2047, as `mailcellar export` writes non-ASCII labels
        (b"X-Gmail-Labels: =?utf-8?b?Q2Fmw6k=?=", ("Café",)),
        # folded onto a second line
        (b"X-Gmail-Labels: Inbox,\r\n Clients/Acme", ("INBOX", "Clients/Acme")),
        # not UTF-8: read as Latin-1 rather than lost
        (b"X-Gmail-Labels: Caf\xe9", ("Café",)),
    ],
)
def test_labels_are_read_from_the_header_bytes(header, expected):
    entry = header + b"\r\nSubject: x\r\n\r\nbody with X-Gmail-Labels: no\r\n"
    assert mbox.labels(entry) == expected


def test_an_export_mbox_round_trips_non_ascii_labels():
    from mailcellar.restore.export import labels_header

    entry = labels_header(("Café", "Москва"), b"\r\n") + b"Subject: x\r\n\r\nbody\r\n"
    assert mbox.labels(entry) == ("Café", "Москва")


@pytest.mark.parametrize(
    "labels", [("Clients, Acme", "INBOX"), ('say "hi"', '"quoted"'), ("Café, Paris", "Москва")]
)
def test_an_export_mbox_round_trips_labels_with_commas_and_quotes(labels):
    from mailcellar.restore.export import labels_header, takeout_names

    entry = labels_header(takeout_names(labels), b"\r\n") + b"Subject: x\r\n\r\nbody\r\n"
    assert set(mbox.labels(entry)) == set(labels)


def test_labels_come_from_the_x_gmail_labels_header():
    entry = b'X-Gmail-Labels: Inbox,"Clients, Acme",Opened\nSubject: x\n\nbody\n'
    assert mbox.labels(entry) == ("INBOX", "Clients, Acme")
    encoded = b"X-Gmail-Labels: =?utf-8?q?Caf=C3=A9?=\n\nbody\n"
    assert mbox.labels(encoded) == ("Café",)
    assert mbox.labels(b"Subject: x\n\nX-Gmail-Labels: Inbox\n") == ()


# ── the other pieces ─────────────────────────────────────────────────────────


def test_dates_are_read_from_gyb_and_from_the_date_header():
    assert sources.local_ms("not a date") == 0
    assert sources.local_ms("2024-01-02 03:04:05") > 0
    assert sources.date_header_ms(b"Date: Tue, 02 Jan 2024 00:00:00 +0000\n\nx") == 1704153600000
    assert sources.date_header_ms(b"Date: whenever\n\nx") == 0
    assert sources.date_header_ms(b"Subject: x\n\nDate: Tue, 02 Jan 2024 00:00:00 +0000\n") == 0


def test_sources_that_are_not_there_say_so(tmp_path):
    with pytest.raises(sources.SourceError, match="no msg-db.sqlite"):
        sources.from_folder(tmp_path)
    with pytest.raises(sources.SourceError, match="not a file"):
        sources.from_mbox(tmp_path / "missing.mbox")
    (tmp_path / "empty.mbox").write_bytes(b"Subject: x\n\nno separators\n")
    with pytest.raises(sources.SourceError, match="no messages"):
        sources.from_mbox(tmp_path / "empty.mbox")


# ── the command ──────────────────────────────────────────────────────────────


@pytest.fixture
def env(tmp_path, monkeypatch):
    """
    A's backup of p1, p2, p3 and k1; p1, p2 and p3 are gone from Gmail, which
    still has p3 under another ID (q3). k1 stays.
    """
    monkeypatch.chdir(tmp_path)
    msgs = {g: message(g) for g in ("p1", "p3", "k1")}
    msgs["p2"] = message("p2", labels=("Label_1", "INBOX"))
    gmail = Gmail(msgs)
    folder = tmp_path / "data" / A
    commands.backup(gmail, A, folder)
    for gid in ("p1", "p2", "p3"):
        del gmail.messages[gid]
    gmail.messages["q3"] = message("q3", body=make_eml(msgid="<p3@x>"))

    gmails = {A: gmail, B: Gmail({}, account=B)}
    monkeypatch.setattr(
        gmailapi,
        "resolve_account",
        lambda root, name: (B, Path("cfg-b")) if name in ("b", B) else (A, Path("cfg")),
    )
    monkeypatch.setattr(
        gmailapi,
        "load_credentials",
        lambda f, account, scope, interactive=True: (
            scope if interactive else pytest.fail("signed in non-interactively")
        ),
    )
    monkeypatch.setattr(gmailapi, "GmailAccount", lambda name, scope: gmails[name])
    gmail.folder, gmail.other = folder, gmails[B]
    return gmail


def run(*args, account=A):
    return mailcellar.main(["restore", account, "--config", "cfg", "--log", "log.csv", *args])


def imports(gmail):
    return {c[1]: c for c in gmail.calls if c[0] == "import"}


def backup_state(folder):
    return sorted(p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()), [
        r[0]
        for r in sqlite3.connect(folder / "msg-db.sqlite").execute(
            "SELECT uid FROM uids ORDER BY 1"
        )
    ]


def test_a_gyb_folder_with_a_chain_is_checked_against_it(env):
    (path,) = [bm.path for bm in gyb.iter_backup(env.folder) if bm.gmail_id == "k1"]
    path.write_bytes(path.read_bytes() + b"\nAdded later.\n")
    (c,) = [c for c in sources.from_folder(env.folder) if c.source_id == "k1"]
    assert restore.check_backup(c)[0] == restore.CHANGED_SINCE_RECORDED


def test_an_mbox_from_export_restores_byte_for_byte_with_its_labels(env, capsys, tmp_path):
    # export a second backup's mail, then restore the mbox into B
    folder_b = tmp_path / "data" / "src@example.org"
    src = Gmail({"s1": message("s1", labels=("Label_1", "INBOX")), "s2": message("s2")})
    commands.backup(src, "src@example.org", folder_b)
    assert mailcellar.main(["export", "src@example.org", "--all", "--to", "out.mbox"]) == 0
    capsys.readouterr()
    assert run("--from-mbox", "out.mbox", "--yes", account="b") == 0
    got = imports(env.other)
    assert set(got) == {"mbox-1", "mbox-2"}
    uploaded = {
        k: base64.urlsafe_b64decode(env.other.messages[c[2]]["raw"]) for k, c in got.items()
    }
    originals = sorted(p.read_bytes() for p in folder_b.rglob("*.eml"))
    assert sorted(uploaded.values()) == originals  # the X-Gmail-Labels header is gone
    labels = sorted(sorted(env.other.label_names(c[3])) for c in got.values())
    assert labels == [["INBOX", "work"], ["work"]]


def test_a_takeout_mbox_restores_with_its_labels(env, capsys, tmp_path):
    body = make_eml(msgid="<t1@example.com>", body="From the archive\nhello")
    escaped = body.replace(b"\nFrom the", b"\n>From the")
    box = (
        b"From 1234@xxx Mon Jan 01 00:00:00 +0000 2024\n"
        b"X-GM-THRID: 1\nX-Gmail-Labels: Inbox,Opened,Category Updates,Receipts\n" + escaped + b"\n"
    )
    (tmp_path / "takeout.mbox").write_bytes(box)
    assert run("--from-mbox", "takeout.mbox", "--yes", account="b") == 0
    (call,) = imports(env.other).values()
    assert base64.urlsafe_b64decode(env.other.messages[call[2]]["raw"]) == body
    # Opened is Takeout's marker, not a label (real Gmail has CATEGORY_UPDATES as a system label)
    assert sorted(env.other.label_names(call[3])) == ["CATEGORY_UPDATES", "INBOX", "Receipts"]


def test_a_gyb_folder_from_elsewhere_restores_and_is_left_as_it_was(env, tmp_path):
    other = tmp_path / "elsewhere"
    src = Gmail({"s1": message("s1"), "k1": message("k1")})
    commands.backup(src, "old@example.org", other)
    before = backup_state(other)
    assert run("--from-folder", str(other), "--yes") == 0
    assert set(imports(env)) == {"s1"}  # A's Gmail has k1 with the same content
    assert backup_state(other) == before


def test_sources_narrow_by_id_date_sender_and_limit(env, capsys, tmp_path):
    other = tmp_path / "elsewhere"
    commands.backup(Gmail({g: message(g) for g in ("s1", "s2", "s3")}), "old@example.org", other)
    capsys.readouterr()
    run("--from-folder", str(other), "--id", "s2")
    assert f"{other}: 1 messages" in capsys.readouterr().out
    run("--from-folder", str(other), "--limit", "2")
    assert f"{other}: 2 messages" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="Nothing to do"):
        run("--from-folder", str(other), "--sender", "@nowhere.example")


def test_repeated_runs_from_a_folder_with_a_limit_carry_on(env, tmp_path):
    other = tmp_path / "elsewhere"
    gids = ("s1", "s2", "s3")
    commands.backup(Gmail({g: message(g) for g in gids}), "old@example.org", other)
    for _ in range(3):  # found by Message-ID once uploaded, which doesn't use up the limit
        run("--from-folder", str(other), "--limit", "2", "--yes")
    assert [c[1] for c in env.calls if c[0] == "import"] == ["s1", "s2", "s3"]  # each once


def test_uploads_are_indexed_so_a_run_again_and_the_next_backup_read_none_back(env, tmp_path):
    other = tmp_path / "elsewhere"
    commands.backup(Gmail({g: message(g) for g in ("s1", "s2")}), "old@example.org", other)
    run("--from-folder", str(other), "--yes")
    new = {c[2] for c in env.calls if c[0] == "import"}
    paths = {bm.gmail_id: bm.path for bm in gyb.iter_backup(env.folder)}
    sources = {bm.gmail_id: bm.path for bm in gyb.iter_backup(other)}
    assert all(
        paths[c[2]].read_bytes() == sources[c[1]].read_bytes() for c in imports(env).values()
    )
    env.fetched.clear()
    run("--from-folder", str(other), "--yes")  # no backup since
    assert not new & set(env.fetched)  # found, compared by the hashes the restore indexed
    assert len([c for c in env.calls if c[0] == "import"]) == 2  # not sent again
    commands.backup(env, A, env.folder)
    assert not new & set(env.fetched)  # the next backup has them already


def test_an_mbox_entry_is_indexed_by_its_bytes_and_the_backup_verifies(env, tmp_path):
    from mailcellar.backup import chain, verify
    from mailcellar.paths import backup_folder

    body = make_eml(msgid="<t1@example.com>", body="hello")
    (tmp_path / "takeout.mbox").write_bytes(
        b"From 1234@xxx Mon Jan 01 00:00:00 +0000 2024\nX-Gmail-Labels: Inbox\n" + body + b"\n"
    )
    assert run("--from-mbox", "takeout.mbox", "--yes", account="b") == 0
    (call,) = imports(env.other).values()
    folder = backup_folder(B)  # B's first backup starts with what was restored
    (path,) = [bm.path for bm in gyb.iter_backup(folder) if bm.gmail_id == call[2]]
    assert path.read_bytes() == body  # the entry, Takeout's header taken off, not the mbox
    assert verify.verify_backup(folder).ok and chain.check(folder, B).failures == ()
    last = chain.parse_line(chain.read_lines(folder)[-1])
    assert last.op == "restore" and [g for g, _h in last.added] == [call[2]]


def test_a_backup_of_the_other_providers_ids_is_not_indexed_into(env, tmp_path, capsys):
    other = tmp_path / "elsewhere"
    commands.backup(Gmail({"s1": message("s1")}), "old@example.org", other)
    con = sidecar.open_meta(env.folder)
    sidecar.record_provider(con, "imap", "imap")  # A's backup holds IMAP IDs; A is now Gmail
    con.commit()
    con.close()
    with pytest.raises(SystemExit, match="would mix them"):
        run("--from-folder", str(other))
    assert not [c for c in env.calls if c[0] == "import"]


def test_gmail_moved_from_imap_to_the_api_is_indexed_into(env, tmp_path):
    other = tmp_path / "elsewhere"
    commands.backup(Gmail({"s1": message("s1")}), "old@example.org", other)
    con = sidecar.open_meta(env.folder)
    sidecar.record_provider(con, "imap", "gmail")  # Gmail's IDs, last backed up over IMAP
    con.commit()
    con.close()
    assert run("--from-folder", str(other), "--yes") == 0
    assert len([c for c in env.calls if c[0] == "import"]) == 1
    assert (sidecar.provider(env.folder), sidecar.id_kind(env.folder)) == ("gmail", "gmail")


@pytest.mark.parametrize("source", ["another folder", "its own backup"])
def test_a_label_hold_covers_mail_restored_after_a_move_from_imap(env, tmp_path, source):
    con = sidecar.open_meta(env.folder)
    sidecar.record_provider(con, "imap", "gmail")
    over_imap = [
        {"id": name, "name": name, "type": "system" if gid == name else "user"}
        for gid, name in LABELS.items()
    ]
    sidecar.replace_label_catalogue(con, over_imap)  # a label's ID is its name there
    con.commit()
    con.close()
    assert mailcellar.main(["hold", "add", "case", A, "--label", "work", "--reason", "x"]) == 0
    before = set(holds.held(env.folder, commands.now_ms()))
    assert before == {"p1", "p2", "p3", "k1"}
    if source == "another folder":
        other = tmp_path / "elsewhere"
        commands.backup(Gmail({"s1": message("s1")}), "old@example.org", other)
        assert run("--from-folder", str(other), "--yes") == 0
    else:
        assert run("--id", "p1", "--yes") == 0
    (call,) = imports(env).values()
    assert set(holds.held(env.folder, commands.now_ms())) == before | {call[2]}


@pytest.mark.parametrize(
    "args, message_",
    [
        (["--from-mbox", "x.mbox", "--all"], "take every message they hold"),
        (["--from-folder", "x", "--offloaded"], "take every message they hold"),
        (["--from-mbox", "x.mbox", "--to", "b"], "name the account to restore into"),
        (["--from-mbox", "x.mbox", "--from-folder", "x"], "not allowed with"),
    ],
)
def test_sources_refuse_what_makes_no_sense(env, capsys, args, message_):
    with pytest.raises(SystemExit):
        run(*args)
    assert message_ in capsys.readouterr().err


def test_the_backup_restored_into_is_not_a_folder_from_elsewhere(env, capsys):
    with pytest.raises(SystemExit):
        run("--from-folder", str(env.folder))
    assert "select its mail with --offloaded" in capsys.readouterr().err


def test_read_raw_reads_an_mbox_entry_where_the_candidate_says(tmp_path):
    (tmp_path / "a.mbox").write_bytes(
        b"From x\nSubject: one\n\n>From a\n\nFrom y\nSubject: two\n\nb\n"
    )
    first, second = sources.from_mbox(tmp_path / "a.mbox")
    assert read_raw(first) == b"Subject: one\n\nFrom a\n"
    assert read_raw(second) == b"Subject: two\n\nb\n"
    assert (first.source_id, second.source_id) == ("mbox-1", "mbox-2")


def test_a_folder_from_elsewhere_lists_restored_mail_once(env, tmp_path):
    other = tmp_path / "elsewhere"
    src = Gmail({"s1": message("s1"), "s2": message("s2")})
    commands.backup(src, "old@example.org", other)
    con = sidecar.open_meta(other)
    sidecar.record_restored(con, "s2", "s1", "import", "run", 1)  # s2 lives on as s1
    con.commit()
    con.close()
    assert [c.source_id for c in sources.from_folder(other)] == ["s1"]


def test_a_folder_whose_index_names_files_outside_it_is_kept_to_itself(tmp_path, caplog):
    outside = tmp_path / "outside.txt"
    outside.write_text("Subject: not mail\n\na file outside the folder\n")
    folder = tmp_path / "foreign"
    con = gyb.open_backup(folder, "someone@example.com")
    for uid, rel in (("r1", "../outside.txt"), ("a1", str(outside))):
        cur = con.execute(
            "INSERT INTO messages (message_filename, message_internaldate) VALUES (?, ?)",
            (rel, "2026-01-01 00:00:00"),
        )
        con.execute("INSERT INTO uids (message_num, uid) VALUES (?, ?)", (cur.lastrowid, uid))
    con.commit()
    assert sources.from_folder(folder) == []  # neither file is read, so neither is restored
    assert caplog.text.count("is outside the folder; skipped") == 2

    # Nor does a prune move them: their rows go, the files stay where they are.
    manifest = gyb.prune(con, folder, ["r1", "a1"], tmp_path / "pruned")
    con.close()
    assert [m["file"] for m in manifest] == ["was missing", "was missing"]
    assert outside.is_file() and not list((tmp_path / "pruned").rglob("*.txt"))


def test_a_symlink_in_the_folder_that_leads_out_of_it_is_not_followed(tmp_path, caplog):
    outside = tmp_path / "outside.eml"
    outside.write_text("Subject: not mail\n\na file outside the folder\n")
    folder = tmp_path / "foreign"
    con = gyb.open_backup(folder, "someone@example.com")
    (folder / "2026").mkdir()
    (folder / "2026" / "l1.eml").symlink_to(outside)
    (folder / "2026" / "f1.eml").write_text("Subject: inside\n\nmail\n")
    for uid in ("l1", "f1"):
        cur = con.execute(
            "INSERT INTO messages (message_filename, message_internaldate) VALUES (?, ?)",
            (f"2026/{uid}.eml", "2026-01-01 00:00:00"),
        )
        con.execute("INSERT INTO uids (message_num, uid) VALUES (?, ?)", (cur.lastrowid, uid))
    con.commit()
    con.close()
    assert [bm.gmail_id for bm in gyb.iter_backup(folder)] == ["f1"]
    assert list(gyb.message_files(folder, ["l1", "f1"])) == ["f1"]
    assert caplog.text.count("is outside the folder; skipped") == 1

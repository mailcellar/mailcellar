"""show: one backed-up message to read, and the view it is printed from."""

import json
import sqlite3
import subprocess
import sys
from email.message import EmailMessage
from pathlib import Path

import pytest

from fake_mailbox import ACCOUNT, FakeMailbox, raw_response
from mailcellar import cli, gmailapi
from mailcellar.backup import commands, sidecar
from mailcellar.hold import holds
from mailcellar.message import html_lines
from mailcellar.search.query import Offload
from mailcellar.show.view import JSON_MAX_CHARS, Stored, render_text, view

T0 = 1_700_006_400_000  # 2023-11-15 00:00 UTC
BATCH = "2026-01-15-093000"
PDF = b"%PDF-1.4 not really a pdf"


def eml(subject="Hi", body="Hello", html=None, attach=None) -> bytes:
    m = EmailMessage()
    m["From"] = "Alice Example <alice@example.com>"
    m["To"] = "Bob Example <bob@example.com>, carol@example.net"
    m["Subject"] = subject
    m["Date"] = "Wed, 15 Nov 2023 09:30:00 +0000"
    m["Message-ID"] = "<m1@example.com>"
    if body is None:
        m.set_content(html, subtype="html")
    else:
        m.set_content(body)
        if html is not None:
            m.add_alternative(html, subtype="html")
    if attach:
        m.add_attachment(attach, maintype="application", subtype="pdf", filename="invoice.pdf")
    return m.as_bytes()


def stored(raw: bytes, **changes) -> Stored:
    fields = dict(
        account=ACCOUNT,
        gmail_id="m1",
        path=Path("2023/11/15/m1.eml"),
        raw=raw,
        internal_date=T0,
        labels=("INBOX",),
        offload=None,
        hold=None,
    )
    return Stored(**(fields | changes))


# ── the view ─────────────────────────────────────────────────────────────────


def test_the_view_decodes_the_headers_and_keeps_the_body_s_lines():
    v = view(stored(eml("=?utf-8?q?Caf=C3=A9_menu?=", "Dear Bob,\n\nThe menu.\n  Alice")))
    assert dict(v.headers) == {
        "From": "Alice Example <alice@example.com>",
        "To": "Bob Example <bob@example.com>, carol@example.net",
        "Date": "Wed, 15 Nov 2023 09:30:00 +0000",
        "Subject": "Café menu",
        "Message-ID": "<m1@example.com>",
    }
    assert [name for name, _ in v.headers] == ["From", "To", "Date", "Subject", "Message-ID"]
    assert v.body == "Dear Bob,\n\nThe menu.\nAlice"
    assert v.date == "2023-11-15" and not v.truncated and v.attachments == ()


def test_html_only_mail_is_shown_as_text_with_its_lines():
    markup = (
        "<html><head><style>p{color:red}</style></head><body>"
        "<p>Fish &amp; chips</p><p>caf&eacute;<br>Fridays</p><!-- hidden -->"
        "<ul><li>one</li><li>two</li></ul><script>alert(1)</script></body></html>"
    )
    assert (
        view(stored(eml(body=None, html=markup))).body == "Fish & chips\n\ncafé\nFridays\none\ntwo"
    )
    assert html_lines("<div>a</div>\n\n\n<div>b</div>") == "a\n\nb"


def test_the_plain_text_is_shown_when_there_is_one():
    v = view(stored(eml(body="Plain words", html="<p>HTML words</p>")))
    assert v.body == "Plain words"


def test_an_empty_plain_part_beside_the_html_shows_the_html():
    assert view(stored(eml(body="\n  \n", html="<p>HTML words</p>"))).body == "HTML words"


def test_the_body_is_cut_at_max_chars_and_says_so():
    v = view(stored(eml(body="x" * 50)), max_chars=20)
    assert v.body == "x" * 20 and v.truncated
    assert "[cut at 20 characters" in render_text(v)
    assert view(stored(eml(body="x" * 50)), max_chars=0).body == "x" * 50
    assert not view(stored(eml(body="x" * 50)), max_chars=50).truncated


def test_attachments_are_listed_never_shown():
    v = view(stored(eml(attach=PDF)))
    (a,) = v.attachments
    assert (a.index, a.filename, a.mime_type, a.size, a.inline) == (
        0,
        "invoice.pdf",
        "application/pdf",
        len(PDF),
        False,
    )
    assert "not really" not in v.body
    assert "0  invoice.pdf  application/pdf" in render_text(v)


def test_the_text_says_what_the_backup_records():
    text = render_text(
        view(stored(eml(), labels=("INBOX", "Work"), offload=Offload(BATCH, "old"), hold="case"))
    )
    assert f"Backup:     {ACCOUNT} m1, 2023-11-15" in text
    assert "Labels:     INBOX, Work" in text
    assert f"old, batch {BATCH}; bring it back with: mailcellar restore {ACCOUNT} --id m1" in text
    assert "Hold:       case" in text


def test_a_message_with_no_text_says_so():
    m = EmailMessage()
    m["Subject"] = "Scan"
    m.add_attachment(PDF, maintype="application", subtype="pdf", filename="scan.pdf")
    v = view(stored(m.as_bytes()))
    assert v.body == "" and "(no text)" in render_text(v)


# ── the command ──────────────────────────────────────────────────────────────


@pytest.fixture
def backup(tmp_path, monkeypatch):
    """m1 with an attachment; m2 offloaded and held; m3 a long newsletter."""
    monkeypatch.chdir(tmp_path)
    specs = {
        "m1": eml("Invoice", "Please find it attached.", attach=PDF),
        "m2": eml("Contract", "The signed copy."),
        "m3": eml("Newsletter", None, html="<p>" + "news " * 10_000 + "</p>"),
    }
    folder = tmp_path / "data" / ACCOUNT
    messages = {gid: raw_response(gid, ms=T0, body=body) for gid, body in specs.items()}
    commands.backup(FakeMailbox(messages), ACCOUNT, folder)
    con = sidecar.open_meta(folder)
    sidecar.record_offloaded(con, ["m2"], BATCH, "old work", 1_000)
    con.commit()
    con.close()
    holds.add(folder, ACCOUNT, holds.Hold("case", "a dispute", holds.criteria(ids=("m2",)), 1))
    # nothing in show may need Gmail
    monkeypatch.setattr(gmailapi, "load_credentials", lambda *a, **k: 1 / 0)
    return folder


def show(*args):
    return cli.main(["show", *args])


def test_show_prints_the_message_to_read(backup, capsys):
    assert show(ACCOUNT, "m2") == 0
    out = capsys.readouterr().out
    assert "Subject:    Contract" in out and "The signed copy." in out
    assert "old work" in out and f"mailcellar restore {ACCOUNT} --id m2" in out
    assert "Hold:       case" in out


def test_json_has_search_s_fields_and_the_message(backup, capsys):
    assert show(ACCOUNT, "m1", "--format", "json") == 0
    got = json.loads(capsys.readouterr().out)
    assert got["account"] == ACCOUNT and got["id"] == "m1" and got["date"] == "2023-11-15"
    assert got["path"] == str(backup / "2023/11/15/m1.eml") and got["offloaded"] is None
    assert got["headers"]["Subject"] == "Invoice" and got["body"] == "Please find it attached."
    assert got["attachments"] == [
        {
            "index": 0,
            "filename": "invoice.pdf",
            "type": "application/pdf",
            "size": 25,
            "inline": False,
        }
    ]
    assert got["labels"] == ["INBOX"] and got["hold"] is None and got["truncated"] is False
    assert show(ACCOUNT, "m2", "--format", "json") == 0
    got = json.loads(capsys.readouterr().out)
    assert got["offloaded"] == {"rule": "old work", "batch": BATCH} and got["hold"] == "case"


def test_json_is_cut_by_default_and_text_is_not(backup, capsys):
    show(ACCOUNT, "m3", "--format", "json")
    got = json.loads(capsys.readouterr().out)
    assert len(got["body"]) == JSON_MAX_CHARS and got["truncated"]
    show(ACCOUNT, "m3", "--format", "json", "--max-chars", "0")
    assert not json.loads(capsys.readouterr().out)["truncated"]
    show(ACCOUNT, "m3")
    assert "[cut at" not in capsys.readouterr().out
    show(ACCOUNT, "m3", "--max-chars", "10")
    assert "[cut at 10 characters" in capsys.readouterr().out


def test_part_writes_one_attachment_owner_only(backup, tmp_path, capsys):
    dest = tmp_path / "invoice.pdf"
    assert show(ACCOUNT, "m1", "--part", "0", "--to", str(dest)) == 0
    assert dest.read_bytes() == PDF and dest.stat().st_mode & 0o777 == 0o600
    assert "Wrote attachment 0 (25 bytes)" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="already exists"):
        show(ACCOUNT, "m1", "--part", "0", "--to", str(dest))
    with pytest.raises(SystemExit, match="has no attachment 1"):
        show(ACCOUNT, "m1", "--part", "1", "--to", str(tmp_path / "other"))
    with pytest.raises(SystemExit, match="inside the backup"):
        show(ACCOUNT, "m1", "--part", "0", "--to", str(backup / "x.pdf"))
    with pytest.raises(SystemExit, match="2"):  # argparse: --part without --to
        show(ACCOUNT, "m1", "--part", "0")


def test_an_id_the_backup_has_no_file_for_says_why(backup):
    with pytest.raises(SystemExit, match="no message nope in .*mailcellar search finds IDs"):
        show(ACCOUNT, "nope")
    (backup / "2023/11/15/m1.eml").unlink()
    with pytest.raises(SystemExit, match=f"m1's file is missing .*mailcellar verify {ACCOUNT}"):
        show(ACCOUNT, "m1")
    con = sqlite3.connect(sidecar.meta_path(backup))
    con.execute(
        "INSERT INTO forgotten (gmail_id, batch, rule, run, forgotten_ms) VALUES (?, ?, ?, ?, ?)",
        ("gone", BATCH, "old work", "run", T0),
    )
    con.commit()
    con.close()
    with pytest.raises(SystemExit, match="gone was forgotten from .* on 2023-11-15"):
        show(ACCOUNT, "gone")


def test_the_account_is_required_and_must_match_one_backup(backup, capsys):
    with pytest.raises(SystemExit):
        show("m1")
    with pytest.raises(SystemExit, match="matches 0 of the backups"):
        show("nobody@example.org", "m1")


def test_show_writes_nothing_to_the_backup(backup, capsys):
    before = {p: p.stat().st_mtime_ns for p in backup.rglob("*") if p.is_file()}
    show(ACCOUNT, "m1", "--format", "json")
    assert {p: p.stat().st_mtime_ns for p in backup.rglob("*") if p.is_file()} == before


def test_the_view_reaches_no_gmail_or_token_code():
    code = (
        "import sys, mailcellar.show.view; "
        "print(sorted(m for m in sys.modules if m.startswith(('mailcellar.gmailapi', "
        "'mailcellar.imap', 'google'))))"
    )
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
    assert out.stdout.strip() == "[]"

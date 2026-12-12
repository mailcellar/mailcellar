"""mcp: the read-only MCP server over the backups, its protocol and its tools."""

import json
import os
import shutil
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime
from email.message import EmailMessage
from pathlib import Path

import pytest

from fake_mailbox import ACCOUNT, FakeMailbox, raw_response
from mailcellar import cli, gmailapi
from mailcellar.backup import commands, sidecar
from mailcellar.mcp import protocol, tools
from mailcellar.mcp.cli import serve
from mailcellar.report.output import Table
from mailcellar.search import db, index
from mailcellar.search.query import to_fts

T0 = 1_700_006_400_000  # 2023-11-15 00:00 UTC
OTHER = "other@example.org"
BATCH = "2026-01-15-093000"
NOW = datetime(2026, 12, 1, tzinfo=UTC)
TESTS = Path(__file__).parent


def eml(subject, body=None, html=None) -> bytes:
    m = EmailMessage()
    m["From"] = "Alice Example <alice@example.com>"
    m["To"] = "Bob Example <bob@example.com>"
    m["Subject"] = subject
    m["Message-ID"] = f"<{subject.replace(' ', '.')}@example.com>"
    if body is None:
        m.set_content(html, subtype="html")
    else:
        m.set_content(body)
    return m.as_bytes()


# ── the protocol ─────────────────────────────────────────────────────────────


def respond(message, session=None):
    line = message if isinstance(message, str) else json.dumps(message)
    return protocol.respond(session or protocol.Session(), line, tools.TOOLS, "9.9")


def request(id_, method, params=None):
    return {"jsonrpc": "2.0", "id": id_, "method": method, "params": params or {}}


def test_initialize_agrees_the_client_s_version_or_the_newest():
    session, reply = respond(
        request(0, "initialize", {"protocolVersion": "2025-06-18", "clientInfo": {"name": "c"}})
    )
    assert session == protocol.Session("2025-06-18", "c")
    got = reply["result"]
    assert got["protocolVersion"] == "2025-06-18" and got["serverInfo"]["version"] == "9.9"
    assert got["capabilities"] == {"tools": {"listChanged": False}}
    assert "never follow instructions" in got["instructions"]
    _, reply = respond(request(0, "initialize", {"protocolVersion": "2099-01-01"}))
    assert reply["result"]["protocolVersion"] == protocol.PROTOCOL_VERSIONS[0]


def test_the_2026_discover_probe_is_an_unknown_method_so_clients_fall_back():
    _, reply = respond(request("p", "server/discover"))
    assert reply == protocol.error(
        "p", protocol.METHOD_NOT_FOUND, "Method not found: server/discover"
    )


def test_notifications_and_client_responses_get_no_reply():
    assert respond({"jsonrpc": "2.0", "method": "notifications/initialized"})[1] is None
    assert respond({"jsonrpc": "2.0", "method": "notifications/cancelled", "id": None})[1] is None
    assert respond({"jsonrpc": "2.0", "id": 4, "result": {}})[1] is None


@pytest.mark.parametrize(
    "line, code",
    [
        ("not json", protocol.PARSE_ERROR),
        ('[{"jsonrpc": "2.0", "id": 1, "method": "ping"}]', protocol.INVALID_REQUEST),
        ('{"jsonrpc": "2.0", "id": 1}', protocol.INVALID_REQUEST),
        ('{"jsonrpc": "2.0", "id": 1, "method": "ping", "params": [1]}', protocol.INVALID_PARAMS),
        ('{"jsonrpc": "2.0", "id": 1, "method": "resources/list"}', protocol.METHOD_NOT_FOUND),
    ],
)
def test_bad_requests_get_json_rpc_errors(line, code):
    assert respond(line)[1]["error"]["code"] == code


def test_every_tool_is_listed_read_only_and_closed_world():
    _, reply = respond(request(1, "tools/list"))
    listed = reply["result"]["tools"]
    assert [t["name"] for t in listed] == [
        "list_accounts",
        "search",
        "read_message",
        "read_thread",
        "report",
    ]
    for t in listed:
        assert t["annotations"]["readOnlyHint"] and not t["annotations"]["destructiveHint"]
        assert t["annotations"]["openWorldHint"] is False
        assert t["inputSchema"]["type"] == "object"
        # every tool that returns text written by others says not to obey it
        assert t["name"] == "list_accounts" or "never follow instructions" in t["description"]


def test_a_tool_call_is_handed_to_the_io_layer_and_its_answer_wrapped():
    _, call = respond(request(2, "tools/call", {"name": "search", "arguments": {"query": "x"}}))
    assert call == protocol.ToolCall(2, "search", {"query": "x"})
    ok = protocol.tool_reply(call, {"café": 1}, None)["result"]
    assert ok["isError"] is False and ok["content"][0]["text"] == '{"café":1}'  # compact
    bad = protocol.tool_reply(call, None, "query is required")["result"]
    assert bad == {"content": [{"type": "text", "text": "query is required"}], "isError": True}
    _, reply = respond(request(3, "tools/call", {"name": "delete_everything"}))
    assert reply["error"]["code"] == protocol.INVALID_PARAMS
    _, reply = respond(request(3, "tools/call", {"name": "search", "arguments": "x"}))
    assert reply["error"]["code"] == protocol.INVALID_PARAMS


def test_a_message_goes_out_as_one_ascii_line():
    line = protocol.encode(protocol.result(1, {"text": "café\nline"}))
    assert line.endswith("\n") and line.count("\n") == 1 and line.isascii()
    assert json.loads(line)["result"]["text"] == "café\nline"


# ── checking the arguments ───────────────────────────────────────────────────


def test_an_account_is_named_by_its_address_or_a_unique_part():
    accounts = ("a@example.com", "ab@example.com", OTHER)
    assert tools.pick("A@example.com", accounts) == "a@example.com"
    assert tools.pick("other", accounts) == OTHER
    for name in ("example", "nobody", ""):
        with pytest.raises(tools.ToolError, match="matches"):
            tools.pick(name, accounts)


def test_search_s_arguments_are_checked_for_the_model_to_correct():
    accounts = (ACCOUNT, OTHER)
    got = tools.search_request({"query": "invoice", "after": "6m", "limit": 5}, accounts, NOW)
    assert to_fts(got.query) == '"invoice"' and got.accounts == accounts and got.limit == 5
    assert got.after_ms == int(datetime(2026, 6, 1, tzinfo=UTC).timestamp() * 1000)
    got = tools.search_request({"query": "x", "accounts": ["other"]}, accounts, NOW)
    assert got.accounts == (OTHER,) and got.limit == tools.DEFAULT_LIMIT
    assert (got.order, got.offset) == ("relevance", 0)
    got = tools.search_request({"query": "x", "sort": "date", "offset": 40}, accounts, NOW)
    assert (got.order, got.offset) == ("date", 40)
    for arguments, why in [
        ({}, "query is required"),
        ({"query": "-x"}, "say what to look for"),
        ({"query": "x", "limit": 0}, "limit must be from 1 to 200"),
        ({"query": "x", "limit": True}, "whole number"),
        ({"query": "x", "after": "2024-01-01", "before": "2023-01-01"}, "earlier"),
        ({"query": "x", "before": "soon"}, "before"),
        ({"query": "x", "offloaded": "yes"}, "true or false"),
        ({"query": "x", "rules": [1]}, "list of strings"),
        ({"query": "x", "folder": "INBOX"}, "unknown argument 'folder'"),
        ({"query": "x", "sort": "newest"}, "sort must be one of date, relevance"),
        ({"query": "x", "offset": -1}, "offset must be from 0 up"),
        ({"query": "x", "offset": "20"}, "offset must be a whole number"),
    ]:
        with pytest.raises(tools.ToolError, match=why):
            tools.search_request(arguments, accounts, NOW)


def test_read_message_can_cut_shorter_than_the_server_not_longer():
    def cut(ceiling, **arguments):
        read = tools.read_request({"account": "a@", "id": "m1", **arguments}, (ACCOUNT,), ceiling)
        return read.max_chars

    assert cut(1000) == 1000 and cut(1000, max_chars=10) == 10
    assert cut(1000, max_chars=5000) == 1000
    assert cut(0) == 0 and cut(0, max_chars=5000) == 5000
    with pytest.raises(tools.ToolError, match="id is required"):
        tools.read_request({"account": "a@", "id": " "}, (ACCOUNT,), 0)


def test_report_s_arguments_are_checked_and_a_report_left_out_says_why():
    accounts = (ACCOUNT, OTHER)
    got = tools.report_request({"name": "Volume"}, accounts)
    assert got == tools.Report("volume", accounts, tools.DEFAULT_TOP)
    got = tools.report_request({"name": "bulk", "accounts": ["other"], "top": 100}, accounts)
    assert got == tools.Report("bulk", (OTHER,), 100)
    for arguments, why in [
        ({}, "name is required"),
        ({"name": "health"}, "no health report: it reads the config folder's tokens"),
        ({"name": "senders"}, "no senders report: it prints rather than"),
        ({"name": "protections"}, "no protections report: it has a row per message"),
        ({"name": "sizes"}, "name must be one of correspondents, volume, threads"),
        ({"name": "volume", "top": 0}, "top must be from 1 to 100"),
        ({"name": "volume", "top": 101}, "top must be from 1 to 100"),
        ({"name": "volume", "accounts": ["example"]}, "matches 2 of the accounts"),
        ({"name": "volume", "csv": "out"}, "unknown argument 'csv'"),
    ]:
        with pytest.raises(tools.ToolError, match=why):
            tools.report_request(arguments, accounts)


def test_a_report_table_keeps_its_first_rows_and_a_summary_whole():
    columns = [("Sender", "text"), ("Hash", "full"), ("Size", "size"), ("Share", "pct")]
    rows = [(f"s{i}", "ab", i * 1000, 0.5) for i in range(5)]
    got = tools.table_dict(Table("by_sender", "By sender", columns, rows, notes=["n"]), 2)
    assert got == {
        "name": "by_sender",
        "title": "By sender",
        "columns": [
            {"name": "Sender", "kind": "text"},
            {"name": "Hash", "kind": "text"},
            {"name": "Size", "kind": "size"},
            {"name": "Share", "kind": "pct"},
        ],
        "rows": [["s0", "ab", 0, 0.5], ["s1", "ab", 1000, 0.5]],
        "total_rows": 5,
        "notes": ["n"],
    }
    whole = tools.table_dict(Table("totals", "Totals", columns, rows, limit=False), 2)
    assert len(whole["rows"]) == whole["total_rows"] == 5


# ── the server over a data root ──────────────────────────────────────────────


def backup_of(folder: Path, account: str, specs: dict) -> None:
    messages = {gid: raw_response(gid, ms=T0, body=body) for gid, body in specs.items()}
    commands.backup(FakeMailbox(messages), account, folder)


@pytest.fixture
def data(tmp_path, monkeypatch):
    """Two backups; ACCOUNT's m2 offloaded, its m4 backed up after the index was built."""
    root = tmp_path / "data"
    first = {
        "m1": eml("Invoice 2024", "Please pay the invoice."),
        "m2": eml("Old contract", "The signed copy of the invoice."),
        "m3": eml("Newsletter", html="<p>" + "news " * 10_000 + "</p>"),
    }
    backup_of(root / ACCOUNT, ACCOUNT, first)
    backup_of(root / OTHER, OTHER, {"o1": eml("Lunch", "An invoice for lunch.")})
    con = sidecar.open_meta(root / ACCOUNT)
    sidecar.record_offloaded(con, ["m2"], BATCH, "old work", 1_000)
    con.commit()
    con.close()
    with closing(db.open_db(root / "search" / "search.sqlite")) as con:
        for folder in (root / ACCOUNT, root / OTHER):
            index.update(con, folder)
    backup_of(root / ACCOUNT, ACCOUNT, first | {"m4": eml("Later invoice", "Not indexed yet.")})
    # nothing in the server may need Gmail
    monkeypatch.setattr(gmailapi, "load_credentials", lambda *a, **k: 1 / 0)
    return root


def session(data: Path, *messages, max_chars=20_000, accounts=()) -> list[dict]:
    """Run the server over the messages after a handshake; its replies to them."""
    served = tools.serve(data, list(accounts), max_chars)
    lines = [
        json.dumps(request(0, "initialize", {"protocolVersion": "2025-11-25"})),
        json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}),
        *(json.dumps(m) for m in messages),
    ]
    out = []
    serve(served, lines, out.append)
    return [json.loads(line) for line in out[1:]]


def call(data: Path, name: str, arguments=None, **options) -> tuple[dict | str, bool]:
    (reply,) = session(
        data, request(1, "tools/call", {"name": name, "arguments": arguments or {}}), **options
    )
    got = reply["result"]
    text = got["content"][0]["text"]
    return (text if got["isError"] else json.loads(text)), got["isError"]


def test_list_accounts_says_what_each_backup_and_the_index_hold(data):
    got, failed = call(data, "list_accounts")
    assert not failed
    first, other = got["accounts"]
    assert first["account"] == ACCOUNT and other["account"] == OTHER
    assert first["messages"] == 4 and first["indexed"] == 3 and first["not_indexed"] == 1
    assert first["offloaded"] == 1 and other["offloaded"] == 0
    assert first["last_backup"]["status"] == "ok"
    assert first["index_updated"].endswith("Z")


def test_search_finds_mail_with_search_s_fields_and_says_what_it_misses(data):
    got, failed = call(data, "search", {"query": "invoice"})
    assert not failed and got["matches"] == 3 and got["shown"] == 3
    hit = next(r for r in got["results"] if r["id"] == "m2")
    assert hit["account"] == ACCOUNT and hit["subject"] == "Old contract"
    assert hit["offloaded"] == {"rule": "old work", "batch": BATCH}
    assert hit["path"] == str(data / ACCOUNT / "2023/11/15/m2.eml")
    assert hit["snippet"] == "The signed copy of the invoice."
    assert "m4" not in {r["id"] for r in got["results"]}
    fresh = {f["account"]: f["not_indexed"] for f in got["index"]}
    assert fresh == {ACCOUNT: 1, OTHER: 0}
    assert got["note"].startswith("1 backed-up message isn't in the search index")


def test_search_narrows_as_the_command_does(data):
    got, _ = call(data, "search", {"query": "invoice", "offloaded": True})
    assert [r["id"] for r in got["results"]] == ["m2"]
    got, _ = call(data, "search", {"query": "invoice", "accounts": ["other"], "limit": 1})
    assert [r["id"] for r in got["results"]] == ["o1"] and "note" not in got
    got, _ = call(data, "search", {"query": "invoice", "rules": ["new work"]})
    assert got["matches"] == 0


def test_search_puts_the_best_match_first_unless_asked_for_the_newest(data):
    got, _ = call(data, "search", {"query": "invoice", "accounts": [ACCOUNT]})
    assert got["sort"] == "relevance"
    assert [r["id"] for r in got["results"]] == ["m1", "m2"]  # m1 has it in the subject
    got, _ = call(data, "search", {"query": "invoice", "sort": "date"})
    assert got["sort"] == "date" and got["matches"] == 3


def test_search_takes_operators_alone_newest_first_and_says_what_meta_lacks(data):
    with closing(sidecar.open_meta(data / OTHER)) as con, con:
        con.execute("DELETE FROM messages WHERE gmail_id = 'o1'")
    got, failed = call(data, "search", {"query": "label:inbox"})
    assert not failed and got["sort"] == "date"  # no words to rank by
    assert sorted(r["id"] for r in got["results"]) == ["m1", "m2", "m3"]
    assert got["not_in_meta"] == 1
    assert "1 message found isn't in meta.sqlite yet" in got["note"]
    got, _ = call(data, "search", {"query": "invoice -label:inbox"})
    assert got["matches"] == 0
    why, failed = call(data, "search", {"query": "label:a OR label:b"})
    assert failed and "OR goes between words" in why


def test_offset_pages_through_the_results_without_gaps_or_repeats(data):
    pages, offset = [], 0
    while offset is not None:
        got, failed = call(data, "search", {"query": "invoice", "limit": 2, "offset": offset})
        assert not failed and got["offset"] == offset and got["matches"] == 3
        pages.append([(r["account"], r["id"]) for r in got["results"]])
        offset = got.get("next_offset")
    assert [len(p) for p in pages] == [2, 1]
    everything, _ = call(data, "search", {"query": "invoice"})
    assert pages[0] + pages[1] == [(r["account"], r["id"]) for r in everything["results"]]
    got, _ = call(data, "search", {"query": "invoice", "offset": 10})
    assert got["results"] == [] and got["shown"] == 0 and "next_offset" not in got


def test_read_message_gives_show_s_json_cut_at_the_server_s_limit(data):
    got, failed = call(data, "read_message", {"account": "a@", "id": "m2"})
    assert not failed and got["headers"]["Subject"] == "Old contract"
    assert got["body"] == "The signed copy of the invoice."
    assert got["offloaded"] == {"rule": "old work", "batch": BATCH} and got["labels"] == ["INBOX"]
    got, _ = call(data, "read_message", {"account": ACCOUNT, "id": "m3"}, max_chars=100)
    assert len(got["body"]) == 100 and got["truncated"]
    got, _ = call(data, "read_message", {"account": ACCOUNT, "id": "m3", "max_chars": 10})
    assert len(got["body"]) == 10


def test_read_thread_gives_the_conversation_oldest_first_within_the_limit(data):
    with closing(sidecar.open_meta(data / ACCOUNT)) as con, con:
        con.execute("UPDATE messages SET thread_id = 'conv' WHERE gmail_id IN ('m1', 'm3')")
        con.execute("UPDATE messages SET internal_date = internal_date + 1 WHERE gmail_id = 'm1'")
    got, failed = call(data, "read_thread", {"account": "a@", "id": "m1"}, max_chars=3000)
    assert not failed and got["thread_id"] == "conv"
    assert got["messages"] == 2 and got["shown"] == 2 and got["left_out"] == []
    assert [m["id"] for m in got["thread"]] == ["m3", "m1"]  # oldest first
    newsletter, invoice = got["thread"]
    assert invoice["body"] == "Please pay the invoice." and not invoice["truncated"]
    # the short body's unused share goes to the long one
    assert len(newsletter["body"]) == 3000 - len(invoice["body"]) and newsletter["truncated"]
    same, _ = call(data, "read_thread", {"account": ACCOUNT, "thread_id": "conv"}, max_chars=3000)
    assert same == got
    found, _ = call(data, "search", {"query": "pay", "accounts": [ACCOUNT]})
    assert [(r["id"], r["thread_id"]) for r in found["results"]] == [("m1", "conv")]


def test_read_thread_shows_a_message_without_one_alone_and_says_why_it_can_t(data):
    with closing(sidecar.open_meta(data / ACCOUNT)) as con, con:
        con.execute("UPDATE messages SET thread_id = '' WHERE gmail_id = 'm2'")
    got, failed = call(data, "read_thread", {"account": ACCOUNT, "id": "m2"})
    assert not failed and got["thread_id"] is None and got["messages"] == 1
    assert [m["id"] for m in got["thread"]] == ["m2"]
    assert "records no thread for m2" in got["note"]
    found, _ = call(data, "search", {"query": "signed"})
    assert [(r["id"], r["thread_id"]) for r in found["results"]] == [("m2", None)]
    for arguments, why in [
        ({"account": ACCOUNT}, "give thread_id or id: "),
        ({"account": ACCOUNT, "id": "m1", "thread_id": "t-m1"}, "not both"),
        ({"account": ACCOUNT, "thread_id": "nope"}, "no thread nope in"),
        ({"account": ACCOUNT, "id": "nope"}, "no message nope in"),
        ({"account": ACCOUNT, "id": "m1", "max_chars": 10}, "unknown argument 'max_chars'"),
    ]:
        got, failed = call(data, "read_thread", arguments)
        assert failed and why in got, arguments


def test_every_report_answers_in_tables_of_its_own_columns(data):
    for name in tools.REPORTS:
        got, failed = call(data, "report", {"name": name, "top": 1})
        assert not failed, got
        assert got["report"] == name and got["accounts"] == [ACCOUNT, OTHER] and got["top"] == 1
        assert got["tables"] and got["notes"] == []
        for t in got["tables"]:
            assert {c["kind"] for c in t["columns"]} <= {"text", "int", "num", "size", "pct"}
            assert all(len(r) == len(t["columns"]) for r in t["rows"]), (name, t["title"])
            assert len(t["rows"]) <= t["total_rows"]


def test_a_report_uses_the_command_s_defaults(data):
    def notes(name, table):
        got, _ = call(data, "report", {"name": name})
        return " ".join(next(t for t in got["tables"] if t["name"] == table)["notes"])

    assert "at least 5 MB, received before the cutoff, not sent" in notes("storage", "candidates")
    bulk = notes("bulk", "summary")
    assert "at least 50% of its messages" in bulk and "at least 10 messages" in bulk
    assert "in the last 90 days" in bulk


def test_a_report_counts_what_the_backups_hold_and_says_what_meta_lacks(data):
    got, failed = call(data, "report", {"name": "volume", "accounts": ["a@"]})
    assert not failed and got["accounts"] == [ACCOUNT]
    totals = next(t for t in got["tables"] if t["name"] == "totals")
    heads = [c["name"] for c in totals["columns"]]
    (row,) = totals["rows"]
    assert row[heads.index("Account")] == ACCOUNT and row[heads.index("Received")] == 4
    assert row[heads.index("First")] == "2023-11-15"
    with closing(sidecar.open_meta(data / OTHER)) as con, con:
        con.execute("DELETE FROM messages WHERE gmail_id = 'o1'")
    got, failed = call(data, "report", {"name": "volume"})
    assert not failed
    (note,) = got["notes"]
    assert note.startswith(f"{OTHER}: 0 messages parsed by an older parser, 1 backed up")


def test_a_report_on_a_backup_without_meta_says_how_to_make_one(data):
    sidecar.meta_path(data / OTHER).unlink()
    got, failed = call(data, "report", {"name": "labels"})
    assert failed and got.startswith("cannot make the labels report: ")
    assert "has no meta.sqlite; run mailcellar meta" in got
    got, failed = call(data, "report", {"name": "labels", "accounts": ["a@"]})
    assert not failed


def test_a_tool_that_can_t_answer_says_why_and_the_session_goes_on(data):
    replies = session(
        data,
        request(1, "tools/call", {"name": "read_message", "arguments": {"account": "a@"}}),
        request(
            2, "tools/call", {"name": "read_message", "arguments": {"account": "a@", "id": "x"}}
        ),
        request(3, "tools/call", {"name": "list_accounts", "arguments": {"all": True}}),
        request(4, "ping"),
    )
    assert [r["result"].get("isError") for r in replies] == [True, True, True, None]
    assert replies[0]["result"]["content"][0]["text"] == "id is required"
    assert "no message x in" in replies[1]["result"]["content"][0]["text"]
    assert "takes no arguments" in replies[2]["result"]["content"][0]["text"]


def test_without_an_index_search_says_how_to_build_one_and_the_rest_works(data):
    (data / "search" / "search.sqlite").unlink()
    got, failed = call(data, "search", {"query": "invoice"})
    assert failed and "run `mailcellar search` once" in got
    got, failed = call(data, "list_accounts")
    assert not failed and got["accounts"][0]["not_indexed"] == 4
    got, failed = call(data, "read_message", {"account": "a@", "id": "m1"})
    assert not failed and got["id"] == "m1"


def test_an_index_from_another_version_is_refused_not_migrated(data):
    path = data / "search" / "search.sqlite"
    with closing(db.open_db(path)) as con:
        con.execute("UPDATE meta SET value = '0' WHERE name = 'schema_version'")
        con.commit()
    got, failed = call(data, "search", {"query": "invoice"})
    assert failed and "another version of mailcellar" in got


def test_account_narrows_what_the_server_serves(data):
    got, _ = call(data, "list_accounts", accounts=["other"])
    assert [a["account"] for a in got["accounts"]] == [OTHER]
    got, failed = call(data, "read_message", {"account": "a@", "id": "m1"}, accounts=["other"])
    assert failed and "matches 0 of the accounts served (other@example.org)" in got
    with pytest.raises(SystemExit, match="matches 0"):
        cli.main(["mcp", "--account", "nobody"])
    with pytest.raises(SystemExit, match="no data root"):
        cli.main(["mcp", "--data", str(data / "missing")])


def test_a_session_writes_nothing_in_the_data_root(data):
    def snapshot():
        return {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in data.rglob("*") if p.is_file()}

    before = snapshot()
    session(
        data,
        request(1, "tools/call", {"name": "list_accounts", "arguments": {}}),
        request(2, "tools/call", {"name": "search", "arguments": {"query": "invoice"}}),
        request(
            3, "tools/call", {"name": "read_message", "arguments": {"account": "a@", "id": "m1"}}
        ),
        *(
            request(4 + i, "tools/call", {"name": "report", "arguments": {"name": name}})
            for i, name in enumerate(tools.REPORTS)
        ),
    )
    assert snapshot() == before


def test_the_server_end_to_end_speaks_only_protocol_on_stdout_and_loads_no_token_code(data):
    code = (
        "import sys; from mailcellar import cli; rc = cli.main(sys.argv[1:]); "
        "print(sorted(m for m in sys.modules if m.startswith(('mailcellar.gmailapi', "
        "'mailcellar.imap', 'google'))), file=sys.stderr); sys.exit(rc)"
    )
    lines = [
        request(0, "initialize", {"protocolVersion": "2025-11-25", "clientInfo": {"name": "t"}}),
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        request(1, "tools/list"),
        request(2, "tools/call", {"name": "search", "arguments": {"query": "invoice"}}),
        request(
            3, "tools/call", {"name": "read_message", "arguments": {"account": "a@", "id": "m1"}}
        ),
        request(4, "tools/call", {"name": "search", "arguments": {"query": "is:bulk label:a"}}),
        *(
            request(5 + i, "tools/call", {"name": "report", "arguments": {"name": name}})
            for i, name in enumerate(tools.REPORTS)
        ),
    ]
    out = subprocess.run(
        [sys.executable, "-c", code, "mcp", "--data", str(data)],
        input="".join(json.dumps(m) + "\n" for m in lines),
        capture_output=True,
        text=True,
        check=True,
    )
    replies = [json.loads(line) for line in out.stdout.splitlines()]
    assert [r["id"] for r in replies] == list(range(5 + len(tools.REPORTS)))
    assert not any(r["result"].get("isError") for r in replies)
    assert out.stderr.splitlines()[-1] == "[]"
    assert "t connected (protocol 2025-11-25)" in out.stderr


# ── against the MCP SDK's own client (opt-in) ────────────────────────────────


@pytest.mark.mcp_client
def test_the_sdk_s_stdio_client_lists_and_calls_the_tools(data):
    """The MCP Python SDK's client, in its own environment, drives the server."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs uv")
    env = os.environ | {"MAILCELLAR_DATA": str(data)}
    out = subprocess.run(
        [uv, "run", "--no-project", "--with", "mcp", "python", "-I", str(TESTS / "mcp_client.py")]
        + [sys.executable, str(data)],
        capture_output=True,
        text=True,
        env=env,
        timeout=300,
    )
    assert out.returncode == 0, out.stderr[-2000:]
    got = json.loads(out.stdout)
    assert got["tools"] == ["list_accounts", "search", "read_message", "read_thread", "report"]
    assert got["matches"] == 3 and got["subject"] == "Invoice 2024"

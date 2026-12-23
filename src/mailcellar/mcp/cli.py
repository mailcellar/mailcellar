"""
Command line for mailcellar mcp: a Model Context Protocol server over the
backups, on stdio, for an AI client such as Claude Code or Claude Desktop
to start. Its tools list the accounts, search the mail (offloaded mail
included), read one message or thread, and give mailcellar's reports. It
only reads: no tool changes, sends or deletes anything, it never updates
the search index, and it reaches no mailbox and no token.

stdout carries the protocol; diagnostics go to stderr, which the client
keeps in its log.
"""

import argparse
import logging
import sys
import time

import mailcellar
from mailcellar.mcp import protocol, tools
from mailcellar.paths import data_root, expand_home
from mailcellar.show.view import JSON_MAX_CHARS

logger = logging.getLogger(__name__)


def serve(served: tools.Served, lines, write) -> None:
    """Answer the client's lines until stdin closes: protocol decides, tools read."""
    version = mailcellar.version()
    session = protocol.Session()
    for raw in lines:
        line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else raw.strip()
        if not line:
            continue
        before = session
        session, reply = protocol.respond(session, line, tools.TOOLS, version)
        if session.protocol_version != before.protocol_version:
            logger.info(
                f"mailcellar mcp: {session.client or 'a client'} connected "
                f"(protocol {session.protocol_version})"
            )
        if isinstance(reply, protocol.ToolCall):
            value = problem = None
            try:
                value = tools.run(served, reply.name, reply.arguments, int(time.time() * 1000))
            except tools.ToolError as exc:
                problem = str(exc)
            except Exception as exc:  # one failed call mustn't end the session
                logger.exception(f"mailcellar mcp: {reply.name} failed")
                problem = f"{reply.name} failed: {exc}"
            reply = protocol.tool_reply(reply, value, problem)
        if reply is not None:
            write(protocol.encode(reply))


def main(argv=None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(
        prog=prog or "mailcellar mcp",
        description="Serve the backups to an AI client over the Model Context Protocol (stdio): "
        "tools to list the accounts, search the mail, offloaded mail included, read one "
        "message or thread, and give the reports. Read-only: it changes nothing, never "
        "updates the search index, and reaches no mailbox and no token. The client starts "
        "it; it isn't run by hand.",
    )
    p.add_argument(
        "--data",
        metavar="DIR",
        help="The data root (default: $MAILCELLAR_DATA, else data_dir in settings.toml, "
        "else ~/mailcellar)",
    )
    p.add_argument(
        "--account",
        action="append",
        default=[],
        metavar="ACCOUNT",
        help="Serve only this backup: an address or a unique part of one (repeatable; "
        "default: all)",
    )
    p.add_argument(
        "--max-chars",
        type=int,
        default=JSON_MAX_CHARS,
        metavar="N",
        help=f"Cut a message's body at N characters, and let no call ask for more; a thread's "
        f"bodies share the N; 0 for no cut (default {JSON_MAX_CHARS:,})",
    )
    args = p.parse_args(argv)
    if args.max_chars < 0:
        p.error("--max-chars must be 0 or more")
    try:
        data = expand_home(args.data, "--data") if args.data else data_root()
    except ValueError as exc:  # a bad settings.toml or --data
        sys.exit(f"error: {exc}")
    if not data.is_dir():
        sys.exit(f"error: no data root at {data}")
    try:
        served = tools.serve(data, args.account, args.max_chars)
    except tools.ToolError as exc:
        sys.exit(f"error: {exc}")
    if not served.backups:
        sys.exit(f"error: no backups found in {data}")
    logger.info(
        f"mailcellar mcp: serving {len(served.backups)} "
        f"{'backup' if len(served.backups) == 1 else 'backups'} from {data}"
    )

    def write(text: str) -> None:
        sys.stdout.write(text)
        sys.stdout.flush()

    serve(served, sys.stdin.buffer, write)
    return 0

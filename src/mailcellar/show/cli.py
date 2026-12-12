"""
Command line for mailcellar show: one backed-up message to read, offloaded
mail included: its headers decoded, its text body (HTML as text), its
attachments listed, and what the backup records about it; with --thread,
every message in its thread (show/thread.py). Read-only towards
the backups and the mailboxes; --part copies one attachment out, as export
copies mail.
"""

import argparse
import os
import sys
import time
from pathlib import Path

from mailcellar.backup.gyb import backup_account
from mailcellar.report.cli import resolve_folders
from mailcellar.report.db import AnalyticsError
from mailcellar.restore.export import inside
from mailcellar.show import thread
from mailcellar.show.view import (
    JSON_MAX_CHARS,
    NotFound,
    load,
    part_content,
    render_json,
    render_text,
    view,
)


def write_part(dest: Path, content: bytes) -> None:
    """A new file, owner-only (mode 600): mail is personal. FileExistsError if it is there."""
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(content)


def main(argv=None, prog: str | None = None) -> int:
    p = argparse.ArgumentParser(
        prog=prog or "mailcellar show",
        description="Print one backed-up message to read, offloaded mail included: its headers, "
        "its text body (HTML as text) and its attachments listed, with its labels, offload and "
        "hold; or, with --thread, every message in its thread. Nothing remote is fetched. The "
        "account and ID are those search prints.",
    )
    p.add_argument("account", metavar="ACCOUNT", help="The backup: address or unique part of one")
    p.add_argument("id", metavar="ID", help="The message's ID in the backup, as search prints it")
    p.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="text to read (default), or json, one object, for scripts and agents",
    )
    p.add_argument(
        "--max-chars",
        type=int,
        metavar="N",
        help=f"Cut the body at N characters; 0 for no cut (default: none for text, "
        f"{JSON_MAX_CHARS:,} for json). With --thread, the bodies share the N",
    )
    p.add_argument(
        "--thread",
        action="store_true",
        help="Print the message's whole thread, oldest first, as meta.sqlite records it",
    )
    p.add_argument(
        "--part",
        type=int,
        metavar="N",
        help="Write attachment N (as the list numbers them) to the file --to names, decoded",
    )
    p.add_argument("--to", metavar="FILE", help="With --part: the new file to write")
    args = p.parse_args(argv)
    if (args.part is None) != (args.to is None):
        p.error("--part and --to go together")
    if args.max_chars is not None and args.max_chars < 0:
        p.error("--max-chars must be 0 or more")
    if not args.id.strip():
        p.error("ID is required: the message's ID in the backup, as search prints it")
    if args.thread and args.part is not None:
        p.error("--part reads one message's attachment: leave out --thread")
    try:
        (folder,) = resolve_folders([args.account])
    except AnalyticsError as exc:
        sys.exit(f"error: {exc}")
    account = backup_account(folder)
    max_chars = args.max_chars
    if max_chars is None:
        max_chars = JSON_MAX_CHARS if args.format == "json" else 0
    now_ms = int(time.time() * 1000)
    if args.thread:
        try:
            found = thread.read(
                folder, account, thread.members(folder, account, args.id), max_chars, now_ms
            )
        except NotFound as exc:
            sys.exit(f"error: {exc}")
        print(thread.render_json(found) if args.format == "json" else thread.render_text(found))
        return 0
    try:
        stored = load(folder, account, args.id, now_ms)
    except NotFound as exc:
        sys.exit(f"error: {exc}")

    if args.part is not None:
        dest = Path(args.to)
        if inside(dest, folder):
            sys.exit(f"error: {dest} is inside the backup; write it somewhere else")
        if not dest.parent.is_dir():
            sys.exit(f"error: the folder {dest.parent} does not exist")
        content = part_content(stored.raw, args.part)
        if content is None:
            sys.exit(f"error: {args.id} has no attachment {args.part}; show lists them")
        try:
            write_part(dest, content)
        except FileExistsError:
            sys.exit(f"error: {dest} already exists; choose another name, or remove it first")
        print(f"Wrote attachment {args.part} ({len(content):,} bytes) to {dest}")
        return 0

    shown = view(stored, max_chars)
    print(render_json(shown) if args.format == "json" else render_text(shown))
    return 0

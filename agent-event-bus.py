#!/usr/bin/env python3
"""
Agent Event Bus
===============
A dead-simple internal notification bus for a box running several
bots/agents: any process posts a typed event to a shared JSONL queue,
and consumers read the pending list and mark events published/handled.

No broker, no daemon, no dependencies — just an append-only file.

Queue location, in priority order:
  1. --file PATH
  2. AGENT_EVENT_BUS_FILE environment variable
  3. ~/.agent-event-bus/events.jsonl

Event shape (one JSON object per line):

    {"id": "a1b2c3d4e5f6", "timestamp": "2026-01-01T00:00:00+00:00",
     "type": "earnings", "title": "...", "body": "...",
     "meta": {}, "published": false}

Usage:
    python3 agent-event-bus.py post --type bounty --title "Found X" --body "..."
    python3 agent-event-bus.py post --type earnings --title "Payout" --meta '{"amount": 150}'
    python3 agent-event-bus.py pending [--json]
    python3 agent-event-bus.py mark --id a1b2c3d4e5f6
    python3 agent-event-bus.py mark --type bounty --title "Found X"
"""

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

# Documented starter set. Any string is accepted — these are the types
# the original multi-bot setup used, kept as conventions, not a schema.
STARTER_TYPES = ("bounty", "earnings", "daemon", "alert", "general")


def queue_path(cli_file=None):
    """Resolve the queue file path: CLI > env > default."""
    if cli_file:
        return Path(cli_file).expanduser()
    env = os.environ.get("AGENT_EVENT_BUS_FILE")
    if env:
        return Path(env).expanduser()
    return Path("~/.agent-event-bus/events.jsonl").expanduser()


def _read_entries(path):
    """All parseable entries in the queue; malformed lines are skipped."""
    if not Path(path).exists():
        return []
    entries = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            entries.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return entries


def post_event(n_type, title, body="", meta=None, path=None):
    """Append one event to the queue and return it."""
    path = Path(path) if path else queue_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "id": uuid.uuid4().hex[:12],
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "type": n_type,
        "title": title,
        "body": body,
        "meta": meta or {},
        "published": False,
    }
    with open(path, "a") as f:
        f.write(json.dumps(entry) + "\n")
    return entry


def get_pending(path=None):
    """All events not yet marked published, oldest first."""
    path = Path(path) if path else queue_path()
    return [e for e in _read_entries(path) if not e.get("published")]


def mark_published(path=None, event_id=None, n_type=None, title=None):
    """Mark matching pending events as published. Matches by event_id
    when given, otherwise by (type, title). Returns the count marked."""
    if event_id is None and (n_type is None or title is None):
        raise ValueError("mark by event_id, or by both n_type and title")
    path = Path(path) if path else queue_path()
    if not path.exists():
        return 0
    entries = _read_entries(path)
    marked = 0
    for e in entries:
        if e.get("published"):
            continue
        if event_id is not None:
            match = e.get("id") == event_id
        else:
            match = e.get("type") == n_type and e.get("title") == title
        if match:
            e["published"] = True
            marked += 1
    if marked:
        with open(path, "w") as f:
            for e in entries:
                f.write(json.dumps(e) + "\n")
    return marked


def main(argv=None):
    ap = argparse.ArgumentParser(description="Internal event bus for "
                                             "multi-bot boxes (JSONL queue).")
    ap.add_argument("--file", default=None, help="queue file path")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_post = sub.add_parser("post", help="post an event")
    p_post.add_argument("--type", default="general")
    p_post.add_argument("--title", required=True)
    p_post.add_argument("--body", default="")
    p_post.add_argument("--meta", default=None,
                        help="JSON object string, e.g. '{\"amount\": 150}'")

    p_pend = sub.add_parser("pending", help="list pending events")
    p_pend.add_argument("--json", action="store_true")

    p_mark = sub.add_parser("mark", help="mark event(s) published")
    p_mark.add_argument("--id", default=None)
    p_mark.add_argument("--type", default=None)
    p_mark.add_argument("--title", default=None)

    args = ap.parse_args(argv)
    path = queue_path(args.file)

    if args.cmd == "post":
        meta = {}
        if args.meta:
            try:
                meta = json.loads(args.meta)
            except json.JSONDecodeError as e:
                print(f"--meta is not valid JSON: {e}", file=sys.stderr)
                return 2
            if not isinstance(meta, dict):
                print("--meta must be a JSON object", file=sys.stderr)
                return 2
        entry = post_event(args.type, args.title, args.body, meta, path)
        print(f"[EVENT] {entry['type']}: {entry['title'][:60]} "
              f"(id {entry['id']})")
        return 0

    if args.cmd == "pending":
        pending = get_pending(path)
        if args.json:
            print(json.dumps(pending, indent=2))
        else:
            for e in pending:
                print(f"{e.get('id')}  {e.get('type')}  {e.get('title')}")
            if not pending:
                print("No pending events.")
        return 0

    if args.cmd == "mark":
        try:
            n = mark_published(path, event_id=args.id,
                               n_type=args.type, title=args.title)
        except ValueError as e:
            print(str(e), file=sys.stderr)
            return 2
        print(f"Marked {n} event(s) published.")
        return 0 if n else 1

    return 2


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Offline self-tests for agent-event-bus.py: the full
post -> pending -> mark lifecycle against a temp queue file."""
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).parent
spec = importlib.util.spec_from_file_location("bus",
                                              HERE / "agent-event-bus.py")
b = importlib.util.module_from_spec(spec)
spec.loader.exec_module(b)

FAILURES = []


def check(name, cond):
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILURES.append(name)


with tempfile.TemporaryDirectory() as td:
    q = Path(td) / "events.jsonl"

    check("missing queue -> no pending", b.get_pending(q) == [])
    check("mark on missing queue -> 0", b.mark_published(q, event_id="x") == 0)

    e1 = b.post_event("bounty", "Found a thing", "details", {"id": 7}, q)
    e2 = b.post_event("earnings", "Payout landed", "", {"amount": 150}, q)
    e3 = b.post_event("bounty", "Found a thing", "duplicate title", {}, q)

    check("post returns id + unpublished",
          e1["id"] and e1["published"] is False)
    check("meta round-trips", e2["meta"] == {"amount": 150})

    pending = b.get_pending(q)
    check("3 pending after 3 posts", len(pending) == 3)
    check("pending is oldest-first",
          [p["id"] for p in pending] == [e1["id"], e2["id"], e3["id"]])

    n = b.mark_published(q, event_id=e2["id"])
    check("mark by id marks 1", n == 1)
    check("2 pending after id mark", len(b.get_pending(q)) == 2)
    check("re-mark same id is a no-op", b.mark_published(q, event_id=e2["id"]) == 0)

    # type+title marks every pending match (both 'Found a thing' posts)
    n = b.mark_published(q, n_type="bounty", title="Found a thing")
    check("mark by type+title marks both matches", n == 2)
    check("queue drained", b.get_pending(q) == [])

    try:
        b.mark_published(q)
        check("mark with no selector raises", False)
    except ValueError:
        check("mark with no selector raises", True)

    # malformed lines are skipped, not fatal
    with open(q, "a") as f:
        f.write("this is not json\n")
    b.post_event("daemon", "restarted", "", {}, q)
    pend = b.get_pending(q)
    check("malformed line skipped", len(pend) == 1
          and pend[0]["type"] == "daemon")

    # queue path resolution: env beats default, CLI beats env
    os.environ["AGENT_EVENT_BUS_FILE"] = str(q)
    check("env queue path honoured", b.queue_path() == q)
    check("CLI queue path beats env",
          b.queue_path("/tmp/elsewhere.jsonl") == Path("/tmp/elsewhere.jsonl"))
    del os.environ["AGENT_EVENT_BUS_FILE"]

    # CLI end-to-end (post/pending/mark return codes)
    q2 = Path(td) / "cli.jsonl"
    rc = b.main(["--file", str(q2), "post", "--type", "alert",
                 "--title", "CLI event", "--meta", '{"n": 1}'])
    check("CLI post rc 0", rc == 0)
    rc = b.main(["--file", str(q2), "pending"])
    check("CLI pending rc 0", rc == 0)
    entries = b._read_entries(q2)
    rc = b.main(["--file", str(q2), "mark", "--id", entries[0]["id"]])
    check("CLI mark rc 0", rc == 0)
    rc = b.main(["--file", str(q2), "mark", "--id", "does-not-exist"])
    check("CLI mark unknown id rc 1", rc == 1)
    rc = b.main(["--file", str(q2), "post", "--title", "x",
                 "--meta", "not json"])
    check("CLI bad meta rc 2", rc == 2)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURES: {FAILURES}")
    sys.exit(1)
print("All tests passed.")

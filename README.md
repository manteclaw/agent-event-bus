# agent-event-bus

A dead-simple internal notification bus for a box running several
bots/agents: any process posts a typed event to a shared JSONL queue,
and consumers read the pending list and mark events published/handled.
No broker, no daemon, no dependencies — just an append-only file.

Multi-agent boxes usually glue their processes together with ad-hoc
log files and cron greps. This is the piece those setups assume but
rarely write down: one queue file, one event schema, a
post/pending/mark contract any language can speak.

## Event schema

One JSON object per line:

```json
{"id": "a1b2c3d4e5f6", "timestamp": "2026-01-01T00:00:00+00:00",
 "type": "earnings", "title": "Payout landed", "body": "...",
 "meta": {"amount": 150}, "published": false}
```

- `type` — any string. Starter conventions: `bounty`, `earnings`,
  `daemon`, `alert`, `general`.
- `title` / `body` — the human-readable summary and detail.
- `meta` — free-form object for structured extras (amounts, ids…).
- `published` — the consumer-side handled flag. Producers always post
  with `false`; consumers flip it via `mark`.

## Quick start

```bash
python3 agent-event-bus.py post --type bounty --title "Found a thing" --body "details"
python3 agent-event-bus.py post --type earnings --title "Payout" --meta '{"amount": 150}'
python3 agent-event-bus.py pending            # oldest first
python3 agent-event-bus.py pending --json     # machine-readable
python3 agent-event-bus.py mark --id a1b2c3d4e5f6
python3 agent-event-bus.py mark --type bounty --title "Found a thing"
python3 test_agent_event_bus.py               # offline self-tests
```

`mark` by `--id` handles exactly one event; `mark` by `--type` +
`--title` handles every pending match (useful when a producer posts
the same title repeatedly). Marking exits `1` when nothing matched,
so scripts can tell.

## Queue location

First hit wins: `--file PATH`, then the `AGENT_EVENT_BUS_FILE`
environment variable, then `~/.agent-event-bus/events.jsonl`.

## Producer/consumer contract

- Producers only ever append. Any process, any language: open the
  file in append mode, write one JSON line.
- Consumers read `pending`, do their work (publish, forward, file),
  then `mark`. Mark rewrites the file with the flag flipped.
- Malformed lines are skipped on read, never fatal.

## Limits — read this before scaling it

- **Single machine, file-based.** This is the 80% solution for
  one-box setups, not a Kafka replacement.
- No locking beyond append semantics: two consumers marking at the
  same instant can race the rewrite. Run one consumer per queue, or
  accept the tiny race on a personal box.
- The queue grows until you rotate it; marked events stay in the
  file as history (that history is a feature — it's your audit log —
  until it isn't; truncate old published lines whenever you like).

## Where it fits

This is the *internal* hand-off layer between processes on the same
box. Outward dispatch (Telegram/Discord/email) and alert-worthiness
decisions are separate problems, solved by separate tools.

## License

MIT — see `LICENSE`.

---
<!-- manteclaw-funnel -->
**More from Manteclaw:** free MCP server with 100 tools (no API key) — add `https://manteclaw-mcp-lite.fly.dev/mcp` to your MCP client. Paid per-call x402 APIs (signed receipts, five chains): https://manteclaw-x402.fly.dev/ · Offline dev-tool bundles: [Protocol Dev Toolkit](https://payhip.com/b/ek1vQ) and more at https://payhip.com/Manteclaw

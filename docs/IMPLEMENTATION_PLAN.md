# MATIN MUSIC VIP — Implementation Plan

## Product rule

Build in working vertical slices. A slice includes database model, service logic, Telegram handler, permissions, tests, and Persian user-facing messages. Do not create a large menu of non-functional buttons.

## Proposed project structure

```text
matin-music/
├── main.py
├── config.py
├── requirements.txt
├── Procfile
├── .env.example
├── .gitignore
├── app/
│   ├── bot/
│   │   ├── handlers/
│   │   ├── keyboards/
│   │   └── middleware/
│   ├── player/
│   │   ├── manager.py
│   │   ├── queue.py
│   │   ├── source_resolver.py
│   │   └── events.py
│   ├── services/
│   │   ├── users.py
│   │   ├── groups.py
│   │   ├── subscriptions.py
│   │   ├── payments.py
│   │   └── analytics.py
│   ├── database/
│   │   ├── models.py
│   │   ├── repository.py
│   │   └── migrations/
│   ├── admin/
│   └── utils/
├── docs/
└── tests/
```

This is the target structure; modules should be added as they are implemented and tested.

## Delivery sequence

### Milestone 1 — Stable foundation
- Validate environment configuration at startup
- Start and stop Bot API and MTProto clients safely
- Add database layer, migrations, and health reporting
- Add structured logging with secret redaction
- Add CI checks and basic tests

### Milestone 2 — Real voice-chat player
- Initialize PyTgCalls lifecycle
- Resolve permitted audio input sources
- Implement one queue per group
- Add play, pause, resume, skip, stop, queue, and remove
- Handle stream-end and stream-error events
- Add permission checks, locks, rate limits, and idle cleanup

### Milestone 3 — Premium listening experience
- Playlists, favourites, shuffle, repeat, recent history
- Vote-to-skip and DJ roles
- Search selection, track cards, and group preferences
- VIP limits and benefits enforced by subscription service

### Milestone 4 — Owner console
- Owner/admin role management
- User/group/subscription controls
- Live playback overview
- Analytics, audit log, and maintenance controls

### Milestone 5 — Billing
- Choose a payment provider
- Implement verified callbacks and idempotent transactions
- Add plan management, activation, expiry, extension, and refunds
- Test forged, repeated, failed, and delayed callbacks

### Milestone 6 — Release hardening
- Load and soak tests
- Database backup/restore test
- Restart and network interruption tests
- Private Telegram group acceptance checklist
- Deployment guide, privacy terms, and customer support flow

## Technical constraints

- Bot API token alone cannot stream audio into Telegram group voice chats.
- Voice streaming requires an authorized MTProto client and a compatible PyTgCalls setup.
- A user account must be able to join the target voice chat; group permissions and Telegram-side restrictions apply.
- Use only audio sources that are authorized for the intended streaming use.
- Persistent worker hosting and durable storage are required for dependable operation.
- Keep secrets out of Git history. Rotate any secret that is accidentally exposed.

## Current repository status

The repository currently contains a single-file Pyrogram runtime with SQLite persistence, owner/admin commands, arbitrary-day subscription grants, per-group queues, user-scoped favourites/playlists, and a PyTgCalls playback integration attempt. Automated unit tests cover selected database and parsing helpers; CI also checks Python compilation, runtime dependencies, JavaScript syntax, and the 200-entry Mini App catalogue. These checks do not prove Telegram voice-chat playback works in a live group.

Still outstanding before production: real-group playback acceptance tests; robust voice-chat join/reconnect and stream-error handling; enforceable VIP entitlements and limits; automatic voice-chat creation; licensed music search; payment-provider integration and server-side verification; broader integration/load/restart tests; and a live Mini App API. The Mini App currently provides static feature descriptions, command copying, and seller contact only.

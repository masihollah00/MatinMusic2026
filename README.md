# MATIN MUSIC 2026
### Persian Telegram Group Voice-Chat Music Bot

A Persian-first Telegram music bot project focused on reliable group voice-chat playback, per-chat queues, premium listening features, subscription management, and owner administration.

> **Current status:** foundational repository scaffold and product specifications. This is not yet a completed or production-ready music player. Voice playback handlers, queue engine, database, VIP enforcement, admin panel, payment workflows, and end-to-end tests still need implementation and verification.

## Product documentation

- [VIP feature catalogue](docs/VIP_FEATURE_CATALOG.md) — comprehensive planned feature set
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md) — architecture and staged delivery
- [Product roadmap](docs/PRODUCT_ROADMAP.md) — milestones and acceptance criteria

## Planned capabilities

- Persian command interface: `پخش`, `مکث`, `ادامه`, `بعدی`, `توقف`, `صف`
- Per-group playback queues and isolated playback state
- Automatic next-track transition and idle cleanup
- Playlists, favourites, shuffle, repeat, DJ roles, and vote-to-skip
- Owner/admin roles, audit history, usage statistics
- Configurable 2, 3, 6, and 12-month subscription plans
- Verified payment-provider integration after a provider is selected
- Clear Persian help and operational error messages

## Voice-chat requirement

Telegram Bot API tokens alone cannot provide group voice-chat audio streaming. This project uses two clients:

1. A Bot API client for commands and bot messages.
2. An MTProto user client, authenticated through `API_ID`, `API_HASH`, and `PLAYER_SESSION_STRING`, for voice-chat participation, together with PyTgCalls.

The MTProto account must be permitted to join and participate in the target group's voice chat. Group permissions and Telegram-side restrictions can prevent playback. The bot must report such failures honestly; it must never claim that playback started when it did not.

## Repository layout

```text
.
├── main.py
├── requirements.txt
├── Procfile
├── .env.example
├── .gitignore
└── docs/
    ├── PRODUCT_ROADMAP.md
    ├── VIP_FEATURE_CATALOG.md
    └── IMPLEMENTATION_PLAN.md
```

## Local setup

1. Use Python 3.11 or a compatible version supported by the installed Pyrogram/PyTgCalls releases.
2. Install dependencies: `pip install -r requirements.txt`
3. Copy `.env.example` to `.env` and fill in the required Telegram credentials.
4. Keep `.env`, session strings, and session files private. Never commit them.
5. Start the worker with `python main.py`.

Required environment variables:

- `BOT_TOKEN`
- `API_ID`
- `API_HASH`
- `PLAYER_SESSION_STRING`

`OWNER_ID` is used by the planned owner tools. Database and payment settings are configurable through environment variables as their modules are implemented.

## Hosting

Run as a persistent worker process. The service must not sleep while playback is expected, and persistent storage is required for the database and any durable state. Configure environment variables in the hosting dashboard, not in source files.

## Security and integrity

- Never commit Telegram tokens, MTProto session strings, payment secrets, or private user data.
- Use server-side verification for payment callbacks; a payment screenshot is not proof of payment.
- Validate admin actions against Telegram user IDs and role permissions.
- Use only audio sources that the operator is authorized to access and stream.
- Do not expose private session material in logs or error messages.

Features must be marked complete only after implementation, automated checks where applicable, and testing in a real private Telegram group.

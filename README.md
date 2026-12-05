# MATIN MUSIC VIP
### Persian Telegram Group Music Bot

A Persian-first Telegram music bot with polished menus, persistent group queues, subscription administration, owner controls, and a PyTgCalls integration path.

> **Release status:** Early functional build, not production-complete. The current code implements Persian menus, SQLite persistence, VIP status/manual grants, owner/admin commands, and group request queues. Automatic voice-chat creation, robust stream lifecycle/auto-advance, title-based catalogue search, online payments, and several premium extras are still pending real implementation and tests.

## Guides

- [راهنمای کاربران فارسی](docs/USER_GUIDE_FA.md)
- [راهنمای مالک و راه‌اندازی فارسی](docs/OWNER_GUIDE_FA.md)
- [VIP feature catalogue](docs/VIP_FEATURE_CATALOG.md)
- [Implementation plan](docs/IMPLEMENTATION_PLAN.md)
- [Product roadmap](docs/PRODUCT_ROADMAP.md)

## Implemented in the current build

- Persian start, help, VIP, and account-status screens
- Inline navigation menu
- SQLite records for users, groups, admins, subscriptions, queue, and audit entries
- Owner-only VIP grant/revoke and admin management
- Configurable plan display for 2, 3, 6, and 12 months
- Group queue storage, queue display, item removal, and clear
- Reply-to-audio-file request flow
- PyTgCalls startup and a best-effort attempt to play in an already active voice chat

## Not yet production-ready

- Automatic creation/start of a Telegram voice chat
- Reliable automatic next-track handling on stream-end events
- Fully working pause/resume and stream controls
- Online title search and a lawful licensed music source
- Online payment gateway and server-side payment verification
- Playlists, favourites, referral system, scheduled sessions, and advanced analytics
- Automated and real-group integration tests

Do not sell or advertise pending items as working VIP benefits.

## Requirements

Python 3.11+, a Telegram Bot API token, Telegram API ID/hash, and an authorized MTProto session string for the player account. The player account must be able to join the target group's active voice chat.

## Setup

1. Install: `pip install -r requirements.txt`
2. Copy `.env.example` to `.env`.
3. Configure `BOT_TOKEN`, `API_ID`, `API_HASH`, `PLAYER_SESSION_STRING`, and `OWNER_ID`.
4. Run as a persistent worker: `python main.py`.
5. Mount persistent storage for `data/`.

Never commit tokens or session strings. Configure secrets only in the hosting dashboard. Use only audio sources authorized for the intended use.

# MATIN MUSIC VIP
### Persian Telegram Group Music Bot

A Persian-first Telegram music bot with Persian menus, persistent group queues, subscription administration, owner controls, and a PyTgCalls integration path.

> **Release status:** Functional development build; not yet production-certified. The current code includes Persian menus, SQLite persistence, owner/admin controls, arbitrary-day VIP grants, purchase-request forwarding, per-group queues, PyTgCalls stream-end auto-advance, and live pause/resume commands. Playback still requires an already active group voice chat and a permitted player account. Real-group playback testing, automatic call creation, licensed title search, payment verification, and advanced premium modules remain outstanding.

## Guides

- [Mini App — سایبری، دستورات قابل کپی و خرید مستقیم](webapp/index.html)
- [راهنمای انتشار و اتصال Mini App به تلگرام](docs/MINI_APP_SETUP_FA.md)

- [راهنمای کاربران فارسی](docs/USER_GUIDE_FA.md)
- [راهنمای مالک و راه‌اندازی فارسی](docs/OWNER_GUIDE_FA.md)
- [راهنمای نصب روی Wispbyte](docs/WISPBYTE_SETUP_FA.md)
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
- PyTgCalls playback attempt in an already active voice chat
- Stream-end callback that removes the completed queue item and attempts the next item
- Group-admin pause/resume controls
- Owner purchase-request notification, arbitrary-day VIP extension, and persistent VIP price-text configuration
- Automated unit tests for Persian digit parsing, subscription expiry, and queue/database operations

## Not yet production-ready

- Automatic creation/start of a Telegram voice chat
- Live playback behavior still needs testing in real Telegram groups; network, permissions, and PyTgCalls runtime can prevent a track from starting
- Online title search and a lawful licensed music source
- Online payment gateway and server-side payment verification
- Playlists, favourites, referral system, scheduled sessions, and advanced analytics
- Real-group integration tests against Telegram voice chats

Do not sell or advertise pending items as working VIP benefits.

## Requirements

Python 3.11+, a Telegram Bot API token, Telegram API ID/hash, and an authorized MTProto session string for the player account. The player account must be able to join the target group's active voice chat.

## Setup

1. Install dependencies: `pip install -r requirements.txt`.
2. Copy `.env.example` to `.env` (or add the same variables in your hosting provider's Environment section).
3. **Only five values are required from you:** `BOT_TOKEN`, `API_ID`, `API_HASH`, `PLAYER_SESSION_STRING`, and `OWNER_ID`.
4. The code already supplies defaults for logging, SQLite database location, queue limit, and the VIP price display text. You can leave those optional settings untouched.
5. Run as a persistent worker: `python main.py`.
6. Mount persistent storage for `data/` so the SQLite database survives restarts.

Never commit tokens or session strings. Configure secrets only in the hosting dashboard. Do not send secrets in chat. The payment variables are intentionally not active: online payments must not be accepted until a real provider integration and server-side verification are implemented. Use only audio sources authorized for the intended use.

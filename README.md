# MATIN MUSIC VIP
### Persian Telegram Music & VIP Bot

This repository currently ships a **token-only Telegram Bot API build**. It is a functional development build and is not production-certified.

## Run with one required variable

- Required: `BOT_TOKEN` from BotFather.
- Optional: `MINI_APP_URL` (defaults to the published GitHub Pages Mini App URL), `DB_PATH`, `LOG_LEVEL`.

Install and start: `bash start.sh`  
Alternative start command after dependencies are installed: `python main.py`

The owner Telegram ID is fixed in code as `8551698739`.

## Available in this token-only build

- Persian start/help/VIP/status menus and inline navigation
- SQLite persistence for users, groups, VIP subscriptions, admin list, queues, favourites and audit
- Owner-only VIP grants by months or custom days, revoke, admin management, stats and editable prices for all five plans
- Group request queue with request history, group leaderboard for the last 30 days, queue skip that sends the next queued file as a normal audio message, and admin-only remove/clear
- Per-group anti-spam request quota (default: 3 requests per user per 10 minutes), configurable by group admins with `محدودیت 5` (1–10); duplicate audio files already in the same queue are rejected
- Democratic queue skip voting: each human group member can vote once per queue item with `رأی‌بعدی`; a small group-size-based quorum removes the current queue item and sends the next audio message
- Personal favourites with add/list/remove actions
- Personal playlists: free accounts can create up to 3; active VIP accounts up to 20; each playlist stores up to 50 audio files
- Add audio to a playlist by replying to an audio message; list, send (up to 10 audio messages per request), and delete personal playlists; rename a playlist and remove an individual track by its displayed number
- Personal profile with request, favourite, playlist and VIP-day counts; group leaderboard for the top requesters in the last 30 days
- Reply to an audio file with `پخش` in a group: the bot sends the first queued file as a normal group audio message when it has permission
- VIP order ledger with owner approval/rejection buttons and an owner dashboard for pending orders; owner can update all five plan prices with `/setprices 70000 140000 210000 420000 840000`
- Mini App command search/copy catalogue and priced VIP plans
- Automated Python compile and regression tests through GitHub Actions

## Under development — not active in token-only mode

- Live streaming inside Telegram group voice chats (requires MTProto player account/API credentials and PyTgCalls)
- Automatic voice-chat creation/joining and stream controls
- Online music title search/catalogue
- Automatic stream-end queue advancement (manual skip currently sends the next queued audio message)
- Online payments and server-side payment verification
- Advanced playlist playback and premium entitlement enforcement

**Important:** Sending an audio file as a Telegram message is not the same as live playback inside a voice chat. Do not advertise voice-chat streaming or online payments as active.

## Deployment

Set `BOT_TOKEN` in the Wispbyte Environment Variables panel. Do not paste it into chat or commit it to GitHub. Use a persistent disk/volume for the `data/` directory so SQLite records survive redeployments.

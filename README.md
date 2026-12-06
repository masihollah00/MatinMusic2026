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
- Owner-only VIP grants by months or custom days, revoke, admin management, stats and price text
- Group request queue, queue display, skip/remove/clear
- Save and list favourite audio files
- Reply to an audio file with `پخش` in a group: the bot re-sends the audio as a normal group message when it has permission
- Mini App launch button

## Under development — not active in token-only mode

- Live streaming inside Telegram group voice chats (requires MTProto player account/API credentials and PyTgCalls)
- Automatic voice-chat creation/joining and stream controls
- Online music title search/catalogue
- Automatic stream-end queue advancement
- Online payments and server-side payment verification
- Advanced playlist playback and premium entitlement enforcement

**Important:** Sending an audio file as a Telegram message is not the same as live playback inside a voice chat. Do not advertise voice-chat streaming or online payments as active.

## Deployment

Set `BOT_TOKEN` in the Wispbyte Environment Variables panel. Do not paste it into chat or commit it to GitHub. Use a persistent disk/volume for the `data/` directory so SQLite records survive redeployments.

# MATIN MUSIC VIP

Persian Telegram music bot with Bot API menus, SQLite queue/VIP management, and an optional MTProto/PyTgCalls voice-chat player.

## Environment variables

- `BOT_TOKEN`: required BotFather token.
- `API_ID` and `API_HASH`: Telegram API credentials.
- `VOICE_SESSION_STRING`: authorized user-account session for the voice player. This is a highly sensitive credential; keep it only in the host's private environment settings. Never commit it or send it in chat.
- Optional: `MINI_APP_URL`, `DB_PATH`, `LOG_LEVEL`.

The bot continues to run its Bot API features if the voice session is not configured. Live voice streaming will remain disabled until all three MTProto values are present.

## Install and start (Python 3.11)

```bash
python -m pip install --disable-pip-version-check -r requirements.txt
python -u main.py
```

The `imageio-ffmpeg` package supplies an FFmpeg executable, so a separate system FFmpeg install is normally not required.

## Live voice-chat playback

1. Keep `BOT_TOKEN`, `API_ID`, and `API_HASH` in the host's private environment variables.
2. On a trusted local device, install the requirements and run `python generate_session.py`. Complete Telegram's login prompts locally; do not run this in a public terminal or share its output.
3. Add the generated value as `VOICE_SESSION_STRING` in the host's private environment variables.
4. The authorized player account must be a member of the target group.
5. Start a Telegram group voice chat manually. The bot does not create one automatically.
6. Add an audio file to the bot's group queue by replying to it with `پخش`.
7. Use `/vstart` in the group to stream the first queued audio into the active voice chat.
8. Use `/vstop` to leave the voice chat and `/vstatus` to check engine readiness.
9. The manager-only `/skip` command advances the voice stream to the next queued file when the engine is ready.

The Telegram Bot API file-download endpoint has file-size limitations. Large files may fail to download for streaming. The player account needs permission to join the active group call. Streaming cannot be confirmed until tested in the actual Wispbyte environment and a real group voice chat.

## Existing bot features

- Persian start/help/VIP/status menus and inline navigation.
- SQLite persistence for users, groups, subscriptions, queues, favourites, playlists and audit logs.
- Owner-only subscription grants, revocation, admin management, statistics, backups and editable plan prices.
- Group request queue, anti-spam quota, duplicate detection and manager-only queue controls.
- Personal favourites and playlists.
- VIP order ledger with manual owner approval.
- Mini App command catalogue.

## Wispbyte

- Python: 3.11.
- Install command: `python -m pip install --disable-pip-version-check -r requirements.txt`.
- Start command: `python -u main.py` (or `bash start.sh`).
- Keep only one running polling instance for this bot token.
- Attach persistent storage for `data/` if available; otherwise SQLite data may be lost on redeploy.

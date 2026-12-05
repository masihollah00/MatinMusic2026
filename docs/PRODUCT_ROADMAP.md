# Product Roadmap

Status reflects code currently committed. A checkbox is marked complete only when the corresponding behavior exists in the repository; production acceptance still requires live testing.

## Stage 1 — Foundation
- [x] Environment template and Git ignore rules
- [x] Separate Bot API and MTProto client startup
- [x] SQLite persistence for core records
- [ ] Startup diagnostics, migrations, backup/restore, and CI tests

## Stage 2 — Current bot experience
- [x] Persian start/help/VIP/status menus
- [x] Inline navigation and copyable command guide
- [x] Owner-only VIP grant/revoke and admin management
- [x] Group queue storage, display, remove, and clear
- [x] Reply-to-audio-file queue request
- [ ] Complete stream lifecycle, queue playback orchestration, auto-advance, pause/resume, and recovery
- [ ] Private group integration test

## Stage 3 — Premium listening experience
- [ ] Licensed audio catalogue/search integration
- [ ] Playlists, favourites, shuffle, repeat
- [ ] DJ roles, vote-to-skip, request moderation
- [ ] Scheduled sessions and group preferences

## Stage 4 — Owner console and billing
- [x] Basic owner commands and audit records for privileged actions
- [ ] Full admin dashboard, transaction history, and analytics
- [ ] Select a payment provider
- [ ] Verified callbacks, idempotency, refunds, and billing tests

## Stage 5 — Release hardening
- [ ] Automated unit/integration tests
- [ ] Database backup and restore validation
- [ ] Rate limits, secret redaction, monitoring, and load tests
- [ ] Real-group acceptance checklist and deployment runbook

## Important constraints

- Bot API alone cannot stream audio into group voice chats; MTProto plus PyTgCalls is required.
- The player account must be permitted to join the group's active voice chat.
- The current implementation does not automatically create a voice chat.
- Online payment is not enabled. Do not collect money until a real provider integration is implemented and tested.
- Only advertise features that have passed real tests.

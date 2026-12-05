# Product Roadmap

This roadmap separates the project into testable delivery stages. A feature is not complete merely because a command or button exists.

## Stage 1 — Foundation
- [x] Secure environment-variable template and Git ignore rules
- [x] Python worker entry point with separate Bot API and MTProto clients
- [ ] Startup validation and structured health reporting
- [ ] Persistent database schema and migrations

## Stage 2 — Playback engine
- [ ] Initialize and manage PyTgCalls lifecycle
- [ ] Join an eligible group's active voice chat on a valid play request
- [ ] Search and resolve permitted audio sources
- [ ] Per-chat queue, skip, pause, resume, stop, and queue display
- [ ] Automatic next-track transition and idle leave
- [ ] Per-chat locks, cancellation, and recovery after errors

Acceptance: test in a private group with an authorized MTProto account; verify real audio, queue transitions, permission failures, and cleanup.

## Stage 3 — Administration
- [ ] Owner-only control surface and role-based admin permissions
- [ ] User/group management and audit log
- [ ] Playback, usage, and error statistics
- [ ] Persian help and consistent status messages

Acceptance: non-admin users cannot invoke owner actions; every privileged action is logged.

## Stage 4 — Subscriptions and payments
- [ ] Owner-configurable 2/3/6/12-month plans
- [ ] Start, extend, expire, suspend, and revoke subscriptions
- [ ] Select a payment provider before implementing its integration
- [ ] Verify payment callbacks server-side and prevent replay

Acceptance: test successful, failed, duplicate, expired, and forged payment callbacks without granting unauthorized access.

## Stage 5 — Reliability and release
- [ ] Automated unit and integration tests
- [ ] Persistent database backups and restore procedure
- [ ] Rate limits, safe logging, and secret rotation guidance
- [ ] Deployment runbook and real-group acceptance checklist

## Operational constraints

- Bot API alone is insufficient for group voice-chat streaming; MTProto plus PyTgCalls is required.
- The MTProto account must be authorized and able to join the target voice chat.
- Hosting must provide a continuously running worker and persistent storage.
- Never commit secrets or claim a feature is operational before real testing.

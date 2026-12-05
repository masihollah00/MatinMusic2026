# MATIN MUSIC — VIP Product & Feature Blueprint

This document defines the intended premium product scope. It is a product specification, not a claim that every listed feature is already implemented. Each item must be shipped, tested, and documented before being advertised.

## Product position

Build a Persian-first, reliable, premium Telegram group music experience with a genuinely useful free tier and clearly differentiated VIP tiers. Compete on playback reliability, speed, usability, group tools, transparent subscriptions, and support—not on fake counters or exaggerated claims.

## 1. Listening and playback experience

### Core playback
- Persian and English song/title search with typo-tolerant matching.
- Play a requested track and add subsequent requests to a per-group queue.
- Pause, resume, skip, stop, replay, and show the current track.
- Queue view with requester, duration where known, and position.
- Remove a queued item; clear queue with permission checks.
- Automatic next-track transition when a track ends.
- Leave the voice chat after an configurable idle period when the queue is empty.
- Clear error messages for missing permissions, unavailable voice chat, expired source, and failed stream.
- Reconnect/recovery strategy for transient network failures without duplicating playback.
- Per-group playback isolation and concurrency locks.

### Discovery and convenience
- Search suggestions and recent searches.
- Recently played tracks and personal favorites, subject to privacy controls.
- Favorite playlists and named group playlists.
- Shuffle, repeat-one, repeat-queue, and optional crossfade only where technically supported.
- Track information cards: title, artist, duration, source/provider, and artwork where licensed.
- Shareable track and playlist references that open the permitted source.
- Persian aliases and concise command help.

### Group experience
- Per-group settings: language, default volume, queue limits, idle timeout, and allowed roles.
- DJ role and temporary DJ permissions.
- Request cooldowns and anti-spam controls.
- Optional vote-to-skip with configurable threshold and anti-abuse limits.
- Queue fairness options so one person cannot flood the queue.
- Welcome/help panel and group setup checklist.
- Group activity summary with privacy-respecting aggregate statistics.

## 2. VIP subscription design

Keep the free plan useful. VIP should sell meaningful convenience and group value, not basic reliability or security.

### Suggested tier structure
- Free: essential playback controls, standard queue limits, basic help.
- VIP Personal: higher personal limits, favorites, personal playlists, and enhanced preferences.
- VIP Group: group-wide premium controls, DJ roles, richer playlists, and group settings.
- VIP Plus / Owner plan: advanced group management, expanded analytics, priority support workflow, and configurable limits.

Plan durations requested for the project: 2, 3, 6, and 12 months. Prices remain owner-configurable; do not hard-code or invent prices.

### VIP entitlements
- Larger queue and playlist limits, with explicit published limits.
- More saved playlists and favorites.
- Custom group playback settings.
- DJ role management and queue moderation tools.
- Advanced repeat/shuffle controls.
- Group usage analytics and history retention controls.
- Premium themes and message templates.
- Faster support triage, without promising instant human support.
- Subscription dashboard showing plan, activation date, expiry date, and renewal state.

### Subscription lifecycle
- Purchase intent and invoice creation.
- Server-side payment verification with the selected provider.
- Idempotent payment processing to prevent duplicate activation.
- Start, extend, expire, suspend, and revoke operations.
- Grace period policy, if enabled by the owner.
- Expiration notifications before and after expiry.
- Owner-issued complimentary access with an audit reason.
- Transfer rules for group ownership changes.
- Refund and dispute status tracking where the payment provider supports it.
- Full audit log for all entitlement changes.

Never activate a subscription based only on a screenshot or a user-supplied claim. Do not collect card details in the bot. Use a reputable payment provider's hosted checkout and verified callbacks.

## 3. Owner and administrator control center

### Owner controls
- Owner-only dashboard and protected command namespace.
- Manage admins, moderators, DJ roles, users, and groups.
- Configure plans, durations, prices, trial policy, and VIP entitlements.
- Grant, extend, suspend, and revoke subscriptions.
- View active/expired subscriptions and payment references.
- Global maintenance mode and feature flags.
- Configure queue limits, cooldowns, and service-wide defaults.
- Broadcast service announcements with preview, rate limits, and opt-out policy.
- Export operational reports without exposing secrets or unnecessary personal data.

### Operational dashboard
- Bot and player client connection state.
- Active playback sessions and queue sizes.
- Daily/weekly/monthly plays and unique active groups.
- Command latency, playback start latency, failures, and recovery counts.
- Subscription conversions, expirations, and renewals.
- Provider/source availability and error trends.
- Worker uptime, database health, storage use, and backup status.

### Safety and accountability
- Role-based access control with least privilege.
- Confirmation for destructive actions.
- Audit entries for privileged changes.
- Rate limits on commands and broadcasts.
- Redaction of tokens, session strings, and payment secrets from logs.
- Data minimization, retention settings, and user-facing privacy information.

## 4. Monetization and growth

- Clear feature comparison between Free and VIP.
- Trial or introductory access configurable by owner.
- In-bot plan comparison and transparent expiry information.
- Referral codes with abuse controls and configurable rewards.
- Group upgrade flow that identifies who pays and who receives group entitlements.
- Renewal reminders with opt-out controls.
- Promo codes with start/end dates, redemption limits, and audit history.
- Affiliate/referral reporting only with transparent attribution.
- Support ticket flow with ticket status and owner/admin assignment.
- Public status/help page and service announcements.

No spam invitations, forced group additions, misleading scarcity, fake testimonials, or fake online/usage counters.

## 5. User experience and Persian quality

- Persian-first interface with consistent wording and readable formatting.
- Optional English language pack.
- Short command aliases plus inline keyboard navigation.
- Consistent Now Playing, Queue, VIP, Help, and Settings panels.
- Accessible button labels and predictable back navigation.
- Friendly explanations for every permission or setup failure.
- No dead buttons: every displayed action must work or be clearly marked unavailable.
- Owner-configurable brand name, support contact, and public help text.

## 6. Reliability and engineering

- Separate Bot API command client and MTProto voice player client.
- PyTgCalls lifecycle manager with explicit start/stop handling.
- Persistent per-group queues where appropriate; recover safely after worker restart.
- Database migrations and transaction-safe subscription updates.
- Per-chat locks and idempotent event processing.
- Bounded retries with backoff; no infinite reconnect loops.
- Health checks, structured logs, metrics, and alertable error states.
- Automated unit tests and private test-group integration tests.
- Backup and restore runbook.
- Worker deployment with persistent storage; sleeping web-only hosting is unsuitable for continuous playback.

## 7. Legal source and platform constraints

- Use audio sources the operator is authorized to stream and that comply with provider terms and applicable copyright rules.
- Prefer licensed catalogs, user-provided files where permitted, or provider-supported playback links.
- Do not bypass paywalls, DRM, access controls, or platform restrictions.
- Bot API alone cannot stream into Telegram group voice chats. A valid MTProto account and PyTgCalls are required, and Telegram group permissions still apply.
- Never claim a voice chat was joined or a track started unless the player confirms it.

## 8. Release gates

### MVP — real playback first
- Real join/play/pause/resume/skip/stop.
- Per-group queue and automatic track-end handling.
- Permission/error handling and idle leave.
- Private group test evidence.

### VIP launch
- Subscription database and lifecycle.
- At least one verified payment provider integration.
- Entitlement enforcement on the server.
- VIP comparison/help screens and owner controls.
- Expiry, renewal, refund, and duplicate-callback tests.

### Growth release
- Playlists, favorites, DJ roles, vote-to-skip.
- Analytics, referrals, promo codes, support tickets.
- Load, recovery, backup, and privacy testing.

## Definition of done

A feature is complete only when:
1. Its backend behavior exists.
2. Authorization and failure cases are handled.
3. Its Telegram UI/commands work end to end.
4. Automated or documented integration tests pass.
5. The README/help accurately describes its limits.

Do not advertise roadmap items as live features.

# MATIN MUSIC VIP — Feature Catalogue

This is the product target, not a claim that every feature is already implemented. Each item must move through **Planned → Implemented → Tested → Released**. Only tested features may be advertised to customers.

## 1. Playback core

- Search by title, artist, album, and keywords
- Play a user-provided audio file where permitted
- Add tracks to a per-group queue
- Pause, resume, skip, stop, replay, and show queue
- Remove a queued item, clear queue, move an item, and play next
- Automatic next-track transition
- Stop and leave the voice chat after configurable idle time
- Show current track, requester, elapsed time, and queue position
- Handle unavailable tracks, stream failures, and lost voice-chat connections
- Per-group playback state and concurrency locks
- Optional vote-to-skip and DJ/moderator controls
- Queue limits and request cooldowns to prevent abuse

## 2. Discovery and listening experience

- Inline search results and clear track selection
- Trending and most-requested lists based on the bot's own lawful usage data
- Recently played tracks and personal favourites
- User-created playlists and group playlists
- Shuffle, repeat-one, repeat-queue, and radio-style continuation
- Artist/album information and cover art when a permitted metadata source exists
- Similar-track suggestions only when a reliable metadata provider is configured
- Shareable track and playlist cards
- Optional scheduled playlists and group listening sessions

## 3. Group and community tools

- Group-specific settings and default playback volume
- DJ role and moderator permissions
- Queue voting and request moderation
- Per-user request limits and anti-spam controls
- Welcome/help messages and command aliases
- Group activity summaries
- Scheduled music sessions and event announcements
- Admin-configurable quiet hours and auto-leave rules

## 4. VIP membership

VIP benefits must be measurable and enforced by the backend, not merely shown in messages.

- Configurable 2-, 3-, 6-, and 12-month plans
- Individual and group subscription types, if the business rules support both
- Subscription start/end timestamps and remaining-time display
- Automatic expiry and renewal reminders
- Owner-issued activation, extension, suspension, and revocation
- VIP badge and membership status
- Higher queue/request limits, subject to fair-use safeguards
- More saved playlists and favourites
- Priority request handling where technically fair
- Advanced group controls and scheduled sessions
- Customizable VIP announcements and support workflow
- Subscription history and receipts/transaction references
- Trial or promotional codes only when enabled by the owner
- Referral rewards only with abuse prevention and clear terms

Do not promise unlimited playback, guaranteed uptime, or a specific audio quality until infrastructure and source licensing can support it.

## 5. Payment and billing

- Owner selects and configures a supported payment provider
- Server-to-server payment verification
- Signed callback validation, amount/currency checks, and idempotency
- Pending, paid, failed, refunded, and expired transaction states
- No activation based only on a screenshot or user message
- Manual payment review queue, with an explicit owner decision and audit trail
- Refund and cancellation records
- Never store card numbers or sensitive payment credentials in this bot

No payment provider or price is assumed in this project yet. Prices and currency remain owner-configurable.

## 6. Owner and admin control centre

- Owner-only commands and role-based admin access
- Add/remove admins and assign limited permissions
- Manage users, groups, plans, subscriptions, and transactions
- Inspect active playback sessions and queues
- Global pause/maintenance mode and emergency stop
- Configure queue limits, cooldowns, VIP benefits, and messages
- Usage analytics: plays, active users/groups, skips, errors, and retention
- Export operational reports without exposing secrets or unnecessary personal data
- Audit log for every privileged action
- Admin action confirmation for destructive operations

## 7. Reliability and operations

- Persistent database with migrations and backups
- Restart recovery for subscription state and safe queue restoration where possible
- Health checks and structured logs
- Metrics for startup failures, stream failures, latency, and reconnects
- Bounded retries with backoff; no infinite retry loops
- Per-group locks and graceful cancellation
- Worker process that remains awake during expected service hours
- Persistent storage for database and required state
- Rate limiting and safe error messages
- Automated unit tests and private test-group integration tests

## 8. Security and privacy

- Secrets only in hosting environment variables
- Never log Bot API tokens, MTProto session strings, or payment secrets
- Owner verification by numeric Telegram user ID
- Least-privilege admin roles
- Validate callback signatures and prevent replay
- Protect database access and backups
- Collect only data needed to operate the service
- Provide clear support, privacy, and subscription terms

## 9. Integrations and boundaries

- Bot API client handles commands and messages
- Authorized MTProto user client plus PyTgCalls handles voice-chat streaming
- Metadata/search providers are pluggable and must follow their terms
- Audio sources must be authorized for the intended use
- Lyrics or other copyrighted text may only be shown through a properly licensed provider and within its terms
- No bypassing paywalls, DRM, access controls, or platform restrictions
- Telegram permissions, group configuration, and hosting capacity can prevent a requested feature

## 10. Release gates

A feature is not VIP-ready until:
1. It has a real implementation, not a placeholder response.
2. It passes automated tests where applicable.
3. It is tested in a private Telegram group with the required permissions.
4. Failure states are handled and explained accurately.
5. The owner can configure and audit it.
6. Documentation matches actual behavior.

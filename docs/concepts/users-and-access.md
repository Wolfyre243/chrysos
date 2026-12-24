# Users and access

- For private, self-hosted use. There is no signup UI; users are created with a CLI script.
- Simple session-based login and logout.
- Private per user: notes (theses and journal notes), journals, positions, trade records, reviews and their suggestions, research files, alerts, private notifications, digests.
- Public or private (owner only), chosen by the owner:
  - Watchlists: public ones are visible to all Chrysos users.
  - Playbooks: any user can open positions on a public playbook, but only its owner edits it (see [public playbooks](playbooks.md#public-playbooks)).
  - Screeners: a screener's visibility follows its playbook. A public playbook can have one public screener, whose hits are shared (see [screener](screener.md#public-and-private-screeners)).
- Shared globally: market data (cache, history and reference data), news sources, articles and their summaries, and public notifications (also broadcast to the deployment's [channels](notifications.md#channels)).

Sharing a playbook never shares the positions entered under it: positions, journals, stats and self-analytics on a public playbook stay private to each user.

User settings cover timezone, the soft enforcement toggle, and the weekly review day and time. There are no per-user channel settings: channels belong to the deployment and carry public notifications only.

## Data model

Table conventions and the index of all entities are in [data-model.md](../references/data-model.md).

### User
- `id`
- `username` (unique)
- `password_hash`
- `display_name`
- `timezone`
- `enforcement_enabled` (bool)
- `review_day` (day of week)
- `review_time` (local time)
- `is_active`

### AuthSession
- `id`
- `user_id` → User
- `token_hash`
- `expires_at`
- `last_seen_at`

## Related

- [Scheduling and time](scheduling-and-time.md) for how user timezones are used
- [Notifications](notifications.md#visibility-and-the-inbox) for which notifications are public and which are private

# 0005: Triggers fire when they become true, with a cooldown

- Status: accepted
- Date: 2026-11-18
- Amended: 2026-12-01 (changes to an alert arm its triggers again, the last firing time is stored, "alert event" is now "notification")

## Context

A trigger is a rule read on its own, such as a management rule or one of a user's alert's rules: a true result raises a notification. Triggers are evaluated again and again, so a rule that stays true for days, or a value that hovers around its threshold, could raise the same notification over and over.

An alert can also change while it is being watched: its owner edits a rule, switches it off and on, or removes a ticker from the watchlist it covers and adds it back. A trigger that had already fired would stay disarmed through all of these, and miss a condition that is true again under the new circumstances.

## Decision

- A trigger fires when it is armed and its result is true for a subject (one ticker or one position). Firing disarms it.
- It can't fire again until it has been armed again and the cooldown since its last firing has passed. A false result arms it, and so do the three changes below.
- Unknown results neither fire nor count as false, so a data outage between two true results doesn't raise a second notification.
- A new trigger starts armed, so a condition that is already true when an alert is created fires on the first check.
- A trigger armed again during its cooldown fires on the first true check after the cooldown ends.
- The cooldown belongs to whatever raises the notification, never to the rule, so a rule has the same format wherever it is used.
- Notifications report changes. Whether a rule is still true is shown as current rule status, on the position page and in session digests.

Three changes to an alert arm its triggers without a false result:

| Change | Armed again | Cooldown |
| --- | --- | --- |
| A rule's condition is edited | That rule, for every subject | Cleared |
| A subject leaves the alert's scope and comes back | Every rule, for that subject | Kept |
| The alert, or one of its rules, is switched off and back on | The rules switched back on, for every subject | Kept |

- An edited condition is a new question, so it starts like a new trigger. Coming back into scope and switching back on ask the same question again, so the cooldown is kept and they can't repeat a notification the user has just had.
- Editing anything else (title, label, cooldown length) arms nothing.
- None of this applies to management triggers: their rules sit in immutable block versions, have no scope and can't be switched off.

The last firing time is stored on the trigger's state, because editing a condition has to clear it.

## Considered options

- Fire on every evaluation while true, limited only by the cooldown: too noisy for a profit target that stays reached for days.
- Fire on becoming true, with no cooldown: a value hovering around its threshold fires on every crossing.
- Only a false result ever arms a trigger again: an alert edited or switched back on while its condition is true stays silent until the condition has been false once.
- Clear the cooldown in all three cases: switching an alert off and on would repeat its last notification.
- Work out the last firing time from the latest notification: no column to keep, but nothing to clear when a condition is edited.

## Future options

Other firing modes could later be offered per alert: on every evaluation while true, at most once a day, or once only (fire, then switch off).

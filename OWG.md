# owg fork of Endurain

Jeff's fork of [endurain-project/endurain](https://github.com/endurain-project/endurain), running at
endurain.onewheelgeek.net (echocity `/docker/endurain`).

## Branches

- `master` mirrors upstream `master`. Never commit fork work to it.
- `owg` is the fork: the latest upstream **release tag** plus our commits on top. echocity runs the image built from it.

## Image

`.github/workflows/owg-image.yml` builds on every push to `owg` and publishes
`ghcr.io/jclement/endurain:owg` and `:owg-<upstream tag>-<sha>`. Upstream's own workflows are disabled in this fork.

## Rules that keep the fork maintainable

1. **Keep the delta small and separate.** Put new behaviour in its own modules or files where possible; touch
   upstream files only at the seams. Anything generic (unicycle activity types, Strava upload) is worth offering
   upstream as a PR, so the fork shrinks over time.
2. **Our enum values live at 9000 and up** (activity types, anything stored as an integer), so an upstream addition
   can never reuse a number we have already written into the database.
3. **Our Alembic migrations are a separate head-merged chain**, prefixed `owg_`. When upstream adds migrations, a
   merge revision joins the heads. Never edit an upstream migration.
4. **Upgrade on purpose.** Moving to a new upstream release is a rebase of `owg` onto the new tag, run the backend
   tests, then a PR for Jeff to merge; merging deploys.

## What the fork adds

- Unicycle (9000) and Mountain Unicycle (9001) activity types, ridden like bikes in the stats, each with its own
  default gear.
- Gear and type chosen from the watch's activity profile name in the FIT file: `activities.sport_profile_name` and the
  per-user rules of `/profile/watch-profile-rules` (`modules/users/users_watch_profile_rules`), set under Settings →
  Profile → Watch activity rules. Migration `alembic/versions/owg/owg_1_unicycle_and_watch_profile_rules.py`.
- "Sync to Strava" per activity (`modules/owg_strava_publish`, table `owg_strava_sync`): uploads the activity, then keeps
  its name, description, type, gear and privacy in step on Strava. One-way and cannot be undone.
- Climbs card on the activity page (`features/activities/utils/climbs.ts`, `ActivityClimbs.vue`): each climb's length,
  gain, average grade and steepest 100 m, worked out in the browser from the distance and elevation streams. Nothing is
  stored.
- An "Import new activities automatically" switch per provider under Settings → Integrations
  (`users_integrations.strava_import_activities` / `garminconnect_import_activities`, `PUT /strava/activity-import` and
  `PUT /garmin/activity-import`, migration `owg_3`). Off, the hourly sync and a refresh skip that provider's activities;
  health data and the Retrieve actions keep working. It exists so SweatShare can be the only thing that brings workouts in.

## Known traps

- **Don't run Strava (or Garmin) → Options → "Retrieve gear" once gear has been corrected in Endurain.** It
  re-matches gear on every activity whose provider gear id is known and can undo edits made here. Endurain is the
  source of truth for gear; it flows out to Strava through Sync to Strava, not back in.

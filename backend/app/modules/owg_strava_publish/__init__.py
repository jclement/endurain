"""Publishing activities to Strava (owg fork).

An owner asks for one activity to be synced to Strava. A scheduled pass uploads its file, waits for Strava to
process it, and from then on keeps the Strava copy's name, description, sport type, gear and privacy in step with
Endurain. Syncing cannot be undone, and edits made on Strava are not read back. An activity that already came from
Strava counts as synced without being uploaded.

Nothing calls this module; ``app/module_registry.py`` and ``api.py`` wire it.
"""

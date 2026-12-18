"""Watch profile rules module (owg fork): an imported activity's type and gear from its watch activity profile.

A FIT file names the watch activity profile it was recorded with ("Distance Unicycle", "Bike Commute"). A user's rule
maps such a name, case-insensitively, to the activity type and the gear an activity recorded with it takes when it is
imported.

Other modules consume it only through ``integration_service`` (plus ``schema``);
``__init__`` exports nothing.
"""

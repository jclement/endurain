"""Closed vocabularies and mapping tables of the Strava publishing."""

from enum import StrEnum

import modules.activities.activity.bulk_edit_constants as activity_bulk_edit_constants
import modules.activities.activity.constants as activity_constants


class SyncStatus(StrEnum):
    """Where an activity's Strava sync is.

    Attributes:
        PENDING: Asked for; the file is not uploaded yet.
        UPLOADING: Uploaded; Strava is still processing it.
        SYNCED: Strava holds the activity. Final: a synced activity is never unsynced.
        FAILED: The upload failed for good; asking again starts over.
    """

    PENDING = "pending"
    UPLOADING = "uploading"
    SYNCED = "synced"
    FAILED = "failed"


class StravaVisibility(StrEnum):
    """Who may see the uploaded activity on Strava, as the upload asks for it.

    Strava's upload accepts only the two restricted values; leaving the field out applies the athlete's default.

    Attributes:
        DEFAULT: The athlete's Strava default.
        FOLLOWERS_ONLY: The athlete's Strava followers.
        ONLY_ME: The athlete alone.
    """

    DEFAULT = "default"
    FOLLOWERS_ONLY = "followers_only"
    ONLY_ME = "only_me"


#: The activity columns whose change is pushed to a synced Strava activity.
PUSHED_FIELDS = frozenset(("name", "description", "activity_type", "gear_id", "visibility"))

#: The ``activity.updated`` sources that are the owner's own edits: the single activity edit (``PATCH
#: /activities/{id}``, which the activity page's gear card also uses) and the bulk visibility edit. Only these are
#: pushed; ingestion, recomputes, merges, provider gear syncs, migrations and every other background write publish
#: other sources and are never pushed, so a value Endurain derived cannot overwrite what Strava holds.
USER_EDIT_SOURCES = frozenset(("api:edit_activity", activity_bulk_edit_constants.BULK_EDIT_SOURCE))

#: The Strava ``sport_type`` of each stored Endurain activity type, keyed by its stored integer. A type that is missing
#: is pushed without a sport type, and Strava keeps what it read from the file.
SPORT_TYPES: dict[int, str] = {
    1: "Run",
    2: "TrailRun",
    3: "VirtualRun",
    4: "Ride",
    5: "GravelRide",
    6: "MountainBikeRide",
    7: "VirtualRide",
    8: "Swim",
    9: "Swim",
    10: "Workout",
    11: "Walk",
    12: "Hike",
    13: "Rowing",
    14: "Yoga",
    15: "AlpineSki",
    16: "NordicSki",
    17: "Snowboard",
    18: "Workout",
    19: "WeightTraining",
    20: "Crossfit",
    21: "Tennis",
    22: "TableTennis",
    23: "Badminton",
    24: "Squash",
    25: "Racquetball",
    26: "Pickleball",
    27: "Ride",
    28: "Ride",
    29: "Ride",
    30: "Windsurf",
    31: "Walk",
    32: "StandUpPaddling",
    33: "Surfing",
    34: "Run",
    35: "EBikeRide",
    36: "EMountainBikeRide",
    37: "IceSkate",
    38: "Soccer",
    39: "Padel",
    40: "Run",
    41: "Workout",
    42: "Kayaking",
    43: "Sail",
    44: "Snowshoe",
    45: "InlineSkate",
    46: "HighIntensityIntervalTraining",
    47: "Workout",
    # The owg fork's Unicycle and Mountain unicycle: Strava has no unicycle sport.
    activity_constants.ActivityType.UNICYCLE.stored: "Ride",
    activity_constants.ActivityType.MOUNTAIN_UNICYCLE.stored: "MountainBikeRide",
}

#: Stored activity types Strava marks as a commute: Commuting ride.
COMMUTE_TYPES = frozenset((27,))

#: Stored activity types Strava marks as done on a trainer: Indoor ride, Indoor walking and Treadmill.
TRAINER_TYPES = frozenset((28, 31, 40))

#: The value of Strava's ``gear_id`` that removes the gear from an activity.
STRAVA_NO_GEAR = "none"

#: The Strava ``visibility`` a synced activity is put in when it becomes private in Endurain.
STRAVA_PRIVATE_VISIBILITY = StravaVisibility.ONLY_ME.value

#: Where the web shows a Strava activity.
STRAVA_ACTIVITY_URL = "https://www.strava.com/activities/{strava_activity_id}"

#: Syncs the scheduled pass works on per run, which bounds its Strava calls under the 15-minute rate limit.
PROCESS_BATCH_SIZE = 20

#: Minutes between runs of the pass that uploads, polls and pushes.
PROCESS_MINUTES = 1

#: Seconds before the first retry of a failed Strava call; each further failure doubles it up to the cap.
RETRY_BASE_SECONDS = 60
RETRY_MAX_SECONDS = 6 * 3600

#: Failed attempts after which an upload is given up as failed.
MAX_UPLOAD_ATTEMPTS = 8

#: Seconds an upload may stay in Strava's processing before it is given up as failed.
UPLOAD_PROCESSING_TIMEOUT_SECONDS = 3600

#: Longest error message stored for the owner to read.
ERROR_MAX_LENGTH = 500

#: Shown when Strava refuses a write because the link did not grant ``activity:write``.
MISSING_WRITE_SCOPE_ERROR = "Strava did not allow uploads. Re-link Strava and keep upload permission ticked."

#: Shown when the owner's Strava account is not linked when the pass runs.
NOT_LINKED_ERROR = "Strava is not linked. Link Strava to sync this activity."

"""Request and response shapes of the Strava publishing, and the stored sync its layers pass around."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

import modules.owg_strava_publish.constants as owg_strava_publish_constants


class StravaSyncRequest(BaseModel):
    """A request to sync an activity to Strava.

    Attributes:
        visibility: Who may see the activity on Strava. A private activity is uploaded as ``only_me`` whatever is
            asked for.
    """

    model_config = ConfigDict(extra="forbid")

    visibility: owg_strava_publish_constants.StravaVisibility = Field(
        default=owg_strava_publish_constants.StravaVisibility.DEFAULT,
        description="Who may see the activity on Strava: the athlete's Strava default, followers only, or only me",
    )


class StravaSyncRead(BaseModel):
    """An activity's Strava sync, as its owner sees it.

    Attributes:
        activity_id: The activity.
        status: Where the sync is; null when it was never asked for and the activity did not come from Strava.
        requested_visibility: Who the owner asked to see the activity on Strava; null when nothing was asked for.
        strava_activity_id: The Strava activity, once Strava holds it.
        strava_url: Where the Strava activity is shown, once Strava holds it.
        is_push_pending: Whether an edit is waiting to be pushed to Strava.
        last_error: Why the upload, or the latest push of an edit, failed.
        requested_at: When the sync was asked for; null when it was not.
    """

    model_config = ConfigDict(extra="forbid")

    activity_id: uuid.UUID
    status: owg_strava_publish_constants.SyncStatus | None = Field(
        default=None, description="Where the sync is; null when it was never asked for"
    )
    requested_visibility: owg_strava_publish_constants.StravaVisibility | None = Field(
        default=None, description="Who the owner asked to see the activity on Strava"
    )
    strava_activity_id: int | None = Field(default=None, description="The Strava activity, once Strava holds it")
    strava_url: str | None = Field(default=None, description="Where Strava shows the activity, once it holds it")
    is_push_pending: bool = Field(default=False, description="Whether an edit is waiting to be pushed to Strava")
    last_error: str | None = Field(default=None, description="Why the upload or the latest push failed")
    requested_at: datetime | None = Field(
        default=None, description="When the sync was asked for, a timezone-aware UTC instant"
    )


class StravaSyncRecord(BaseModel):
    """A stored sync, as the layers of this module hand it to each other; never serialized.

    Attributes:
        activity_id: The synced activity.
        user_id: The activity's owner.
        status: Where the sync is.
        requested_visibility: Who the owner asked to see the activity on Strava.
        strava_activity_id: The Strava activity, once Strava holds it.
        upload_id: The Strava upload being processed.
        uploaded_at: When the file was uploaded.
        attempts: Failed attempts since the last success.
        push_requested_at: When the owner last changed a field not pushed yet.
        pending_fields: The activity columns the owner changed that are not pushed yet.
        last_error: Why the upload or the latest push failed.
        created_at: When the sync was asked for.
    """

    model_config = ConfigDict(from_attributes=True)

    activity_id: uuid.UUID
    user_id: uuid.UUID
    status: owg_strava_publish_constants.SyncStatus
    requested_visibility: owg_strava_publish_constants.StravaVisibility
    strava_activity_id: int | None
    upload_id: int | None
    uploaded_at: datetime | None
    attempts: int
    push_requested_at: datetime | None
    pending_fields: list[str]
    last_error: str | None
    created_at: datetime

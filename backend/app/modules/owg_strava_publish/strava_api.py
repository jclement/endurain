"""The Strava write calls the publishing makes, and how their answers are read.

Each call takes a client authenticated as the athlete; ``strava.integration_service.call_strava_as_user`` supplies it
under the shared rate limit. Nothing here opens a session or logs.
"""

import io
import re
from dataclasses import dataclass
from typing import Any

from stravalib.client import Client as StravaClient
from stravalib.exc import Fault as StravaFault

import modules.owg_strava_publish.constants as owg_strava_publish_constants

#: How Strava names the activity a rejected duplicate upload already is, in the upload's ``error``.
_DUPLICATE_PATTERN = re.compile(r"duplicate of\D*(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class UploadFile:
    """A file to upload and the fields Strava takes with it.

    Attributes:
        data: The file's bytes.
        data_type: Strava's name for its format: ``fit``, ``gpx`` or ``tcx``.
        name: The activity's name.
        description: The activity's description.
        external_id: An identifier of the file Strava keeps on the upload.
        commute: Whether the activity is a commute.
        trainer: Whether the activity was done on a trainer.
        visibility: Who may see the activity on Strava.
    """

    data: bytes
    data_type: str
    name: str
    description: str
    external_id: str
    commute: bool
    trainer: bool
    visibility: owg_strava_publish_constants.StravaVisibility


@dataclass(frozen=True)
class UploadState:
    """Where Strava is with an upload.

    Attributes:
        upload_id: The upload.
        strava_activity_id: The Strava activity, once the upload is processed, or the one it duplicates.
        error: Why Strava refused the upload, unless it duplicates an activity.
        is_duplicate: Whether Strava already held the activity, so the upload created none.
    """

    upload_id: int | None
    strava_activity_id: int | None
    error: str | None
    is_duplicate: bool = False

    @property
    def is_processing(self) -> bool:
        """Whether Strava has not finished with the upload."""
        return self.strava_activity_id is None and self.error is None


def _fault_status(err: Exception) -> int | None:
    """Return the HTTP status of a Strava fault, or ``None`` for any other error."""
    if isinstance(err, StravaFault):
        return getattr(getattr(err, "response", None), "status_code", None)
    return None


def is_unauthorized(err: Exception) -> bool:
    """Whether Strava refused a write with 401: the link lacks ``activity:write``, or its token was revoked.

    Args:
        err: What the call raised.

    Returns:
        True for a 401 answer.
    """
    return _fault_status(err) == 401


def is_client_error(err: Exception) -> bool:
    """Whether Strava refused a call with a 4xx answer, which repeating it does not change.

    Args:
        err: What the call raised.

    Returns:
        True for a 4xx answer other than 429, which the rate limit handles.
    """
    status = _fault_status(err)
    return status is not None and 400 <= status < 500 and status != 429


def _upload_state(answer: dict[str, Any]) -> UploadState:
    """Read Strava's answer about an upload, taking a duplicate for the activity it duplicates.

    Args:
        answer: The upload as Strava returned it.

    Returns:
        The upload's state.
    """
    error = answer.get("error") or None
    activity_id = answer.get("activity_id")
    if error is not None and (duplicate := _DUPLICATE_PATTERN.search(str(error))) is not None:
        return UploadState(
            upload_id=answer.get("id"), strava_activity_id=int(duplicate.group(1)), error=None, is_duplicate=True
        )
    return UploadState(
        upload_id=answer.get("id"),
        strava_activity_id=int(activity_id) if activity_id else None,
        error=str(error) if error is not None else None,
    )


def upload(client: StravaClient, file: UploadFile) -> UploadState:
    """Upload an activity file; Strava processes it after answering.

    The fields go in the multipart form, beside the file. ``visibility`` is sent only when the owner asked for a
    restricted one, so Strava otherwise applies the athlete's default.

    Args:
        client: A client authenticated as the athlete.
        file: The file and its fields.

    Returns:
        The upload's state.
    """
    form: dict[str, Any] = {
        "data_type": file.data_type,
        "name": file.name,
        "description": file.description,
        "external_id": file.external_id,
        "commute": int(file.commute),
        "trainer": int(file.trainer),
    }
    if file.visibility != owg_strava_publish_constants.StravaVisibility.DEFAULT:
        form["visibility"] = file.visibility.value
    return _upload_state(client.protocol.post("/uploads", files={"file": io.BytesIO(file.data)}, data=form))


def get_upload(client: StravaClient, upload_id: int) -> UploadState:
    """Read where Strava is with an upload.

    Args:
        client: A client authenticated as the athlete.
        upload_id: The upload.

    Returns:
        The upload's state.
    """
    return _upload_state(client.protocol.get("/uploads/{upload_id}", upload_id=upload_id))


def update_activity(client: StravaClient, strava_activity_id: int, fields: dict[str, Any]) -> dict[str, Any]:
    """Write fields of a Strava activity.

    Args:
        client: A client authenticated as the athlete.
        strava_activity_id: The Strava activity.
        fields: The fields, as Strava's ``UpdatableActivity`` names them.

    Returns:
        The activity as Strava holds it now.
    """
    return client.protocol.put("/activities/{strava_activity_id}", strava_activity_id=strava_activity_id, body=fields)

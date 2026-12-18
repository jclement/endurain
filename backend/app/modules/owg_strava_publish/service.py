"""Syncing activities to Strava: the owner's request, the scheduled pass that does the Strava work, and the pushes.

A request only stores a pending sync, so no Strava call is made on a request thread. The scheduled pass uploads
the activity's retained original file (or, without one, a TCX file written from the stored activity), polls
Strava until it has processed the upload, then pushes the fields an upload cannot set (sport type, gear,
privacy). The pass reads in one short session, calls Strava with none open, and records the outcome in another, and
it is the only writer of an upload's progress, under the scheduler's lock.

Only the owner's own edits are pushed, and only the fields they changed: a value Endurain derived itself (an import,
a recompute, a merge, a provider gear sync) never overwrites what Strava holds. An upload that created the Strava
activity pushes every field once; one Strava already held as a duplicate keeps its values. Strava is never made more
public than it is: a private activity is pushed as ``only_me``, and a public one sends no visibility at all.
"""

import io
import uuid
from collections.abc import Callable, Collection
from datetime import datetime, timedelta
from typing import Any

import jasil.audit as jasil_audit
import requests
from jasil.providers import ClockProvider, StateProvider, StorageProvider
from sqlalchemy.orm import Session
from stravalib.client import Client as StravaClient

import core.database as core_database
import core.exceptions as core_exceptions
import core.logger as core_logger
import modules.activities.activity.constants as activity_constants
import modules.activities.activity.integration_service as activity_integration
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_export.integration_service as activity_export_integration
import modules.activities.activity_file_import.constants as activity_file_import_constants
import modules.activities.activity_file_import.integration_service as activity_file_import_integration
import modules.activities.activity_file_storage.integration_service as activity_file_storage_integration
import modules.gears.gear.integration_service as gears_integration
import modules.owg_strava_publish.audit_actions as owg_strava_publish_audit_actions
import modules.owg_strava_publish.constants as owg_strava_publish_constants
import modules.owg_strava_publish.crud as owg_strava_publish_crud
import modules.owg_strava_publish.schema as owg_strava_publish_schema
import modules.owg_strava_publish.strava_api as owg_strava_publish_strava_api
import modules.strava.integration_service as strava_integration

logger = core_logger.get_logger(__name__)

_Status = owg_strava_publish_constants.SyncStatus
_Visibility = owg_strava_publish_constants.StravaVisibility

#: Retained file formats Strava accepts as they are.
_UPLOADABLE_FORMATS = frozenset(("fit", "gpx", "tcx"))


def _owned_activity(activity_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> activity_schema.ActivityRead:
    """Return an activity the caller owns.

    Raises:
        NotFoundError: When it does not exist or another user owns it.
    """
    activity = activity_integration.get_activity(activity_id, db)
    if activity is None or activity.user_id != user_id:
        raise core_exceptions.NotFoundError("Activity not found")
    return activity


def _to_read(
    activity: activity_schema.ActivityRead, record: owg_strava_publish_schema.StravaSyncRecord | None
) -> owg_strava_publish_schema.StravaSyncRead:
    """Return an activity's sync as its owner sees it; an activity that came from Strava is synced."""
    strava_activity_id = record.strava_activity_id if record is not None else None
    status = record.status if record is not None else None
    if status != _Status.SYNCED and activity.strava_activity_id is not None:
        status, strava_activity_id = _Status.SYNCED, activity.strava_activity_id
    return owg_strava_publish_schema.StravaSyncRead(
        activity_id=activity.id,
        status=status,
        requested_visibility=record.requested_visibility if record is not None else None,
        strava_activity_id=strava_activity_id,
        strava_url=(
            owg_strava_publish_constants.STRAVA_ACTIVITY_URL.format(strava_activity_id=strava_activity_id)
            if strava_activity_id is not None
            else None
        ),
        is_push_pending=record is not None and record.push_requested_at is not None,
        last_error=record.last_error if record is not None else None,
        requested_at=record.created_at if record is not None else None,
    )


def get_sync(activity_id: uuid.UUID, user_id: uuid.UUID, db: Session) -> owg_strava_publish_schema.StravaSyncRead:
    """Return the caller's activity's Strava sync.

    Args:
        activity_id: The activity.
        user_id: The caller.
        db: Database session.

    Returns:
        The sync.

    Raises:
        NotFoundError: When the activity does not exist or another user owns it.
    """
    activity = _owned_activity(activity_id, user_id, db)
    return _to_read(activity, owg_strava_publish_crud.get_sync(activity_id, db))


def request_sync(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    request: owg_strava_publish_schema.StravaSyncRequest,
    db: Session,
) -> owg_strava_publish_schema.StravaSyncRead:
    """Ask for the caller's activity to be synced to Strava; the scheduled pass uploads it.

    A sync that is pending, uploading or done, and an activity that came from Strava, are left as they are. A
    failed sync starts over.

    Args:
        activity_id: The activity.
        user_id: The caller.
        request: Who may see the activity on Strava.
        db: Database session.

    Returns:
        The sync.

    Raises:
        NotFoundError: When the activity does not exist or another user owns it.
        InvalidInputError: When the activity is a leg of a multisport activity.
    """
    activity = _owned_activity(activity_id, user_id, db)
    if activity.parent_activity_id is not None:
        raise core_exceptions.InvalidInputError("A leg of a multisport activity is synced with its activity")
    record = owg_strava_publish_crud.get_sync(activity_id, db)
    if activity.strava_activity_id is not None or (record is not None and record.status != _Status.FAILED):
        logger.debug("Strava sync already requested", extra=core_logger.context(activity_id=activity_id))
        return _to_read(activity, record)
    record = owg_strava_publish_crud.request_upload(activity_id, user_id, request.visibility, db)
    jasil_audit.stage(
        db,
        owg_strava_publish_audit_actions.SYNC_REQUEST,
        target_type="activity",
        target_id=str(activity_id),
        target_owner_id=str(user_id),
        details=owg_strava_publish_audit_actions.SyncRequestDetails(visibility=request.visibility),
    )
    db.commit()
    logger.info(
        "Strava sync requested",
        extra=core_logger.context(activity_id=activity_id, user_id=user_id, visibility=request.visibility.value),
    )
    return _to_read(activity, record)


def request_push(activity_id: uuid.UUID, changed_fields: list[str], source: str, now: datetime, db: Session) -> bool:
    """Record the pushed fields the owner changed, for the scheduled pass to push.

    Only the owner's own edits count (``constants.USER_EDIT_SOURCES``): a change Endurain made itself (an import, a
    recompute, a merge, a provider gear sync) is never pushed. An activity that came from Strava gets its synced row on
    the owner's first such edit, and only the fields they changed are pushed, so the values Strava holds for the others
    stay. An upload still in flight keeps the fields for when Strava holds the activity.

    Args:
        activity_id: The changed activity.
        changed_fields: The columns the change wrote.
        source: Who made the change, as the event names it.
        now: When the change was seen.
        db: Database session.

    Returns:
        Whether a push was asked for.
    """
    fields = owg_strava_publish_constants.PUSHED_FIELDS.intersection(changed_fields)
    if not fields or source not in owg_strava_publish_constants.USER_EDIT_SOURCES:
        logger.debug(
            "Activity change is not an owner's edit of a pushed field",
            extra=core_logger.context(activity_id=activity_id, source=source),
        )
        return False
    record = owg_strava_publish_crud.get_sync(activity_id, db)
    if record is not None and record.status != _Status.FAILED:
        owg_strava_publish_crud.add_pending_fields(activity_id, fields, now, db)
    else:
        activity = activity_integration.get_activity(activity_id, db)
        if activity is None or activity.user_id is None or activity.strava_activity_id is None:
            logger.debug("Changed activity is not on Strava", extra=core_logger.context(activity_id=activity_id))
            return False
        if record is None:
            owg_strava_publish_crud.adopt_synced(
                activity_id, activity.user_id, activity.strava_activity_id, fields, now, db
            )
        else:
            owg_strava_publish_crud.mark_synced(activity_id, activity.strava_activity_id, fields, now, db)
    db.commit()
    logger.debug("Strava push requested", extra=core_logger.context(activity_id=activity_id, fields=sorted(fields)))
    return True


def _strava_fields(activity: activity_schema.ActivityRead, fields: Collection[str], db: Session) -> dict[str, Any]:
    """Return the given activity columns as a Strava update names them.

    ``activity_type`` is Strava's sport type with its commute and trainer flags. The gear is the Endurain gear's Strava
    gear, cleared when the activity has no gear and left out when its gear is not on Strava. ``visibility`` is sent
    only for a private activity, as ``only_me``, so Strava is never made more public.

    Args:
        activity: The activity.
        fields: The activity columns to send.
        db: Database session.
    """
    strava_fields: dict[str, Any] = {}
    if "name" in fields:
        strava_fields["name"] = activity.name
    if "description" in fields:
        strava_fields["description"] = activity.description or ""
    if "activity_type" in fields:
        activity_type = activity.activity_type.stored
        strava_fields["commute"] = activity_type in owg_strava_publish_constants.COMMUTE_TYPES
        strava_fields["trainer"] = activity_type in owg_strava_publish_constants.TRAINER_TYPES
        if (sport_type := owg_strava_publish_constants.SPORT_TYPES.get(activity_type)) is not None:
            strava_fields["sport_type"] = sport_type
    if "gear_id" in fields:
        if activity.gear_id is None:
            strava_fields["gear_id"] = owg_strava_publish_constants.STRAVA_NO_GEAR
        elif activity.user_id is not None:
            gear = gears_integration.get_gear_user_by_id(activity.user_id, activity.gear_id, db)
            if gear is not None and gear.strava_gear_id is not None:
                strava_fields["gear_id"] = gear.strava_gear_id
    if "visibility" in fields and activity.visibility == activity_constants.ActivityVisibility.PRIVATE:
        strava_fields["visibility"] = owg_strava_publish_constants.STRAVA_PRIVATE_VISIBILITY
    return strava_fields


def _retry_at(now: datetime, attempts: int) -> datetime:
    """Return when to try again after the given number of failed attempts, doubling each time up to the cap."""
    seconds = owg_strava_publish_constants.RETRY_BASE_SECONDS * 2 ** min(attempts - 1, 16)
    return now + timedelta(seconds=min(seconds, owg_strava_publish_constants.RETRY_MAX_SECONDS))


class _NotLinkedError(core_exceptions.DependencyFailedError):
    """Raised when the owner's Strava account is not linked."""


def _error_message(err: Exception) -> str:
    """Return what the owner is told about a failed Strava call."""
    if isinstance(err, _NotLinkedError):
        return str(err)
    if owg_strava_publish_strava_api.is_unauthorized(err):
        return owg_strava_publish_constants.MISSING_WRITE_SCOPE_ERROR
    return f"Strava sync failed: {err}"


def _call[T](
    record: owg_strava_publish_schema.StravaSyncRecord, call: Callable[[StravaClient], T], state: StateProvider
) -> T:
    """Make one Strava call as the sync's owner.

    Raises:
        _NotLinkedError: When the owner's Strava account is not linked.
    """
    result = strava_integration.call_strava_as_user(record.user_id, call, state)
    if result is None:
        raise _NotLinkedError(owg_strava_publish_constants.NOT_LINKED_ERROR)
    return result


def _upload_file(activity: activity_schema.ActivityRead, storage: StorageProvider) -> tuple[str, bytes]:
    """Return the file to upload: the retained original when Strava reads its format, else TCX written from it.

    Opens its own short sessions; none is open while storage is read or the file is written.
    """
    with core_database.SessionLocal() as db:
        ref = activity_file_storage_integration.get_activity_file_ref(activity.id, db)
    stored = activity_file_storage_integration.read_file(activity.id, ref, storage)
    if stored is not None and (data_type := stored[0].removeprefix(".").lower()) in _UPLOADABLE_FORMATS:
        return data_type, stored[1]
    with core_database.SessionLocal() as db:
        sessions = activity_export_integration.list_stored_sessions(activity, db)
    target = io.BytesIO()
    activity_file_import_integration.encode_stored_activity(
        activity_file_import_constants.ExportFormat.TCX, activity, sessions, target
    )
    return activity_file_import_constants.ExportFormat.TCX.value, target.getvalue()


def _record_upload_state(
    record: owg_strava_publish_schema.StravaSyncRecord, upload: owg_strava_publish_strava_api.UploadState, now: datetime
) -> None:
    """Store what Strava answered about an upload."""
    with core_database.SessionLocal() as db:
        if upload.strava_activity_id is not None:
            # An activity this upload created takes every field; one Strava already held keeps its own values.
            fields = () if upload.is_duplicate else owg_strava_publish_constants.PUSHED_FIELDS
            owg_strava_publish_crud.mark_synced(record.activity_id, upload.strava_activity_id, fields, now, db)
            message = "Activity synced to Strava"
        elif upload.error is not None:
            owg_strava_publish_crud.mark_failed(record.activity_id, f"Strava refused the upload: {upload.error}", db)
            message = "Strava refused an upload"
        elif upload.upload_id is not None and record.status == _Status.PENDING:
            owg_strava_publish_crud.mark_uploading(record.activity_id, upload.upload_id, now, db)
            message = "Activity uploaded to Strava"
        elif record.uploaded_at is not None and now - record.uploaded_at > timedelta(
            seconds=owg_strava_publish_constants.UPLOAD_PROCESSING_TIMEOUT_SECONDS
        ):
            owg_strava_publish_crud.mark_failed(record.activity_id, "Strava did not finish processing the upload", db)
            message = "Strava upload timed out"
        else:
            logger.debug(
                "Strava is still processing an upload", extra=core_logger.context(activity_id=record.activity_id)
            )
            return
        db.commit()
    logger.info(message, extra=core_logger.context(activity_id=record.activity_id, user_id=record.user_id))


def _upload(
    record: owg_strava_publish_schema.StravaSyncRecord, state: StateProvider, storage: StorageProvider, now: datetime
) -> None:
    """Upload a pending sync's file, or link it to the Strava activity it came from in the meantime."""
    with core_database.SessionLocal() as db:
        activity = activity_integration.get_activity(record.activity_id, db)
        if activity is None:
            return
        if activity.strava_activity_id is not None:
            owg_strava_publish_crud.mark_synced(record.activity_id, activity.strava_activity_id, (), now, db)
            db.commit()
            logger.info(
                "Pending Strava sync linked to the Strava activity it came from",
                extra=core_logger.context(activity_id=record.activity_id, user_id=record.user_id),
            )
            return
        fields = _strava_fields(activity, owg_strava_publish_constants.PUSHED_FIELDS, db)
    data_type, data = _upload_file(activity, storage)
    visibility = (
        _Visibility.ONLY_ME
        if activity.visibility == activity_constants.ActivityVisibility.PRIVATE
        else record.requested_visibility
    )
    file = owg_strava_publish_strava_api.UploadFile(
        data=data,
        data_type=data_type,
        name=fields["name"],
        description=fields["description"],
        external_id=str(activity.id),
        commute=fields["commute"],
        trainer=fields["trainer"],
        visibility=visibility,
    )
    upload = _call(record, lambda client: owg_strava_publish_strava_api.upload(client, file), state)
    _record_upload_state(record, upload, now)


def _poll(record: owg_strava_publish_schema.StravaSyncRecord, state: StateProvider, now: datetime) -> None:
    """Ask Strava whether it has processed an upload."""
    upload_id = record.upload_id
    if upload_id is None:
        raise core_exceptions.ProcessingError("An uploading sync has no upload")
    upload = _call(record, lambda client: owg_strava_publish_strava_api.get_upload(client, upload_id), state)
    _record_upload_state(record, upload, now)


def _push(record: owg_strava_publish_schema.StravaSyncRecord, state: StateProvider) -> None:
    """Push the fields the owner changed of a synced activity; nothing when none of them maps to a Strava value."""
    strava_activity_id = record.strava_activity_id
    with core_database.SessionLocal() as db:
        activity = activity_integration.get_activity(record.activity_id, db)
        if activity is None or strava_activity_id is None:
            return
        fields = _strava_fields(activity, record.pending_fields, db)
    if fields:
        _call(
            record,
            lambda client: owg_strava_publish_strava_api.update_activity(client, strava_activity_id, fields),
            state,
        )
        logger.info(
            "Activity pushed to Strava",
            extra=core_logger.context(activity_id=record.activity_id, fields=sorted(record.pending_fields)),
        )
    with core_database.SessionLocal() as db:
        owg_strava_publish_crud.mark_pushed(record.activity_id, record.push_requested_at, db)
        db.commit()


def _record_failure(record: owg_strava_publish_schema.StravaSyncRecord, err: Exception, now: datetime) -> None:
    """Store a failed attempt: wait for a rate limit, retry with backoff, or give a failing upload up."""
    with core_database.SessionLocal() as db:
        if isinstance(err, core_exceptions.TooManyRequestsError):
            retry_at = err.retry_at or _retry_at(now, 1)
            owg_strava_publish_crud.defer(record.activity_id, retry_at, db, attempts=record.attempts, error=None)
        elif record.status == _Status.PENDING and (
            isinstance(err, _NotLinkedError)
            or owg_strava_publish_strava_api.is_client_error(err)
            or record.attempts + 1 >= owg_strava_publish_constants.MAX_UPLOAD_ATTEMPTS
        ):
            owg_strava_publish_crud.mark_failed(record.activity_id, _error_message(err), db)
        else:
            attempts = record.attempts + 1
            owg_strava_publish_crud.defer(
                record.activity_id, _retry_at(now, attempts), db, attempts=attempts, error=_error_message(err)
            )
        db.commit()
    logger.warning(
        "Strava sync attempt failed",
        extra=core_logger.context(activity_id=record.activity_id, user_id=record.user_id, status=record.status),
        exc_info=err,
    )


def process_due(state: StateProvider, storage: StorageProvider, clock: ClockProvider) -> None:
    """Work on the syncs that are due: upload, poll, or push; record each failure on its own sync.

    Args:
        state: The platform state provider, which holds Strava's rate limits.
        storage: The blob-storage provider, which holds the retained files.
        clock: The platform clock.
    """
    now = clock.now()
    with core_database.SessionLocal() as db:
        due = owg_strava_publish_crud.list_due(now, owg_strava_publish_constants.PROCESS_BATCH_SIZE, db)
    for record in due:
        try:
            if record.status == _Status.PENDING:
                _upload(record, state, storage, now)
            elif record.status == _Status.UPLOADING:
                _poll(record, state, now)
            else:
                _push(record, state)
        except (core_exceptions.DomainError, requests.RequestException) as err:
            _record_failure(record, err, now)

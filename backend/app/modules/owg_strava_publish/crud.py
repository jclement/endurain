"""Persistence of the activities' Strava syncs. Every write stages; the caller commits."""

import uuid
from datetime import datetime

from sqlalchemy import and_, case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

import modules.owg_strava_publish.constants as owg_strava_publish_constants
import modules.owg_strava_publish.models as owg_strava_publish_models
import modules.owg_strava_publish.schema as owg_strava_publish_schema
import modules.owg_strava_publish.serializers as owg_strava_publish_serializers

_Model = owg_strava_publish_models.StravaSync
_Status = owg_strava_publish_constants.SyncStatus


def get_sync(activity_id: uuid.UUID, db: Session) -> owg_strava_publish_schema.StravaSyncRecord | None:
    """Return an activity's sync.

    Args:
        activity_id: The activity.
        db: Database session.

    Returns:
        The sync, or ``None`` when none was stored.
    """
    row = db.execute(select(_Model).where(_Model.activity_id == activity_id)).scalar_one_or_none()
    return None if row is None else owg_strava_publish_serializers.to_record(row)


def request_upload(
    activity_id: uuid.UUID,
    user_id: uuid.UUID,
    visibility: owg_strava_publish_constants.StravaVisibility,
    db: Session,
) -> owg_strava_publish_schema.StravaSyncRecord:
    """Stage a pending sync, or start a failed one over; any other stored sync is left as it is.

    Args:
        activity_id: The activity.
        user_id: The activity's owner.
        visibility: Who may see the activity on Strava.
        db: Database session.

    Returns:
        The sync as it is stored now.
    """
    restart = {
        "status": _Status.PENDING.value,
        "requested_visibility": visibility.value,
        "upload_id": None,
        "uploaded_at": None,
        "attempts": 0,
        "next_attempt_at": None,
        "last_error": None,
        "updated_at": func.now(),
    }
    stmt = insert(_Model).values(
        activity_id=activity_id,
        user_id=user_id,
        status=_Status.PENDING.value,
        requested_visibility=visibility.value,
        attempts=0,
    )
    db.execute(
        stmt.on_conflict_do_update(
            index_elements=["activity_id"], set_=restart, where=_Model.status == _Status.FAILED.value
        )
    )
    db.flush()
    row = db.execute(select(_Model).where(_Model.activity_id == activity_id)).scalar_one()
    return owg_strava_publish_serializers.to_record(row)


def adopt_synced(
    activity_id: uuid.UUID, user_id: uuid.UUID, strava_activity_id: int, push_requested_at: datetime, db: Session
) -> None:
    """Stage a synced row for an activity Strava already holds, unless the activity has a sync.

    Args:
        activity_id: The activity.
        user_id: The activity's owner.
        strava_activity_id: The Strava activity it came from.
        push_requested_at: When the change to push happened.
        db: Database session.
    """
    db.execute(
        insert(_Model)
        .values(
            activity_id=activity_id,
            user_id=user_id,
            status=_Status.SYNCED.value,
            requested_visibility=owg_strava_publish_constants.StravaVisibility.DEFAULT.value,
            strava_activity_id=strava_activity_id,
            attempts=0,
            push_requested_at=push_requested_at,
        )
        .on_conflict_do_nothing(index_elements=["activity_id"])
    )
    db.flush()


def request_push(activity_id: uuid.UUID, requested_at: datetime, db: Session) -> None:
    """Stage that a synced activity has a change to push.

    Args:
        activity_id: The activity.
        requested_at: When the change happened.
        db: Database session.
    """
    db.execute(
        update(_Model)
        .where(_Model.activity_id == activity_id, _Model.status == _Status.SYNCED.value)
        .values(push_requested_at=requested_at)
        .execution_options(synchronize_session=False)
    )
    db.flush()


def list_due(now: datetime, limit: int, db: Session) -> list[owg_strava_publish_schema.StravaSyncRecord]:
    """Return the syncs with work due: an upload to make or poll, or a change to push.

    Args:
        now: The current time.
        limit: The most to return.
        db: Database session.

    Returns:
        The due syncs, the longest waiting first.
    """
    rows = db.execute(
        select(_Model)
        .where(
            or_(
                _Model.status.in_((_Status.PENDING.value, _Status.UPLOADING.value)),
                and_(_Model.status == _Status.SYNCED.value, _Model.push_requested_at.is_not(None)),
            ),
            or_(_Model.next_attempt_at.is_(None), _Model.next_attempt_at <= now),
        )
        .order_by(_Model.updated_at, _Model.activity_id)
        .limit(limit)
    ).scalars()
    return [owg_strava_publish_serializers.to_record(row) for row in rows]


def list_synced_after(
    after: uuid.UUID | None, limit: int, db: Session
) -> list[owg_strava_publish_schema.StravaSyncRecord]:
    """Return one page of the synced activities with nothing waiting to be pushed, in activity id order.

    Args:
        after: The last activity id of the previous page, or ``None`` for the first.
        limit: The page size.
        db: Database session.

    Returns:
        The page.
    """
    stmt = select(_Model).where(_Model.status == _Status.SYNCED.value, _Model.push_requested_at.is_(None))
    if after is not None:
        stmt = stmt.where(_Model.activity_id > after)
    rows = db.execute(stmt.order_by(_Model.activity_id).limit(limit)).scalars()
    return [owg_strava_publish_serializers.to_record(row) for row in rows]


def _update(activity_id: uuid.UUID, db: Session, **values: object) -> None:
    """Stage new values of one sync."""
    db.execute(
        update(_Model)
        .where(_Model.activity_id == activity_id)
        .values(**values, updated_at=func.now())
        .execution_options(synchronize_session=False)
    )
    db.flush()


def mark_uploading(activity_id: uuid.UUID, upload_id: int, uploaded_at: datetime, db: Session) -> None:
    """Stage that a sync's file was uploaded and Strava is processing it.

    Args:
        activity_id: The activity.
        upload_id: Strava's upload.
        uploaded_at: When it was uploaded.
        db: Database session.
    """
    _update(
        activity_id,
        db,
        status=_Status.UPLOADING.value,
        upload_id=upload_id,
        uploaded_at=uploaded_at,
        attempts=0,
        next_attempt_at=None,
        last_error=None,
    )


def mark_synced(activity_id: uuid.UUID, strava_activity_id: int, push_requested_at: datetime, db: Session) -> None:
    """Stage that Strava holds a synced activity, with every field still to push.

    Args:
        activity_id: The activity.
        strava_activity_id: The Strava activity.
        push_requested_at: When the fields were last known to change: now.
        db: Database session.
    """
    _update(
        activity_id,
        db,
        status=_Status.SYNCED.value,
        strava_activity_id=strava_activity_id,
        upload_id=None,
        attempts=0,
        next_attempt_at=None,
        last_error=None,
        push_requested_at=push_requested_at,
    )


def mark_failed(activity_id: uuid.UUID, error: str, db: Session) -> None:
    """Stage that an upload failed for good.

    Args:
        activity_id: The activity.
        error: Why, for the owner.
        db: Database session.
    """
    _update(
        activity_id,
        db,
        status=_Status.FAILED.value,
        upload_id=None,
        next_attempt_at=None,
        last_error=error[: owg_strava_publish_constants.ERROR_MAX_LENGTH],
    )


def defer(activity_id: uuid.UUID, next_attempt_at: datetime, db: Session, *, attempts: int, error: str | None) -> None:
    """Stage that a sync's work is tried again later.

    Args:
        activity_id: The activity.
        next_attempt_at: When to try again.
        db: Database session.
        attempts: The failed attempts so far.
        error: Why the attempt failed, for the owner; ``None`` to keep what is stored.
    """
    values: dict[str, object] = {"next_attempt_at": next_attempt_at, "attempts": attempts}
    if error is not None:
        values["last_error"] = error[: owg_strava_publish_constants.ERROR_MAX_LENGTH]
    _update(activity_id, db, **values)


def mark_pushed(activity_id: uuid.UUID, pushed_hash: str, seen_push_requested_at: datetime | None, db: Session) -> None:
    """Stage that the fields were pushed, keeping a change that arrived after they were read.

    Args:
        activity_id: The activity.
        pushed_hash: Hash of the pushed fields.
        seen_push_requested_at: The change time the push was made for.
        db: Database session.
    """
    _update(
        activity_id,
        db,
        last_pushed_hash=pushed_hash,
        attempts=0,
        next_attempt_at=None,
        last_error=None,
        push_requested_at=case(
            (_Model.push_requested_at == seen_push_requested_at, None), else_=_Model.push_requested_at
        ),
    )

"""SQLAlchemy ORM model of an activity's Strava sync."""

import uuid
from datetime import datetime

from sqlalchemy import BigInteger, CheckConstraint, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

import modules.owg_strava_publish.constants as owg_strava_publish_constants
from core.database import Base, TimestampMixin


class StravaSync(Base, TimestampMixin):
    """One activity's sync to Strava, from the owner's request on.

    Attributes:
        activity_id: The synced activity, also the primary key: an activity is synced once.
        user_id: The activity's owner.
        status: Where the sync is.
        requested_visibility: Who the owner asked to see the activity on Strava.
        strava_activity_id: The Strava activity, once Strava holds it.
        upload_id: The Strava upload being processed.
        uploaded_at: When the file was uploaded.
        attempts: Failed attempts since the last success.
        next_attempt_at: Earliest time the pass works on the sync again; null for at once.
        push_requested_at: When a pushed field last changed and was not pushed yet; null when Strava is in step.
        last_pushed_hash: Hash of the fields last pushed to Strava; null before the first push.
        last_error: Why the upload, or the latest push, failed; null when it did not.
    """

    __tablename__ = "owg_strava_sync"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'uploading', 'synced', 'failed')", name="ck_owg_strava_sync_status"),
        CheckConstraint(
            "requested_visibility IN ('default', 'followers_only', 'only_me')",
            name="ck_owg_strava_sync_requested_visibility",
        ),
    )

    activity_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("activities.id", ondelete="CASCADE"),
        primary_key=True,
        comment="The synced activity",
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="The activity's owner",
    )
    status: Mapped[str] = mapped_column(
        String(length=20),
        nullable=False,
        default=owg_strava_publish_constants.SyncStatus.PENDING.value,
        comment="Sync status: pending, uploading, synced or failed",
    )
    requested_visibility: Mapped[str] = mapped_column(
        String(length=20),
        nullable=False,
        default=owg_strava_publish_constants.StravaVisibility.DEFAULT.value,
        comment="Strava visibility the owner asked for: default, followers_only or only_me",
    )
    strava_activity_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, comment="The Strava activity, once Strava holds it"
    )
    upload_id: Mapped[int | None] = mapped_column(
        BigInteger, nullable=True, comment="The Strava upload being processed"
    )
    uploaded_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, comment="When the file was uploaded to Strava"
    )
    attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="Failed attempts since the last success"
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        index=True,
        comment="Earliest time the sync is worked on again; null for at once",
    )
    push_requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
        comment="When a pushed field changed without being pushed yet; null when Strava is in step",
    )
    last_pushed_hash: Mapped[str | None] = mapped_column(
        String(length=64), nullable=True, comment="SHA-256 of the fields last pushed to Strava"
    )
    last_error: Mapped[str | None] = mapped_column(
        String(length=owg_strava_publish_constants.ERROR_MAX_LENGTH),
        nullable=True,
        comment="Why the upload or the latest push failed",
    )

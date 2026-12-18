"""Add the owg fork's Strava sync of an activity

``owg_strava_sync`` holds one row per activity its owner asked to sync to Strava, and per activity that came from
Strava once its owner edited a pushed field: where the upload is, the Strava activity it became, and the fields the
owner changed that are not pushed yet. The row cascades with the activity and its owner. Upstream tables are not
changed.

The downgrade drops the table.

Revision ID: e3a9c27d5f18
Revises: c4b7a61104f5
Create Date: 2026-12-18 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "e3a9c27d5f18"
down_revision: str | None = "c4b7a61104f5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Create ``owg_strava_sync`` and its indexes."""
    op.create_table(
        "owg_strava_sync",
        sa.Column(
            "activity_id",
            sa.Uuid(),
            sa.ForeignKey("activities.id", ondelete="CASCADE"),
            nullable=False,
            comment="The synced activity",
        ),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="The activity's owner",
        ),
        sa.Column(
            "status", sa.String(length=20), nullable=False, comment="Sync status: pending, uploading, synced or failed"
        ),
        sa.Column(
            "requested_visibility",
            sa.String(length=20),
            nullable=False,
            comment="Strava visibility the owner asked for: default, followers_only or only_me",
        ),
        sa.Column(
            "strava_activity_id", sa.BigInteger(), nullable=True, comment="The Strava activity, once Strava holds it"
        ),
        sa.Column("upload_id", sa.BigInteger(), nullable=True, comment="The Strava upload being processed"),
        sa.Column(
            "uploaded_at", sa.DateTime(timezone=True), nullable=True, comment="When the file was uploaded to Strava"
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, comment="Failed attempts since the last success"),
        sa.Column(
            "next_attempt_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="Earliest time the sync is worked on again; null for at once",
        ),
        sa.Column(
            "push_requested_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="When the owner last changed a field not pushed yet; null when nothing waits",
        ),
        sa.Column(
            "pending_fields",
            sa.ARRAY(sa.String(length=32)),
            server_default=sa.text("'{}'"),
            nullable=False,
            comment="Activity columns the owner changed that are not pushed to Strava yet",
        ),
        sa.Column(
            "last_error", sa.String(length=500), nullable=True, comment="Why the upload or the latest push failed"
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("activity_id"),
        sa.CheckConstraint("status IN ('pending', 'uploading', 'synced', 'failed')", name="ck_owg_strava_sync_status"),
        sa.CheckConstraint(
            "requested_visibility IN ('default', 'followers_only', 'only_me')",
            name="ck_owg_strava_sync_requested_visibility",
        ),
    )
    op.create_index("ix_owg_strava_sync_user_id", "owg_strava_sync", ["user_id"])
    op.create_index("ix_owg_strava_sync_next_attempt_at", "owg_strava_sync", ["next_attempt_at"])


def downgrade() -> None:
    """Drop ``owg_strava_sync``."""
    op.drop_table("owg_strava_sync")

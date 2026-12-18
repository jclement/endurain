"""owg: unicycle default gear, the watch activity profile of an activity, and the watch profile rules

The owg fork adds two activity types, unicycle (9000) and mountain unicycle (9001). An activity type is an integer
column with no constraint, so they need no schema of their own; each gets a default-gear column on
``users_default_gear``, as every other type with gear has.

``activities.sport_profile_name`` holds the name of the watch activity profile a FIT file was recorded with (its
session's ``sport_profile_name``), NULL for every activity that exists before this revision and for any not imported
from a FIT file that names one.

``owg_profile_rules`` holds each user's rules that give an imported activity a type and gear from that profile name,
one rule per user and name, compared case-insensitively through the ``case_insensitive`` collation.

The downgrade drops the table and the columns and loses their data. An activity stored with a unicycle type keeps it:
a release without the fork's types cannot read such an activity, so convert them first.

Revision ID: c4b7a61104f5
Revises: a7d3e91c5b20
Create Date: 2026-12-18 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c4b7a61104f5"
down_revision: str | None = "a7d3e91c5b20"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Each new default-gear column and its comment.
_DEFAULT_GEAR_COLUMNS = (
    ("unicycle_gear_id", "Gear ID that the default unicycle activity type belongs"),
    ("mountain_unicycle_gear_id", "Gear ID that the default mountain unicycle activity type belongs"),
)


def upgrade() -> None:
    """Add the default-gear columns, ``activities.sport_profile_name`` and ``owg_profile_rules``."""
    for column, comment in _DEFAULT_GEAR_COLUMNS:
        op.add_column(
            "users_default_gear",
            sa.Column(
                column,
                sa.Uuid(),
                sa.ForeignKey("gear.id", name=f"users_default_gear_{column}_fkey", ondelete="SET NULL"),
                nullable=True,
                comment=comment,
            ),
        )
        op.create_index(f"ix_users_default_gear_{column}", "users_default_gear", [column])
    op.add_column(
        "activities",
        sa.Column(
            "sport_profile_name",
            sa.String(length=250),
            nullable=True,
            comment="Watch activity profile the activity was recorded with (FIT session sport_profile_name)",
        ),
    )
    op.create_table(
        "owg_profile_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            comment="User ID that the rule belongs",
        ),
        sa.Column(
            "profile_name",
            sa.String(length=250),
            nullable=False,
            comment="Watch activity profile name the rule matches, case-insensitively",
        ),
        sa.Column(
            "activity_type",
            sa.Integer(),
            nullable=True,
            comment="Activity type an activity recorded with the profile takes; NULL keeps the file's",
        ),
        sa.Column(
            "gear_id",
            sa.Uuid(),
            sa.ForeignKey("gear.id", ondelete="SET NULL"),
            nullable=True,
            comment="Gear an activity recorded with the profile takes; NULL leaves the gear to the usual defaults",
        ),
        sa.Column(
            "version",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When the rule was created",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_owg_profile_rules_user_id", "owg_profile_rules", ["user_id"])
    op.create_index("ix_owg_profile_rules_gear_id", "owg_profile_rules", ["gear_id"])
    op.execute(
        sa.text(
            "CREATE UNIQUE INDEX uq_owg_profile_rules_user_profile_name "
            "ON owg_profile_rules (user_id, (profile_name COLLATE case_insensitive))"
        )
    )


def downgrade() -> None:
    """Drop ``owg_profile_rules``, ``activities.sport_profile_name`` and the default-gear columns."""
    op.drop_table("owg_profile_rules")
    op.drop_column("activities", "sport_profile_name")
    for column, _comment in _DEFAULT_GEAR_COLUMNS:
        op.drop_index(f"ix_users_default_gear_{column}", table_name="users_default_gear")
        op.drop_column("users_default_gear", column)

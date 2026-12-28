"""Add the owg fork's switch for a provider's automatic activity import

``users_integrations`` gets one flag per provider, on for every user, so nothing changes until a user turns it off.

The downgrade drops the flags.

Revision ID: b6d18e4f2a97
Revises: e3a9c27d5f18
Create Date: 2026-12-27 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b6d18e4f2a97"
down_revision: str | None = "e3a9c27d5f18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

#: Each new column and its comment.
_COLUMNS = (
    ("strava_import_activities", "Whether new Strava activities are imported automatically"),
    ("garminconnect_import_activities", "Whether new Garmin Connect activities are imported automatically"),
)


def upgrade() -> None:
    """Add the flags, on."""
    for column, comment in _COLUMNS:
        op.add_column(
            "users_integrations",
            sa.Column(column, sa.Boolean(), server_default=sa.true(), nullable=False, comment=comment),
        )


def downgrade() -> None:
    """Drop the flags."""
    for column, _comment in _COLUMNS:
        op.drop_column("users_integrations", column)

"""Watch profile rule database models."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, func
from sqlalchemy.orm import Mapped, mapped_column

from core.database import Base


class UsersWatchProfileRule(Base):
    """A user's rule giving an imported activity a type and gear from its watch activity profile.

    Attributes:
        id: Primary key, a random UUID.
        user_id: Foreign key to users table.
        profile_name: Watch activity profile name the rule matches, case-insensitively.
        activity_type: Stored activity type an activity recorded with the profile takes; ``None`` keeps the file's.
        gear_id: Gear an activity recorded with the profile takes; ``None`` leaves the gear to the usual defaults.
        version: Optimistic-concurrency counter.
        created_at: When the rule was created.
    """

    __tablename__ = "owg_profile_rules"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="User ID that the rule belongs",
    )
    profile_name: Mapped[str] = mapped_column(
        String(length=250),
        nullable=False,
        comment="Watch activity profile name the rule matches, case-insensitively",
    )
    activity_type: Mapped[int | None] = mapped_column(
        nullable=True,
        comment="Activity type an activity recorded with the profile takes; NULL keeps the file's",
    )
    gear_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("gear.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
        comment="Gear an activity recorded with the profile takes; NULL leaves the gear to the usual defaults",
    )

    version: Mapped[int] = mapped_column(
        nullable=False,
        server_default="1",
        default=1,
        comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
    )

    # SQLAlchemy bumps ``version`` on each ORM flush and adds it to the UPDATE's
    # WHERE clause, raising StaleDataError when the row moved underneath.
    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        comment="When the rule was created",
    )


#: One rule per user and profile name, compared case-insensitively. The migrated index is on
#: ``(user_id, profile_name COLLATE case_insensitive)``; PostgreSQL stores a collated column as a plain key column and
#: Alembic reflects it without the collation, so the metadata names the columns, which is what autogenerate compares.
#: Queries name the collation themselves (``core.sanitization.CASE_INSENSITIVE_COLLATION``).
Index(
    "uq_owg_profile_rules_user_profile_name",
    UsersWatchProfileRule.user_id,
    UsersWatchProfileRule.profile_name,
    unique=True,
)

"""The owg Strava sync revision creates ``owg_strava_sync`` on the unicycle revision, and its downgrade drops it."""

import sqlalchemy as sa

from tests._helpers import alembic_chain

_PREVIOUS_HEAD = "c4b7a61104f5"
_REVISION = "e3a9c27d5f18"


def _tables(upgrade_db) -> set[str]:
    return set(sa.inspect(upgrade_db).get_table_names())


def test_the_upgrade_creates_the_table_with_its_cascading_keys(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _PREVIOUS_HEAD)
    assert "owg_strava_sync" not in _tables(upgrade_db)

    alembic_chain.upgrade(upgrade_db, _REVISION)

    inspector = sa.inspect(upgrade_db)
    assert inspector.get_pk_constraint("owg_strava_sync")["constrained_columns"] == ["activity_id"]
    foreign_keys = {key["referred_table"]: key for key in inspector.get_foreign_keys("owg_strava_sync")}
    assert foreign_keys["activities"]["options"]["ondelete"] == "CASCADE"
    assert foreign_keys["users"]["options"]["ondelete"] == "CASCADE"
    assert all(
        column["comment"]
        for column in inspector.get_columns("owg_strava_sync")
        if column["name"] not in {"created_at", "updated_at"}
    )


def test_the_downgrade_drops_the_table(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _REVISION)

    alembic_chain.downgrade(upgrade_db, _PREVIOUS_HEAD)

    assert "owg_strava_sync" not in _tables(upgrade_db)

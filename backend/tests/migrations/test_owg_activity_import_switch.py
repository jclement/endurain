"""The owg import switch revision adds the two flags, on, and its downgrade drops them."""

import sqlalchemy as sa

from tests._helpers import alembic_chain

_PREVIOUS_HEAD = "e3a9c27d5f18"
_REVISION = "b6d18e4f2a97"
_COLUMNS = {"strava_import_activities", "garminconnect_import_activities"}


def _flags(upgrade_db) -> dict[str, dict]:
    columns = sa.inspect(upgrade_db).get_columns("users_integrations")
    return {column["name"]: column for column in columns if column["name"] in _COLUMNS}


def test_the_upgrade_adds_the_flags_on_and_the_downgrade_drops_them(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _PREVIOUS_HEAD)
    assert _flags(upgrade_db) == {}

    alembic_chain.upgrade(upgrade_db, _REVISION)

    flags = _flags(upgrade_db)
    assert set(flags) == _COLUMNS
    assert all(flag["default"] == "true" and not flag["nullable"] and flag["comment"] for flag in flags.values())

    alembic_chain.downgrade(upgrade_db, _PREVIOUS_HEAD)
    assert _flags(upgrade_db) == {}

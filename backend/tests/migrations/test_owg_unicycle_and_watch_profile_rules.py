"""The owg unicycle revision adds the unicycle default-gear columns, the activity's watch profile name and the watch
profile rules table, matching rule names case-insensitively, and its downgrade drops them all."""

import pytest
import sqlalchemy as sa

from tests._helpers import alembic_chain

_PREVIOUS_HEAD = "a7d3e91c5b20"
_REVISION = "c4b7a61104f5"
_USER = "00000000-0000-0000-0000-000000000001"
_COLUMNS = (
    ("users_default_gear", "unicycle_gear_id"),
    ("users_default_gear", "mountain_unicycle_gear_id"),
    ("activities", "sport_profile_name"),
)


def _column(engine, table: str, name: str) -> dict | None:
    return {column["name"]: column for column in sa.inspect(engine).get_columns(table)}.get(name)


def _insert_user(engine) -> None:
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "INSERT INTO users (id, name, username, email, preferred_language, email_verified, "
                "pending_admin_approval, active, gender, access_type, first_day_of_week, units, currency) "
                "VALUES (:id, 'Ada', 'ada', 'ada@example.com', 'us', true, false, "
                "true, 'female', 'regular', 'monday', 'metric', 'euro')"
            ),
            {"id": _USER},
        )


def _insert_rule(engine, profile_name: str) -> None:
    with engine.begin() as connection:
        connection.execute(
            sa.text(
                "INSERT INTO owg_profile_rules (id, user_id, profile_name, activity_type) "
                "VALUES (gen_random_uuid(), :user_id, :name, 9000)"
            ),
            {"user_id": _USER, "name": profile_name},
        )


def test_the_upgrade_adds_the_nullable_columns_and_the_rules_table(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _PREVIOUS_HEAD)

    alembic_chain.upgrade(upgrade_db, _REVISION)

    for table, name in _COLUMNS:
        column = _column(upgrade_db, table, name)
        assert column is not None
        assert column["nullable"] is True
    assert "owg_profile_rules" in sa.inspect(upgrade_db).get_table_names()


def test_a_user_has_one_rule_per_profile_name_whatever_its_case(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _REVISION)
    _insert_user(upgrade_db)
    _insert_rule(upgrade_db, "Distance Unicycle")

    with pytest.raises(sa.exc.IntegrityError):
        _insert_rule(upgrade_db, "distance UNICYCLE")


def test_the_downgrade_drops_the_columns_and_the_table(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _REVISION)
    _insert_user(upgrade_db)
    _insert_rule(upgrade_db, "Distance Unicycle")

    alembic_chain.downgrade(upgrade_db, _PREVIOUS_HEAD)

    for table, name in _COLUMNS:
        assert _column(upgrade_db, table, name) is None
    assert "owg_profile_rules" not in sa.inspect(upgrade_db).get_table_names()
    assert {index["name"] for index in sa.inspect(upgrade_db).get_indexes("users_default_gear")}.isdisjoint(
        {"ix_users_default_gear_unicycle_gear_id", "ix_users_default_gear_mountain_unicycle_gear_id"}
    )


def test_the_upgrade_runs_again_after_the_downgrade(upgrade_db):
    alembic_chain.upgrade(upgrade_db, _REVISION)
    alembic_chain.downgrade(upgrade_db, _PREVIOUS_HEAD)

    alembic_chain.upgrade(upgrade_db, _REVISION)
    # The later owg revisions bring the rest of the models' tables.
    alembic_chain.upgrade(upgrade_db, "head")

    assert alembic_chain.schema_differences(upgrade_db) == []

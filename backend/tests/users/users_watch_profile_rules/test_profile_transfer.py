"""A user's watch profile rules leave in their profile export and come back on import, onto the restored gears."""

import uuid

import modules.users.users_watch_profile_rules.integration_service as integration
from tests._factories.gears import make_gear
from tests._factories.users import make_user
from tests._factories.watch_profile_rules import make_watch_profile_rule


def _archived(db, user_id):
    return [rule.model_dump(mode="json") for rule in integration.list_rules(user_id, db)]


def test_the_rules_are_restored_onto_the_gears_the_archive_restored(db):
    exporter = make_user(db)
    old_gear = make_gear(db, exporter.id, nickname="KH 36er")
    make_watch_profile_rule(db, exporter.id, profile_name="Distance Unicycle", gear_id=old_gear.id)
    make_watch_profile_rule(db, exporter.id, profile_name="Bike", activity_type="ride")
    records = _archived(db, exporter.id)
    importer = make_user(db)
    new_gear = make_gear(db, importer.id, nickname="KH 36er")

    restored = integration.restore_profile_rules(records, importer.id, {"gears": {old_gear.id: new_gear.id}}, db)

    assert restored == 2
    rules = {rule.profile_name: rule for rule in integration.list_rules(importer.id, db)}
    assert (rules["Distance Unicycle"].activity_type, rules["Distance Unicycle"].gear_id) == ("unicycle", new_gear.id)
    assert (rules["Bike"].activity_type, rules["Bike"].gear_id) == ("ride", None)


def test_a_rule_left_with_nothing_or_naming_a_profile_the_user_has_is_skipped(db):
    exporter = make_user(db)
    gear = make_gear(db, exporter.id)
    make_watch_profile_rule(db, exporter.id, profile_name="Gear only", activity_type=None, gear_id=gear.id)
    make_watch_profile_rule(db, exporter.id, profile_name="Bike", activity_type="ride")
    records = _archived(db, exporter.id)
    importer = make_user(db)
    make_watch_profile_rule(db, importer.id, profile_name="BIKE", activity_type="mtb_ride")

    restored = integration.restore_profile_rules(records, importer.id, {"gears": {uuid.uuid4(): uuid.uuid4()}}, db)

    assert restored == 0
    assert [(rule.profile_name, rule.activity_type) for rule in integration.list_rules(importer.id, db)] == [
        ("BIKE", "mtb_ride")
    ]

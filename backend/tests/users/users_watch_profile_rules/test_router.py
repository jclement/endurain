"""The watch profile rules routes through the production application: the user's own rules, ETags and refusals."""

import uuid

import pytest

import core.config as core_config
import modules.gears.gear.service as gear_service
import modules.users.users_watch_profile_rules.crud as crud
from tests._factories.gears import make_gear
from tests._factories.users import make_user
from tests._factories.watch_profile_rules import make_watch_profile_rule

_URL = f"{core_config.ROOT_PATH}/profile/watch-profile-rules"


@pytest.fixture
def user(committed_sessions):
    with committed_sessions() as db:
        created = make_user(db)
        db.commit()
    return created


@pytest.fixture
def me(sign_in, user):
    return sign_in(user)


@pytest.fixture
def arrange(committed_sessions):
    """Return a function that runs an arranging step in a session it commits, and returns the step's result."""

    def run(step):
        with committed_sessions() as db:
            result = step(db)
            db.commit()
        return result

    return run


@pytest.fixture
def stranger(arrange):
    return arrange(lambda db: make_user(db))


def _stored(committed_sessions, user_id, rule_id):
    with committed_sessions() as db:
        return crud.get_user_rule(user_id, rule_id, db) if crud.user_rule_exists(user_id, rule_id, db) else None


class TestList:
    def test_the_users_rules_come_in_a_page_ordered_by_profile_name(self, me, user, arrange):
        arrange(lambda db: make_watch_profile_rule(db, user.id, profile_name="MTB", activity_type="mtb_ride"))
        arrange(lambda db: make_watch_profile_rule(db, user.id, profile_name="bike", activity_type="ride"))

        body = me.client.get(_URL).json()

        assert [item["profile_name"] for item in body["items"]] == ["bike", "MTB"]
        assert body["total"] == 2

    def test_another_users_rules_are_not_listed(self, me, stranger, arrange):
        arrange(lambda db: make_watch_profile_rule(db, stranger.id))

        assert me.client.get(_URL).json()["items"] == []


class TestCreate:
    def test_a_rule_with_a_unicycle_type_and_gear_round_trips(self, me, user, arrange, committed_sessions):
        gear = arrange(lambda db: make_gear(db, user.id, nickname="KH 36er"))

        response = me.client.post(
            _URL,
            json={"profile_name": "  Distance Unicycle ", "activity_type": "unicycle", "gear_id": str(gear.id)},
        )

        assert response.status_code == 201
        body = response.json()
        assert (body["profile_name"], body["activity_type"], body["gear_id"]) == (
            "Distance Unicycle",
            "unicycle",
            str(gear.id),
        )
        assert response.headers["Location"].endswith(f"/profile/watch-profile-rules/{body['id']}")
        assert response.headers["ETag"] == '"1"'
        assert me.client.get(f"{_URL}/{body['id']}").json() == body
        stored = _stored(committed_sessions, user.id, uuid.UUID(body["id"]))
        assert stored is not None
        assert stored.activity_type is not None
        assert stored.activity_type.stored == 9000

    def test_a_second_rule_for_the_same_name_in_another_case_is_a_conflict(self, me, user, arrange):
        arrange(lambda db: make_watch_profile_rule(db, user.id, profile_name="Distance Unicycle"))

        response = me.client.post(_URL, json={"profile_name": "DISTANCE unicycle", "activity_type": "ride"})

        assert response.status_code == 409

    def test_a_gear_of_another_user_is_not_found_and_nothing_is_stored(self, me, stranger, arrange):
        foreign = arrange(lambda db: make_gear(db, stranger.id))

        response = me.client.post(_URL, json={"profile_name": "Bike", "gear_id": str(foreign.id)})

        assert response.status_code == 404
        assert me.client.get(_URL).json()["total"] == 0

    @pytest.mark.parametrize(
        "body",
        [
            {"profile_name": "Bike"},
            {"profile_name": "Bike", "activity_type": None, "gear_id": None},
            {"profile_name": "Triathlon", "activity_type": "multisport"},
            {"profile_name": "   ", "activity_type": "ride"},
            {"profile_name": "Bike", "activity_type": 4},
            {"profile_name": "Bike", "activity_type": "pogo_stick"},
            {"profile_name": "Bike", "activity_type": "ride", "user_id": str(uuid.uuid4())},
        ],
        ids=["no-type-or-gear", "null-type-and-gear", "multisport", "blank-name", "stored-number", "unknown", "owner"],
    )
    def test_an_invalid_rule_is_a_validation_error(self, me, body):
        assert me.client.post(_URL, json=body).status_code == 422


class TestReplace:
    def test_the_rule_is_replaced_and_what_the_body_leaves_out_is_cleared(self, me, user, arrange, committed_sessions):
        gear = arrange(lambda db: make_gear(db, user.id))
        rule = arrange(lambda db: make_watch_profile_rule(db, user.id, activity_type="unicycle", gear_id=gear.id))

        response = me.client.put(
            f"{_URL}/{rule.id}",
            json={"profile_name": "Mountain Unicycle", "activity_type": "mountain_unicycle"},
            headers={"If-Match": '"1"'},
        )

        assert response.status_code == 200
        assert response.headers["ETag"] == '"2"'
        stored = _stored(committed_sessions, user.id, rule.id)
        assert stored is not None
        assert (stored.profile_name, stored.activity_type, stored.gear_id) == (
            "Mountain Unicycle",
            "mountain_unicycle",
            None,
        )

    def test_a_stale_version_is_refused_and_the_rule_is_unchanged(self, me, user, arrange, committed_sessions):
        rule = arrange(lambda db: make_watch_profile_rule(db, user.id))

        response = me.client.put(
            f"{_URL}/{rule.id}", json={"profile_name": "Other", "activity_type": "ride"}, headers={"If-Match": '"9"'}
        )

        assert response.status_code == 412
        stored = _stored(committed_sessions, user.id, rule.id)
        assert stored is not None
        assert (stored.profile_name, stored.version) == ("Distance Unicycle", 1)

    def test_another_users_rule_is_not_found_and_stays_unchanged(self, me, stranger, arrange, committed_sessions):
        theirs = arrange(lambda db: make_watch_profile_rule(db, stranger.id))

        response = me.client.put(
            f"{_URL}/{theirs.id}", json={"profile_name": "Mine", "activity_type": "ride"}, headers={"If-Match": '"1"'}
        )

        assert response.status_code == 404
        stored = _stored(committed_sessions, stranger.id, theirs.id)
        assert stored is not None
        assert stored.profile_name == "Distance Unicycle"


class TestDelete:
    def test_the_rule_is_deleted(self, me, user, arrange, committed_sessions):
        rule = arrange(lambda db: make_watch_profile_rule(db, user.id))

        response = me.client.delete(f"{_URL}/{rule.id}", headers={"If-Match": '"1"'})

        assert response.status_code == 204
        assert _stored(committed_sessions, user.id, rule.id) is None

    def test_another_users_rule_is_not_found_and_kept(self, me, stranger, arrange, committed_sessions):
        theirs = arrange(lambda db: make_watch_profile_rule(db, stranger.id))

        response = me.client.delete(f"{_URL}/{theirs.id}", headers={"If-Match": '"1"'})

        assert response.status_code == 404
        assert _stored(committed_sessions, stranger.id, theirs.id) is not None


class TestGearDeletion:
    def test_deleting_the_rules_gear_leaves_the_rule_with_its_type(self, user, arrange, committed_sessions):
        gear = arrange(lambda db: make_gear(db, user.id))
        rule = arrange(lambda db: make_watch_profile_rule(db, user.id, gear_id=gear.id))

        arrange(lambda db: gear_service.delete_gear(gear.id, user.id, db, if_match="*"))

        stored = _stored(committed_sessions, user.id, rule.id)
        assert stored is not None
        assert (stored.activity_type, stored.gear_id) == ("unicycle", None)

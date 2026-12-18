"""The owg fork's unicycle and mountain unicycle types: stored from 9000, named on the wire, ridden like bikes."""

import pytest

import core.config as core_config
import modules.activities.activity.constants as activity_constants
import modules.activities.activity_calories.estimation as calories_estimation
import modules.users.users_default_gear.integration_service as users_default_gear_integration
from modules.activities.activity.contracts import ActivityTypeTotals
from modules.activities.activity.stats import calculate_activity_stats
from tests._factories.gears import make_gear
from tests._factories.ingestion import set_default_gear
from tests._factories.users import make_user

_URL = f"{core_config.ROOT_PATH}/activities"
_UNICYCLE = activity_constants.ActivityType.UNICYCLE
_MUNI = activity_constants.ActivityType.MOUNTAIN_UNICYCLE


class TestTheTypes:
    def test_are_stored_from_9000_so_no_upstream_type_takes_their_numbers(self):
        assert (_UNICYCLE.stored, _MUNI.stored) == (9000, 9001)
        assert all(
            member.stored < 9000 for member in activity_constants.ActivityType if member not in {_UNICYCLE, _MUNI}
        )

    @pytest.mark.parametrize(
        ("name", "expected"),
        [("Unicycle", 9000), ("unicycling", 9000), ("Mountain unicycle", 9001), ("muni", 9001)],
    )
    def test_are_found_by_name(self, name, expected):
        assert activity_constants.define_activity_type(name) == expected

    def test_count_as_rides_in_the_stats(self):
        result = calculate_activity_stats(
            [
                ActivityTypeTotals(_UNICYCLE.stored, distance=10000.0, time=3600.0, calories=300.0),
                ActivityTypeTotals(_MUNI.stored, distance=5000.0, time=3600.0, calories=500.0),
            ]
        )

        assert result.bike.distance == 15000.0
        assert result.other.distance == 0.0

    def test_can_be_a_recording_of_the_same_effort_as_a_strava_mountain_bike_ride(self):
        assert activity_constants.sports_compatible(_MUNI.stored, activity_constants.ActivityType.MTB_RIDE.stored)
        assert not activity_constants.sports_compatible(_UNICYCLE.stored, activity_constants.ActivityType.RUN.stored)

    def test_have_a_metabolic_equivalent_for_the_calorie_estimate(self):
        assert calories_estimation.MET_BY_TYPE[_UNICYCLE] > 0
        assert calories_estimation.MET_BY_TYPE[_MUNI] > 0

    def test_each_has_a_default_gear_of_its_own(self, db):
        user = make_user(db)
        unicycle = make_gear(db, user.id, nickname="KH 36er")
        muni = make_gear(db, user.id, nickname="Mad4One")
        set_default_gear(db, user.id, unicycle_gear_id=unicycle.id, mountain_unicycle_gear_id=muni.id)

        get = users_default_gear_integration.get_default_gear_for_activity_type
        assert get(user.id, _UNICYCLE.stored, db) == unicycle.id
        assert get(user.id, _MUNI.stored, db) == muni.id
        assert get(user.id, activity_constants.ActivityType.MTB_RIDE.stored, db) is None


class TestTheApi:
    def test_an_activity_edited_to_mountain_unicycle_reads_back_by_name(self, me, owner, make_committed_activity):
        activity = make_committed_activity(owner)

        response = me.client.patch(
            f"{_URL}/{activity.id}", json={"activity_type": "mountain_unicycle"}, headers={"If-Match": '"1"'}
        )

        assert response.status_code == 200
        assert me.client.get(f"{_URL}/{activity.id}").json()["activity_type"] == "mountain_unicycle"
        assert me.client.get(f"{_URL}/types").json() == {"mountain_unicycle": "Mountain unicycle"}

    def test_the_stored_number_is_not_accepted_on_the_wire(self, me, owner, make_committed_activity):
        activity = make_committed_activity(owner)

        response = me.client.patch(f"{_URL}/{activity.id}", json={"activity_type": 9000}, headers={"If-Match": '"1"'})

        assert response.status_code == 422

    def test_the_list_filters_by_the_unicycle_type(self, me, owner, make_committed_activity):
        unicycle = make_committed_activity(owner, activity_type=_UNICYCLE.stored)
        make_committed_activity(owner, activity_type=activity_constants.ActivityType.RIDE.stored)

        page = me.client.get(_URL, params={"type": "unicycle"}).json()

        assert [item["id"] for item in page["items"]] == [str(unicycle.id)]

    def test_the_default_gear_of_each_unicycle_type_round_trips(self, me, owner, arrange):
        gear = arrange(lambda db: make_gear(db, owner.id, nickname="KH 36er"))

        response = me.client.patch(
            f"{core_config.ROOT_PATH}/profile/default-gear",
            json={"unicycle_gear_id": str(gear.id)},
            headers={"If-Match": '"1"'},
        )

        assert response.status_code == 200
        body = me.client.get(f"{core_config.ROOT_PATH}/profile/default-gear").json()
        assert (body["unicycle_gear_id"], body["mountain_unicycle_gear_id"]) == (str(gear.id), None)

"""An imported FIT activity takes the type and gear its owner's rule gives the watch profile it was recorded with (owg).

The ride fixture was recorded with the Garmin profile "Bike", a road ride: the rules below turn it into a mountain
unicycle ride the way Jeff's watch records one, as a ride the watch cannot tell from a bike.
"""

import shutil
import uuid
from pathlib import Path

import jasil.runtime as platform_runtime
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

import modules.activities.activity.constants as activity_constants
import modules.activities.activity.contracts as activity_contracts
import modules.activities.activity.ingestion_service as ingestion_service
import modules.activities.activity.models as activity_models
import modules.activities.activity_ingestion.contracts as ingestion_contracts
import modules.activities.activity_ingestion.pipeline_service as pipeline_service
from tests._factories.activities import make_parsed_activity
from tests._factories.gears import make_gear
from tests._factories.ingestion import set_default_gear
from tests._factories.reprocess import FIXTURES
from tests._factories.users import make_user
from tests._factories.watch_profile_rules import make_watch_profile_rule

_RIDE = FIXTURES / "outdoor_ride" / "15234112254_ACTIVITY.fit"
_RIDE_GPX = FIXTURES / "outdoor_ride" / "activity_15234112254.gpx"
_RIDE_TYPE = activity_constants.ActivityType.RIDE.stored
_MUNI_TYPE = activity_constants.ActivityType.MOUNTAIN_UNICYCLE.stored
_MTB_TYPE = activity_constants.ActivityType.MTB_RIDE.stored


@pytest.fixture
def owner(db: Session):
    user = make_user(db, timezone="UTC")
    db.commit()
    return user


@pytest.fixture
def gears(db: Session, owner):
    """The owner's road bike, set as the default for rides; mountain unicycle, set as the default for mountain
    unicycle rides; and a unicycle no default names: ``(road bike, default muni, rule muni)`` ids."""
    road_bike = make_gear(db, owner.id, nickname="Giant Defy")
    default_muni = make_gear(db, owner.id, nickname="Old Muni")
    rule_muni = make_gear(db, owner.id, nickname="Mad4One")
    set_default_gear(db, owner.id, ride_gear_id=road_bike.id, mountain_unicycle_gear_id=default_muni.id)
    db.commit()
    return road_bike.id, default_muni.id, rule_muni.id


def _import(db: Session, user_id: uuid.UUID, path: Path, tmp_path: Path, storage, source=None):
    staged = tmp_path / f"{uuid.uuid4().hex}{path.suffix}"
    shutil.copyfile(path, staged)
    created = pipeline_service.validate_prepare_and_store_file(
        user_id,
        str(staged),
        db,
        source=source or ingestion_contracts.UploadSource(),
        storage=storage,
        isolation=platform_runtime.get_active_platform().isolation,
    )
    db.commit()
    assert created
    return created


def _row(db: Session, activity_id: uuid.UUID) -> activity_models.Activity:
    db.expire_all()
    return db.execute(select(activity_models.Activity).where(activity_models.Activity.id == activity_id)).scalar_one()


class TestAnUploadedFit:
    def test_without_a_rule_keeps_its_type_and_default_gear_and_records_the_profile_name(
        self, db, owner, gears, tmp_path, storage
    ):
        road_bike, _default_muni, _rule_muni = gears

        [activity] = _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id, row.sport_profile_name) == (_RIDE_TYPE, road_bike, "Bike")

    def test_takes_the_type_and_gear_of_the_rule_for_its_profile_over_the_default_gear_of_either_type(
        self, db, owner, gears, tmp_path, storage
    ):
        _road_bike, _default_muni, rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="BIKE", activity_type="mountain_unicycle", gear_id=rule_muni)
        db.commit()

        [activity] = _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id) == (_MUNI_TYPE, rule_muni)
        assert activity.activity_type is activity_constants.ActivityType.MOUNTAIN_UNICYCLE

    def test_a_rule_that_sets_only_the_type_gives_the_default_gear_of_the_new_type(
        self, db, owner, gears, tmp_path, storage
    ):
        _road_bike, default_muni, _rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type="mountain_unicycle")
        db.commit()

        [activity] = _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id) == (_MUNI_TYPE, default_muni)

    def test_a_rule_that_sets_only_the_gear_keeps_the_files_type(self, db, owner, gears, tmp_path, storage):
        _road_bike, _default_muni, rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type=None, gear_id=rule_muni)
        db.commit()

        [activity] = _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id) == (_RIDE_TYPE, rule_muni)

    def test_a_rule_for_another_profile_or_of_another_user_does_not_apply(self, db, owner, gears, tmp_path, storage):
        road_bike, _default_muni, _rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike Commute", activity_type="commuting_ride")
        other = make_user(db, timezone="UTC")
        make_watch_profile_rule(db, other.id, profile_name="Bike", activity_type="mountain_unicycle")
        db.commit()

        [activity] = _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id) == (_RIDE_TYPE, road_bike)

    def test_a_gpx_names_no_profile_so_no_rule_applies(self, db, owner, gears, tmp_path, storage):
        _road_bike, _default_muni, rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type="mountain_unicycle", gear_id=rule_muni)
        db.commit()

        [activity] = _import(db, owner.id, _RIDE_GPX, tmp_path, storage)

        row = _row(db, activity.id)
        assert row.sport_profile_name is None
        assert row.activity_type != _MUNI_TYPE
        assert row.gear_id != rule_muni


class TestAGarminSync:
    def test_the_rules_gear_beats_the_gear_garmin_names_and_drops_the_garmin_gear_id(
        self, db, owner, gears, tmp_path, storage
    ):
        road_bike, _default_muni, rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type="mountain_unicycle", gear_id=rule_muni)
        db.commit()

        [activity] = _import(
            db,
            owner.id,
            _RIDE,
            tmp_path,
            storage,
            source=ingestion_contracts.GarminSource(activity_id=777, gear_id=road_bike, provider_gear_id="garmin-bike"),
        )

        row = _row(db, activity.id)
        assert (row.activity_type, row.gear_id, row.garminconnect_gear_id) == (_MUNI_TYPE, rule_muni, None)

    def test_without_a_rule_the_gear_garmin_names_stays(self, db, owner, gears, tmp_path, storage):
        _road_bike, default_muni, _rule_muni = gears

        [activity] = _import(
            db,
            owner.id,
            _RIDE,
            tmp_path,
            storage,
            source=ingestion_contracts.GarminSource(
                activity_id=778, gear_id=default_muni, provider_gear_id="garmin-muni"
            ),
        )

        row = _row(db, activity.id)
        assert (row.gear_id, row.garminconnect_gear_id) == (default_muni, "garmin-muni")


class TestAFitOfAnActivityStravaSyncedFirst:
    def _strava_copy(self, db: Session, owner_id: uuid.UUID, gear_id: uuid.UUID, tmp_path: Path, storage):
        """Store what a Strava sync would of the ride: its start and end, as a mountain bike ride on a road bike."""
        other = make_user(db, timezone="UTC")
        db.commit()
        [reference] = _import(db, other.id, _RIDE, tmp_path, storage)
        reference_row = _row(db, reference.id)
        strava = ingestion_service.ingest(
            make_parsed_activity(
                owner_id,
                source=activity_contracts.ImportSource(channel="strava_sync", precedence=0),
                start=reference_row.start_time,
                end_time=reference_row.end_time,
                activity_type=_MTB_TYPE,
                gear_id=gear_id,
                strava_activity_id=4300,
            ),
            db,
        ).activity
        db.commit()
        return strava

    def test_takes_the_type_and_gear_of_the_rule_and_moves_the_version(self, db, owner, gears, tmp_path, storage):
        road_bike, _default_muni, rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type="mountain_unicycle", gear_id=rule_muni)
        db.commit()
        strava = self._strava_copy(db, owner.id, road_bike, tmp_path, storage)
        version_before = _row(db, strava.id).version

        [merged] = _import(db, owner.id, _RIDE, tmp_path, storage)

        assert merged.id == strava.id
        row = _row(db, strava.id)
        assert (row.activity_type, row.gear_id, row.sport_profile_name) == (_MUNI_TYPE, rule_muni, "Bike")
        assert row.version > version_before
        assert merged.activity_type is activity_constants.ActivityType.MOUNTAIN_UNICYCLE

    def test_a_rule_that_sets_only_the_type_keeps_the_strava_copys_gear(self, db, owner, gears, tmp_path, storage):
        road_bike, _default_muni, _rule_muni = gears
        make_watch_profile_rule(db, owner.id, profile_name="Bike", activity_type="mountain_unicycle")
        db.commit()
        strava = self._strava_copy(db, owner.id, road_bike, tmp_path, storage)

        _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, strava.id)
        assert (row.activity_type, row.gear_id) == (_MUNI_TYPE, road_bike)

    def test_without_a_rule_keeps_the_strava_copys_type_and_gear(self, db, owner, gears, tmp_path, storage):
        road_bike, _default_muni, _rule_muni = gears
        strava = self._strava_copy(db, owner.id, road_bike, tmp_path, storage)

        _import(db, owner.id, _RIDE, tmp_path, storage)

        row = _row(db, strava.id)
        assert (row.activity_type, row.gear_id, row.sport_profile_name) == (_MTB_TYPE, road_bike, "Bike")

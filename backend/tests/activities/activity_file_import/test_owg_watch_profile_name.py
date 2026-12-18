"""The FIT decoder reads the watch activity profile a session was recorded with, and the assembly keeps it (owg)."""

from datetime import UTC, datetime
from pathlib import Path

import modules.activities.activity_file_import.fit_decoder as fit_decoder
from tests.activities.activity_file_import import assembled, fit_files
from tests.activities.activity_file_import.fit_files import RawField

_FIXTURES = Path(__file__).parent / "fixtures"
_START = datetime(2026, 6, 20, 8, 0, 0, tzinfo=UTC)
_FIT_EPOCH = datetime(1989, 12, 31, tzinfo=UTC)

_ENUM = 0x00
_UINT32 = 0x86
_STRING = 0x07
_SPORT_MESSAGE = 12
_SESSION = 18
_SPORT_CYCLING = 2
_SUB_SPORT_MOUNTAIN = 8
_SESSION_PROFILE_NAME = 110
_SPORT_NAME = 3


def _fit_time(moment: datetime) -> int:
    return int((moment - _FIT_EPOCH).total_seconds())


def _session(*extra: RawField) -> bytes:
    """A one-minute mountain bike session, as Garmin records a unicycle ride, with ``extra`` fields."""
    return fit_files.raw_message(
        _SESSION,
        [
            (253, _UINT32, _fit_time(_START) + 60),
            (2, _UINT32, _fit_time(_START)),
            (7, _UINT32, 60_000),
            (8, _UINT32, 60_000),
            (5, _ENUM, _SPORT_CYCLING),
            (6, _ENUM, _SUB_SPORT_MOUNTAIN),
            *extra,
        ],
        local_type=3,
    )


def _sport(name: str) -> bytes:
    return fit_files.raw_message(
        _SPORT_MESSAGE, [(0, _ENUM, _SPORT_CYCLING), (_SPORT_NAME, _STRING, name)], local_type=4
    )


def _record() -> bytes:
    return fit_files.message("record", 1, timestamp=_START, heart_rate=120)


def _profile_names(tmp_path: Path, *messages: bytes) -> list[str | None]:
    """Decode and assemble a built file; return each activity's profile name, checking the session carries it."""
    path = tmp_path / "file.fit"
    path.write_bytes(fit_files.fit_file(*messages))
    rec = fit_decoder.decode_fit(str(path))
    activities = [payload.activity for payload in assembled.assemble_recording(rec)]
    assert [session.sport_profile_name for session in rec.sessions] == [
        activity.sport_profile_name for activity in activities
    ]
    return [activity.sport_profile_name for activity in activities]


def test_a_session_names_the_watch_profile_it_was_recorded_with(tmp_path):
    names = _profile_names(tmp_path, _record(), _session((_SESSION_PROFILE_NAME, _STRING, "Distance Unicycle")))

    assert names == ["Distance Unicycle"]


def test_the_session_name_beats_the_sport_message_and_loses_its_surrounding_whitespace(tmp_path):
    names = _profile_names(
        tmp_path, _sport("Bike"), _record(), _session((_SESSION_PROFILE_NAME, _STRING, "  Mountain Unicycle "))
    )

    assert names == ["Mountain Unicycle"]


def test_a_session_without_a_name_takes_the_one_sport_message_name(tmp_path):
    names = _profile_names(tmp_path, _sport("Distance Unicycle"), _record(), _session())

    assert names == ["Distance Unicycle"]


def test_a_session_without_a_name_takes_none_when_several_sport_messages_name_different_profiles(tmp_path):
    names = _profile_names(tmp_path, _sport("Bike"), _sport("MTB"), _record(), _session())

    assert names == [None]


def test_a_blank_name_is_no_name(tmp_path):
    names = _profile_names(tmp_path, _record(), _session((_SESSION_PROFILE_NAME, _STRING, "   ")))

    assert names == [None]


def test_a_file_that_names_no_profile_gives_none(tmp_path):
    assert _profile_names(tmp_path, _record(), _session()) == [None]


def test_a_real_garmin_ride_names_its_bike_profile():
    (path,) = (_FIXTURES / "outdoor_ride").glob("*.fit")

    (payload,) = assembled.assemble_fit(str(path))

    assert payload.activity.sport_profile_name == "Bike"


def test_each_leg_of_a_real_triathlon_names_its_own_profile_and_the_parent_none():
    (path,) = (_FIXTURES / "triathlon").glob("*.fit")

    parsed = assembled.assemble_file(fit_decoder.decode_fit(str(path)))

    assert [leg.activity.sport_profile_name for leg in parsed.activities] == ["Open Water", None, "Bike", None, "Run"]
    assert parsed.parent is not None
    assert parsed.parent.activity.sport_profile_name is None

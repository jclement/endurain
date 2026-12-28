"""The automatic activity import of each provider is on by default, and its switch changes only that provider's."""

import pytest

import core.config as core_config
import modules.garmin.service as garmin_service
import modules.strava.service as strava_service
from tests._factories.users import make_user

_API = core_config.ROOT_PATH


@pytest.fixture
def user(committed_sessions):
    with committed_sessions() as db:
        created = make_user(db)
        db.commit()
    return created


def _set(client, provider: str, body: dict):
    version = client.get(f"{_API}/profile").json()["integrations_version"]
    return client.put(f"{_API}/{provider}/activity-import", json=body, headers={"If-Match": f'"{version}"'})


def _state(client) -> tuple[bool, bool]:
    profile = client.get(f"{_API}/profile").json()
    return profile["strava_import_activities"], profile["garminconnect_import_activities"]


def test_both_are_on_until_the_user_turns_them_off(sign_in, user):
    assert _state(sign_in(user).client) == (True, True)
    assert strava_service.imports_activities(user.id) is True
    assert garmin_service.imports_activities(user.id) is True


@pytest.mark.parametrize(
    ("provider", "state"), [("strava", (False, True)), ("garmin", (True, False))], ids=["strava", "garmin"]
)
def test_a_switch_changes_its_own_provider_and_can_be_turned_back_on(sign_in, user, provider, state):
    client = sign_in(user).client

    assert _set(client, provider, {"enabled": False}).status_code == 204

    assert _state(client) == state
    assert (strava_service.imports_activities(user.id), garmin_service.imports_activities(user.id)) == state
    assert _set(client, provider, {"enabled": True}).status_code == 204
    assert _state(client) == (True, True)


@pytest.mark.parametrize("provider", ["strava", "garmin"])
@pytest.mark.parametrize("body", [{}, {"enabled": None}, {"enabled": "off"}, {"enabled": False, "other": 1}])
def test_a_malformed_switch_is_refused(sign_in, user, provider, body):
    client = sign_in(user).client

    assert _set(client, provider, body).status_code == 422
    assert _state(client) == (True, True)


def test_a_user_without_integrations_imports_nothing(db):
    unknown = "00000000-0000-4000-8000-0000000000ff"
    assert strava_service.imports_activities(unknown) is False
    assert garmin_service.imports_activities(unknown) is False

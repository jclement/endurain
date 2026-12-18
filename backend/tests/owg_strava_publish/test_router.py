"""The Strava sync routes of an activity through the production application."""

import pytest

import core.config as core_config
import modules.activities.activity.constants as activity_constants
from tests._factories.activities import make_activity
from tests._factories.users import make_user

_API = core_config.ROOT_PATH


@pytest.fixture
def owner(committed_sessions):
    with committed_sessions() as db:
        created = make_user(db)
        db.commit()
    return created


@pytest.fixture
def activity(committed_sessions, owner):
    with committed_sessions() as db:
        created = make_activity(db, owner.id, visibility=activity_constants.ActivityVisibility.PUBLIC)
        db.commit()
    return created


def _path(activity_id) -> str:
    return f"{_API}/activities/{activity_id}/strava-sync"


def test_the_owner_asks_for_a_sync_and_reads_it_pending(sign_in, owner, activity):
    client = sign_in(owner).client

    assert client.get(_path(activity.id)).json()["status"] is None
    response = client.post(_path(activity.id), json={"visibility": "only_me"})

    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["status"], body["requested_visibility"], body["strava_url"]) == ("pending", "only_me", None)
    assert client.get(_path(activity.id)).json()["status"] == "pending"


def test_another_user_cannot_read_or_ask_for_the_sync(sign_in, committed_sessions, activity):
    with committed_sessions() as db:
        stranger = make_user(db)
        db.commit()
    client = sign_in(stranger).client

    assert client.get(_path(activity.id)).status_code == 404
    assert client.post(_path(activity.id), json={}).status_code == 404


def test_a_sync_cannot_be_undone(sign_in, owner, activity):
    client = sign_in(owner).client
    client.post(_path(activity.id), json={})

    assert client.delete(_path(activity.id)).status_code == 405
    assert client.get(_path(activity.id)).json()["status"] == "pending"


def test_an_unknown_visibility_is_refused(sign_in, owner, activity):
    response = sign_in(owner).client.post(_path(activity.id), json={"visibility": "everyone"})

    assert response.status_code == 422

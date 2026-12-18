"""Syncing an activity to Strava, through the real services and stravalib against a fake Strava HTTP API."""

import json
from datetime import timedelta
from email.parser import BytesParser
from email.policy import HTTP

import jasil.runtime as platform_runtime
import jasil.testing as jasil_testing
import pytest
import requests
from jasil.events import new_event
from sqlalchemy import select

import modules.activities.activity.constants as activity_constants
import modules.activities.activity.events as activity_events
import modules.activities.activity.models as activity_models
import modules.activities.activity_file_storage.integration_service as activity_file_storage_integration
import modules.gears.gear.integration_service as gears_integration
import modules.gears.gear.schema as gears_schema
import modules.owg_strava_publish.audit_actions as owg_strava_publish_audit_actions
import modules.owg_strava_publish.constants as owg_strava_publish_constants
import modules.owg_strava_publish.models as owg_strava_publish_models
import modules.owg_strava_publish.scheduled_jobs as owg_strava_publish_scheduled_jobs
import modules.owg_strava_publish.schema as owg_strava_publish_schema
import modules.owg_strava_publish.service as owg_strava_publish_service
import modules.owg_strava_publish.subscribers as owg_strava_publish_subscribers
import modules.users.users_integrations.integration_service as user_integrations_integration
from tests._factories import strava as strava_factories
from tests._factories.activities import make_activity
from tests._factories.users import make_user

_Status = owg_strava_publish_constants.SyncStatus
_Visibility = owg_strava_publish_constants.StravaVisibility

_UPLOAD_ID = 4401
_STRAVA_ID = 9101


class RecordingStrava(strava_factories.FakeStrava):
    """The fake Strava, also keeping each request's raw body: uploads are multipart and updates are JSON."""

    def __init__(self) -> None:
        """Start with no bodies."""
        super().__init__()
        self.bodies: list[tuple[str, str, bytes, str]] = []

    def _answer(self, request: requests.PreparedRequest) -> requests.Response:
        body = request.body if isinstance(request.body, bytes) else str(request.body or "").encode()
        path = str(request.url).split("/api/v3", 1)[-1].split("?", 1)[0]
        self.bodies.append((str(request.method), path, body, request.headers.get("Content-Type", "")))
        return super()._answer(request)

    def upload_form(self) -> dict[str, str]:
        """Return the form fields of the one upload, the file's content under ``file``."""
        [(_, _, body, content_type)] = [entry for entry in self.bodies if entry[:2] == ("POST", "/uploads")]
        message = BytesParser(policy=HTTP).parsebytes(f"Content-Type: {content_type}\r\n\r\n".encode() + body)
        return {
            part.get_param("name", header="content-disposition"): part.get_payload(decode=True).decode()
            for part in message.iter_parts()
        }

    def update_bodies(self, strava_activity_id: int) -> list[dict]:
        """Return the JSON bodies of every update of a Strava activity, in order."""
        path = f"/activities/{strava_activity_id}"
        return [json.loads(body) for method, call_path, body, _ in self.bodies if (method, call_path) == ("PUT", path)]


@pytest.fixture
def strava(monkeypatch: pytest.MonkeyPatch):
    fake = RecordingStrava()
    fake.install(monkeypatch)
    yield fake
    assert fake.unrouted == [], f"Strava was called without an arranged answer: {fake.unrouted}"


@pytest.fixture
def user(db):
    created = make_user(db)
    strava_factories.link_strava(db, created.id)
    return created


def _ride(db, user_id, **overrides):
    values = {
        "name": "Lunch loop",
        "description": "Windy",
        "activity_type": activity_constants.ActivityType.RIDE.stored,
        "visibility": activity_constants.ActivityVisibility.PUBLIC,
    }
    values.update(overrides)
    return make_activity(db, user_id, **values)


def _strava_gear(db, user_id, strava_gear_id: str = "b123"):
    gears_integration.create_multiple_gears(
        [gears_schema.GearCreate(nickname=f"Bike {strava_gear_id}", gear_type="bike", strava_gear_id=strava_gear_id)],
        user_id,
        db,
    )
    gear = gears_integration.get_gear_by_strava_id(strava_gear_id, user_id, db)
    assert gear is not None
    return gear


def _request(db, activity, visibility=_Visibility.DEFAULT):
    return owg_strava_publish_service.request_sync(
        activity.id, activity.user_id, owg_strava_publish_schema.StravaSyncRequest(visibility=visibility), db
    )


def _row(db, activity_id) -> owg_strava_publish_models.StravaSync | None:
    db.expire_all()
    return db.get(owg_strava_publish_models.StravaSync, activity_id)


def _edit(db, activity_id, **values) -> None:
    db.expire_all()
    row = db.get(activity_models.Activity, activity_id)
    for field, value in values.items():
        setattr(row, field, value)
    db.flush()


def _updated(activity, *changed_fields: str) -> None:
    """Deliver ``activity.updated`` to the durable handler, as the outbox would."""
    payload = activity_events.ActivityUpdatedPayload(
        activity_id=activity.id, user_id=activity.user_id, changed_fields=list(changed_fields)
    )
    owg_strava_publish_subscribers.request_push_for_event(
        new_event(activity_events.ACTIVITY_UPDATED, payload.model_dump(mode="json"), source="test")
    )


def _processing(upload_id: int = _UPLOAD_ID) -> strava_factories.Reply:
    return strava_factories.Reply(
        201, {"id": upload_id, "status": "Your activity is still being processed.", "error": None, "activity_id": None}
    )


def _processed(strava_activity_id: int = _STRAVA_ID, upload_id: int = _UPLOAD_ID) -> strava_factories.Reply:
    return strava_factories.ok(
        {"id": upload_id, "status": "Your activity is ready.", "error": None, "activity_id": strava_activity_id}
    )


def _synced(db, strava, activity, strava_activity_id: int = _STRAVA_ID) -> None:
    """Take an activity through upload, processing and the first push."""
    strava.on("POST", "/uploads", _processing())
    strava.on("GET", f"/uploads/{_UPLOAD_ID}", _processed(strava_activity_id))
    strava.on("PUT", f"/activities/{strava_activity_id}", strava_factories.ok({"id": strava_activity_id}))
    _request(db, activity)
    for _ in range(3):
        owg_strava_publish_scheduled_jobs.run_process()


class TestUploadToSynced:
    def test_a_request_uploads_polls_and_pushes_gear_until_synced(self, db, strava, user):
        gear = _strava_gear(db, user.id)
        activity = _ride(db, user.id, gear_id=gear.id)
        strava.on("POST", "/uploads", _processing())
        strava.on("GET", f"/uploads/{_UPLOAD_ID}", _processing(), _processed())
        strava.on("PUT", f"/activities/{_STRAVA_ID}", strava_factories.ok({"id": _STRAVA_ID}))

        with jasil_testing.capture_audit() as audit:
            requested = _request(db, activity)
        assert requested.status == _Status.PENDING
        assert strava.calls == []
        entry = audit.assert_audited(
            owg_strava_publish_audit_actions.SYNC_REQUEST.id,
            target_type="activity",
            target_id=str(activity.id),
            target_owner_id=str(user.id),
        )
        assert entry.details == {"visibility": "default"}

        owg_strava_publish_scheduled_jobs.run_process()
        form = strava.upload_form()
        assert form["data_type"] == "tcx"
        assert form["name"] == "Lunch loop"
        assert form["description"] == "Windy"
        assert form["external_id"] == str(activity.id)
        assert form["commute"] == "0"
        assert "visibility" not in form
        assert "<TrainingCenterDatabase" in form["file"]
        assert _row(db, activity.id).status == _Status.UPLOADING

        owg_strava_publish_scheduled_jobs.run_process()
        assert _row(db, activity.id).status == _Status.UPLOADING

        owg_strava_publish_scheduled_jobs.run_process()
        row = _row(db, activity.id)
        assert (row.status, row.strava_activity_id) == (_Status.SYNCED, _STRAVA_ID)
        assert row.push_requested_at is not None

        owg_strava_publish_scheduled_jobs.run_process()
        assert strava.update_bodies(_STRAVA_ID) == [
            {
                "name": "Lunch loop",
                "description": "Windy",
                "commute": False,
                "trainer": False,
                "sport_type": "Ride",
                "gear_id": "b123",
            }
        ]
        row = _row(db, activity.id)
        assert row.push_requested_at is None and row.last_pushed_hash is not None

        owg_strava_publish_scheduled_jobs.run_process()
        assert len(strava.made("PUT", f"/activities/{_STRAVA_ID}")) == 1
        read = owg_strava_publish_service.get_sync(activity.id, user.id, db)
        assert read.strava_url == f"https://www.strava.com/activities/{_STRAVA_ID}"

    def test_the_retained_original_file_is_uploaded_as_it_is(self, db, strava, user, monkeypatch):
        activity = _ride(db, user.id)
        monkeypatch.setattr(activity_file_storage_integration, "read_file", lambda *_args: (".fit", b"FIT-BYTES"))
        strava.on("POST", "/uploads", _processing())
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()

        form = strava.upload_form()
        assert (form["data_type"], form["file"]) == ("fit", "FIT-BYTES")

    def test_a_duplicate_upload_links_the_activity_strava_already_holds_then_pushes_to_it(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on(
            "POST",
            "/uploads",
            strava_factories.Reply(
                201,
                {"id": _UPLOAD_ID, "status": "There was an error.", "error": "a.fit duplicate of activity 777"},
            ),
        )
        strava.on("PUT", "/activities/777", strava_factories.ok({"id": 777}))
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()
        row = _row(db, activity.id)
        assert (row.status, row.strava_activity_id, row.last_error) == (_Status.SYNCED, 777, None)

        owg_strava_publish_scheduled_jobs.run_process()
        assert strava.update_bodies(777)[0]["name"] == "Lunch loop"

    def test_a_duplicate_found_while_processing_is_linked_too(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on("POST", "/uploads", _processing())
        strava.on(
            "GET",
            f"/uploads/{_UPLOAD_ID}",
            strava_factories.ok(
                {
                    "id": _UPLOAD_ID,
                    "error": "b.fit duplicate of <a href='/activities/778' target='_blank'>activity 778</a>",
                    "activity_id": None,
                }
            ),
        )
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()
        owg_strava_publish_scheduled_jobs.run_process()

        assert _row(db, activity.id).strava_activity_id == 778

    def test_a_refused_upload_fails_with_strava_s_reason_and_can_be_asked_for_again(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on("POST", "/uploads", _processing())
        strava.on("GET", f"/uploads/{_UPLOAD_ID}", strava_factories.ok({"id": _UPLOAD_ID, "error": "Corrupt file"}))
        _request(db, activity)
        owg_strava_publish_scheduled_jobs.run_process()
        owg_strava_publish_scheduled_jobs.run_process()

        read = owg_strava_publish_service.get_sync(activity.id, user.id, db)
        assert read.status == _Status.FAILED
        assert read.last_error == "Strava refused the upload: Corrupt file"

        assert _request(db, activity).status == _Status.PENDING
        assert _row(db, activity.id).last_error is None


class TestVisibility:
    def test_a_private_activity_is_uploaded_and_pushed_as_only_me_whatever_was_asked(self, db, strava, user):
        activity = _ride(db, user.id, visibility=activity_constants.ActivityVisibility.PRIVATE)

        _synced(db, strava, activity)

        assert strava.upload_form()["visibility"] == "only_me"
        assert strava.update_bodies(_STRAVA_ID)[0]["visibility"] == "only_me"

    def test_a_restricted_visibility_asked_for_is_sent_with_the_upload(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on("POST", "/uploads", _processing())
        _request(db, activity, _Visibility.FOLLOWERS_ONLY)

        owg_strava_publish_scheduled_jobs.run_process()

        assert strava.upload_form()["visibility"] == "followers_only"

    def test_an_activity_made_private_after_the_sync_is_pushed_as_only_me_and_never_made_public_again(
        self, db, strava, user
    ):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)
        assert "visibility" not in strava.update_bodies(_STRAVA_ID)[0]

        _edit(db, activity.id, visibility=activity_constants.ActivityVisibility.PRIVATE.stored)
        _updated(activity, "visibility")
        owg_strava_publish_scheduled_jobs.run_process()
        _edit(db, activity.id, visibility=activity_constants.ActivityVisibility.PUBLIC.stored)
        _updated(activity, "visibility")
        owg_strava_publish_scheduled_jobs.run_process()

        _, made_private, made_public = strava.update_bodies(_STRAVA_ID)
        assert made_private["visibility"] == "only_me"
        assert "visibility" not in made_public


class TestUpdates:
    def test_a_changed_pushed_field_is_pushed_and_an_unpushed_one_is_not(self, db, strava, user):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)

        _edit(db, activity.id, private_notes="only for me")
        _updated(activity, "private_notes")
        owg_strava_publish_scheduled_jobs.run_process()
        assert len(strava.update_bodies(_STRAVA_ID)) == 1

        _edit(db, activity.id, name="Renamed", description=None)
        _updated(activity, "description", "name")
        owg_strava_publish_scheduled_jobs.run_process()

        pushed = strava.update_bodies(_STRAVA_ID)[-1]
        assert (pushed["name"], pushed["description"]) == ("Renamed", "")

    def test_an_import_that_reads_back_what_was_pushed_pushes_nothing(self, db, strava, user):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)

        # Endurain's Strava import of the same activity writes the values it was pushed and says so.
        _edit(db, activity.id, name="Lunch loop", description="Windy")
        _updated(activity, "description", "name")
        assert _row(db, activity.id).push_requested_at is not None
        owg_strava_publish_scheduled_jobs.run_process()

        assert len(strava.made("PUT", f"/activities/{_STRAVA_ID}")) == 1
        assert _row(db, activity.id).push_requested_at is None

    def test_the_reconciliation_pushes_a_change_whose_event_was_lost(self, db, strava, user):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)

        _edit(db, activity.id, name="Changed without an event")
        owg_strava_publish_scheduled_jobs.run_reconcile()
        owg_strava_publish_scheduled_jobs.run_process()

        assert strava.update_bodies(_STRAVA_ID)[-1]["name"] == "Changed without an event"

    def test_an_activity_that_came_from_strava_is_pushed_to_on_its_first_change(self, db, strava, user):
        activity = _ride(db, user.id, strava_activity_id=_STRAVA_ID)
        strava.on("PUT", f"/activities/{_STRAVA_ID}", strava_factories.ok({"id": _STRAVA_ID}))

        _edit(db, activity.id, name="Named in Endurain")
        _updated(activity, "name")
        owg_strava_publish_scheduled_jobs.run_process()

        assert strava.update_bodies(_STRAVA_ID)[0]["name"] == "Named in Endurain"
        assert _row(db, activity.id).status == _Status.SYNCED

    def test_an_activity_without_gear_clears_strava_s(self, db, strava, user):
        activity = _ride(db, user.id)

        _synced(db, strava, activity)

        assert strava.update_bodies(_STRAVA_ID)[0]["gear_id"] == "none"

    def test_the_unicycle_types_map_to_strava_rides(self):
        assert owg_strava_publish_constants.SPORT_TYPES[9000] == "Ride"
        assert owg_strava_publish_constants.SPORT_TYPES[9001] == "MountainBikeRide"


class TestLatch:
    def test_an_activity_that_came_from_strava_reads_synced_and_asking_changes_nothing(self, db, strava, user):
        activity = _ride(db, user.id, strava_activity_id=_STRAVA_ID)

        read = _request(db, activity)

        assert (read.status, read.strava_activity_id) == (_Status.SYNCED, _STRAVA_ID)
        assert read.strava_url == f"https://www.strava.com/activities/{_STRAVA_ID}"
        assert _row(db, activity.id) is None
        owg_strava_publish_scheduled_jobs.run_process()
        assert strava.calls == []

    def test_asking_again_for_a_synced_activity_changes_nothing(self, db, strava, user):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)

        read = _request(db, activity, _Visibility.ONLY_ME)
        owg_strava_publish_scheduled_jobs.run_process()

        assert (read.status, read.requested_visibility) == (_Status.SYNCED, _Visibility.DEFAULT)
        assert len(strava.made("POST", "/uploads")) == 1

    def test_a_pending_sync_of_an_activity_imported_from_strava_meanwhile_is_linked_without_an_upload(
        self, db, strava, user
    ):
        activity = _ride(db, user.id)
        _request(db, activity)
        db.add(
            activity_models.ActivitySource(
                activity_id=activity.id,
                user_id=user.id,
                kind=activity_constants.SOURCE_KIND_STRAVA,
                external_id=str(_STRAVA_ID),
                precedence=activity_constants.SOURCE_PRECEDENCE_API,
            )
        )
        db.flush()
        strava.on("PUT", f"/activities/{_STRAVA_ID}", strava_factories.ok({"id": _STRAVA_ID}))

        owg_strava_publish_scheduled_jobs.run_process()
        owg_strava_publish_scheduled_jobs.run_process()

        assert strava.made("POST", "/uploads") == []
        assert (_row(db, activity.id).status, len(strava.update_bodies(_STRAVA_ID))) == (_Status.SYNCED, 1)

    def test_a_leg_of_a_multisport_activity_is_refused(self, db, user):
        parent = _ride(db, user.id)
        leg = _ride(db, user.id, parent_activity_id=parent.id)

        with pytest.raises(Exception, match="multisport"):
            _request(db, leg)


class TestFailures:
    def test_a_missing_upload_permission_fails_clearly_and_keeps_the_account_linked(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on(
            "POST",
            "/uploads",
            strava_factories.Reply(
                401,
                {
                    "message": "Authorization Error",
                    "errors": [{"resource": "AccessToken", "field": "activity:write_permission", "code": "missing"}],
                },
            ),
        )
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()

        read = owg_strava_publish_service.get_sync(activity.id, user.id, db)
        assert read.status == _Status.FAILED
        assert read.last_error == owg_strava_publish_constants.MISSING_WRITE_SCOPE_ERROR
        assert strava.made("POST", "/oauth/token") == []
        integrations = user_integrations_integration.require_user_integrations(user.id, db)
        assert integrations.strava_token is not None

    def test_a_rate_limit_defers_the_upload_without_counting_an_attempt(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on("POST", "/uploads", strava_factories.rate_limited())
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()
        owg_strava_publish_scheduled_jobs.run_process()

        row = _row(db, activity.id)
        assert (row.status, row.attempts, row.last_error) == (_Status.PENDING, 0, None)
        assert row.next_attempt_at > platform_runtime.get_active_platform().clock.now()
        assert len(strava.made("POST", "/uploads")) == 1

    def test_a_server_error_is_retried_with_backoff_then_given_up(self, db, strava, user):
        activity = _ride(db, user.id)
        strava.on("POST", "/uploads", strava_factories.refused(503))
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()
        row = _row(db, activity.id)
        assert (row.status, row.attempts) == (_Status.PENDING, 1)
        assert row.next_attempt_at - platform_runtime.get_active_platform().clock.now() == timedelta(
            seconds=owg_strava_publish_constants.RETRY_BASE_SECONDS
        )

        _edit_sync(db, activity.id, attempts=owg_strava_publish_constants.MAX_UPLOAD_ATTEMPTS - 1, next_attempt_at=None)
        owg_strava_publish_scheduled_jobs.run_process()
        assert _row(db, activity.id).status == _Status.FAILED

    def test_an_unlinked_account_fails_the_upload(self, db, strava):
        owner = make_user(db)
        activity = _ride(db, owner.id)
        _request(db, activity)

        owg_strava_publish_scheduled_jobs.run_process()

        assert _row(db, activity.id).last_error == owg_strava_publish_constants.NOT_LINKED_ERROR

    def test_a_failed_push_keeps_the_change_and_retries_later(self, db, strava, user):
        activity = _ride(db, user.id)
        _synced(db, strava, activity)
        strava.on("PUT", f"/activities/{_STRAVA_ID}", strava_factories.refused(500))

        _edit(db, activity.id, name="Renamed")
        _updated(activity, "name")
        owg_strava_publish_scheduled_jobs.run_process()

        read = owg_strava_publish_service.get_sync(activity.id, user.id, db)
        assert (read.status, read.is_push_pending) == (_Status.SYNCED, True)
        assert read.last_error is not None
        assert _row(db, activity.id).next_attempt_at is not None


def _edit_sync(db, activity_id, **values) -> None:
    row = db.execute(
        select(owg_strava_publish_models.StravaSync).where(
            owg_strava_publish_models.StravaSync.activity_id == activity_id
        )
    ).scalar_one()
    for field, value in values.items():
        setattr(row, field, value)
    db.flush()

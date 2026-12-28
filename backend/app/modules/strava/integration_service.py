"""The operations other modules may call on Strava: registering it as an activity provider, and calling it as a user.

The direction that keeps activities extractable: Strava depends on activities,
never the reverse. Ingestion's refresh path asks the registry what is available
instead of importing this module.
"""

import uuid
from collections.abc import Callable
from datetime import datetime

import jasil.runtime as platform_runtime
from jasil.providers import StateProvider
from stravalib.client import Client as StravaClient

import core.database as core_database
import core.job_status as core_job_status
import modules.activities.activity.schema as activity_schema
import modules.activities.activity_ingestion.integration_service as activity_ingestion_integration
import modules.strava.activity_service as strava_activity_service
import modules.strava.bulk_import_service as strava_bulk_import_service
import modules.strava.client_service as strava_client_service
import modules.strava.constants as strava_constants
import modules.strava.link_service as strava_link_service
import modules.strava.rate_limit_store as strava_rate_limit_store
import modules.strava.schema as strava_schema
import modules.strava.service as strava_service
import modules.strava.sync_service as strava_sync_service
import modules.strava.sync_state_store as strava_sync_state_store


def _fetch_window(
    user_id: uuid.UUID,
    window_start: datetime,
    window_end: datetime,
) -> list[activity_schema.ActivityRead] | None:
    """Fetch and store a user's Strava activities recorded in the given window.

    Args:
        user_id: The user whose Strava account to pull from.
        window_start: Inclusive start of the window.
        window_end: Inclusive end of the window.

    Returns:
        The stored activities, or ``None`` when Strava is not linked.
    """
    return strava_activity_service.get_user_strava_activities_by_dates(
        user_id,
        window_start,
        window_end,
        strava_rate_limit_store.StravaRateLimitStore(platform_runtime.get_state()),
    )


def register_activity_provider() -> None:
    """Register Strava, and its export format, on the activities provider registry."""
    activity_ingestion_integration.register_activity_provider(
        strava_constants.PROVIDER_NAME,
        _fetch_window,
        strava_service.linked_user_ids,
        strava_service.imports_activities,
    )
    strava_bulk_import_service.register_bulk_import_format()


def call_strava_as_user[T](user_id: uuid.UUID, call: Callable[[StravaClient], T], state: StateProvider) -> T | None:
    """Make one Strava call as a user, under the shared rate limit, for a module that writes to Strava.

    The token is refreshed first when it is about to expire, and the call is refused while the user's Strava
    application is rate limited; a rate limit Strava answers is recorded. A 401 is raised to the caller unchanged
    rather than taken as a revoked token: Strava also answers 401 to a token that lacks the scope a write needs,
    and unlinking the account for that would delete the user's Strava data.

    Args:
        user_id: The user the call is made as.
        call: Makes the Strava call with the client it is given.
        state: The platform state provider.

    Returns:
        What ``call`` returned, or ``None`` when Strava is not linked.

    Raises:
        TooManyRequestsError: When Strava's rate limit is active or was just hit, or another process is
            refreshing the token.
        StravaTokenRejectedError: When Strava refused the refresh token, so the account was unlinked.
        DependencyFailedError: When the token is due and could not be refreshed.
    """
    rate_limits = strava_rate_limit_store.StravaRateLimitStore(state)
    strava_client_service.refresh_user_strava_token(user_id, rate_limits)
    with core_database.SessionLocal() as db:
        user_integrations = strava_client_service.fetch_user_integrations_and_validate_token(user_id, db)
    if user_integrations is None:
        return None
    client_id = strava_client_service.get_client_id(user_integrations)
    strava_client_service.raise_if_rate_limit_active(client_id, user_id, rate_limits)
    try:
        return call(strava_client_service.create_strava_client(user_integrations))
    except Exception as err:
        strava_client_service.raise_if_rate_limited(err, client_id, rate_limits)
        raise


def shutdown_pools() -> None:
    """Stop the Strava link and sync pools."""
    strava_link_service.shutdown_link_pool()
    strava_sync_service.shutdown_sync_pool()


def read_sync_job(job: core_job_status.JobRef, state: StateProvider) -> strava_schema.StravaSyncStatus | None:
    """Read a Strava link, gear sync or unlink by its job reference.

    Args:
        job: The job's reference.
        state: The platform state provider.

    Returns:
        The job's status, or None when it expired or a later sync of the same kind replaced it.
    """
    found = strava_sync_state_store.StravaSyncStateStore(state).read_job(job)
    if found is None:
        return None
    current, sync_state = found
    return strava_schema.StravaSyncStatus.model_validate({**current.envelope(), "status": sync_state.status})

"""Strava sync routes of an activity: read its sync and ask for one."""

from fastapi import APIRouter, Request, Security

import core.dependencies as core_dependencies
import core.rate_limit as core_rate_limit
import modules.activities.activity.dependencies as activity_dependencies
import modules.auth.dependencies as auth_dependencies
import modules.owg_strava_publish.schema as owg_strava_publish_schema
import modules.owg_strava_publish.service as owg_strava_publish_service

router = APIRouter()


@router.get(
    "/strava-sync",
    response_model=owg_strava_publish_schema.StravaSyncRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:read"])],
)
def get_activity_strava_sync(
    activity_id: activity_dependencies.ActivityId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> owg_strava_publish_schema.StravaSyncRead:
    """Return the Strava sync of one of your activities.

    ``status`` is null when no sync was asked for. An activity that came from Strava is ``synced``.
    """
    return owg_strava_publish_service.get_sync(activity_id, token_user_id, db)


@router.post(
    "/strava-sync",
    response_model=owg_strava_publish_schema.StravaSyncRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["activities:write"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def request_activity_strava_sync(
    request: Request,
    activity_id: activity_dependencies.ActivityId,
    sync: owg_strava_publish_schema.StravaSyncRequest,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
) -> owg_strava_publish_schema.StravaSyncRead:
    """Ask for one of your activities to be synced to Strava.

    A background pass uploads it, then keeps its name, description, sport type, gear and privacy in step on Strava.
    A sync cannot be undone. Asking again while a sync is pending or done, or for an activity that came from Strava,
    changes nothing; a failed sync starts over. A leg of a multisport activity is refused with 400.
    """
    return owg_strava_publish_service.request_sync(activity_id, token_user_id, sync, db)

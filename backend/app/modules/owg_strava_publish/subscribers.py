"""Event subscribers asking for a Strava push when a synced activity changes.

The handler only records which fields the owner changed; the scheduled pass makes the Strava call. Only the owner's
own edits are pushed, which the event's ``source`` tells (``constants.USER_EDIT_SOURCES``).
"""

import jasil.event_versioning as platform_event_versioning
import jasil.runtime as platform_runtime
from jasil.events import Event
from jasil.jobs.registry import JobHandlerRegistry
from jasil.providers import EventBusProvider
from jasil.subscribers import best_effort

import core.database as core_database
import core.logger as core_logger
import modules.activities.activity.events as activity_events
import modules.owg_strava_publish.service as owg_strava_publish_service

logger = core_logger.get_logger(__name__)

# Stable durable-subscriber id, independent of the module path.
PUSH_REQUEST_SUBSCRIBER_ID = "owg_strava_publish.request_push"


def request_push_for_event(event: Event) -> None:
    """Ask for a Strava push when the owner changed a pushed field of an activity; raises on failure.

    Args:
        event: The ``activity.updated`` event.
    """
    payload = platform_event_versioning.parse_payload(activity_events.ActivityUpdatedPayload, event)
    with core_database.SessionLocal() as db:
        requested = owg_strava_publish_service.request_push(
            payload.activity_id,
            payload.changed_fields,
            event.source,
            platform_runtime.get_active_platform().clock.now(),
            db,
        )
    logger.debug(
        "Handled a Strava push request for an updated activity",
        extra=core_logger.context(activity_id=payload.activity_id, requested=requested),
    )


# Bus subscriber: swallows a failure so it never breaks the edit.
on_activity_updated_request_push = best_effort(request_push_for_event)


def register_bus_subscribers(events: EventBusProvider) -> None:
    """Register the push request for ``activity.updated``.

    Args:
        events: The event-bus provider to subscribe on.
    """
    events.subscribe(activity_events.ACTIVITY_UPDATED, on_activity_updated_request_push)


def register_durable_handlers(registry: JobHandlerRegistry) -> None:
    """Register the push request as a durable job subscriber.

    Args:
        registry: The durable-subscriber registry to register on.
    """
    registry.register(activity_events.ACTIVITY_UPDATED, PUSH_REQUEST_SUBSCRIBER_ID, request_push_for_event)

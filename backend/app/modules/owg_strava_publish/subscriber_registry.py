"""Subscriber registration and reconciliation for the Strava publishing."""

from jasil.jobs.reconciliation import DurableSubscriberNet
from jasil.jobs.registry import JobHandlerRegistry
from jasil.providers import EventBusProvider

import modules.owg_strava_publish.scheduled_jobs as owg_strava_publish_scheduled_jobs
import modules.owg_strava_publish.subscribers as owg_strava_publish_subscribers


def register_bus_subscribers(events: EventBusProvider) -> None:
    """Register the Strava publishing's bus subscribers.

    Args:
        events: The event bus to subscribe on.
    """
    owg_strava_publish_subscribers.register_bus_subscribers(events)


def register_durable_handlers(registry: JobHandlerRegistry) -> None:
    """Register the Strava publishing's durable handlers.

    Args:
        registry: The durable-handler registry to register on.
    """
    owg_strava_publish_subscribers.register_durable_handlers(registry)


DURABLE_SUBSCRIBER_NETS: tuple[DurableSubscriberNet, ...] = (
    DurableSubscriberNet(
        owg_strava_publish_subscribers.PUSH_REQUEST_SUBSCRIBER_ID,
        owg_strava_publish_scheduled_jobs.run_reconcile,
    ),
)

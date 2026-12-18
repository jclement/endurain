"""Subscriber registration and reconciliation for the Strava publishing."""

from jasil.jobs.reconciliation import DurableSubscriberNet
from jasil.jobs.registry import JobHandlerRegistry
from jasil.providers import EventBusProvider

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
        None,
        exempt_reason=(
            "Only the owner's own edits are pushed, and no scheduled pass can tell a lost edit of theirs from a "
            "value Endurain derived later; pushing the latter would overwrite Strava. A lost edit is pushed when the "
            "owner edits the activity again."
        ),
    ),
)

"""The Strava publishing's scheduled work: the pass that uploads, polls and pushes, and the reconciliation."""

import jasil.runtime as platform_runtime

import core.scheduler as core_scheduler
import modules.owg_strava_publish.constants as owg_strava_publish_constants
import modules.owg_strava_publish.service as owg_strava_publish_service

PROCESS_LOCK_NAME = "owg_strava_publish_process"
RECONCILE_LOCK_NAME = "owg_strava_publish_reconcile"


def run_process() -> None:
    """Upload, poll and push the syncs that are due; the lock keeps it to one replica."""
    platform = platform_runtime.get_active_platform()
    owg_strava_publish_service.process_due(platform.state, platform.storage, platform.clock)


def run_reconcile() -> None:
    """Reconciliation net: ask for a push of every synced activity that changed without an event."""
    owg_strava_publish_service.reconcile(platform_runtime.get_active_platform().clock)


def recurring_jobs() -> tuple[core_scheduler.ScheduledJob, ...]:
    """Return the Strava publishing's recurring jobs.

    Returns:
        The jobs to schedule.
    """
    return (
        core_scheduler.ScheduledJob(
            run_process,
            owg_strava_publish_constants.PROCESS_MINUTES,
            "upload, poll and push activities synced to Strava",
            lock_name=PROCESS_LOCK_NAME,
        ),
        core_scheduler.ScheduledJob(
            run_reconcile,
            owg_strava_publish_constants.RECONCILE_MINUTES,
            "find activities synced to Strava that changed without an event",
            lock_name=RECONCILE_LOCK_NAME,
        ),
    )

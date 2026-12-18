"""The activity file operation other modules may call: reading the sessions an activity is written as."""

from sqlalchemy.orm import Session

import modules.activities.activity.schema as activity_schema
import modules.activities.activity_export.service as activity_export_service
import modules.activities.activity_file_import.contracts as activity_file_import_contracts


def list_stored_sessions(
    activity: activity_schema.ActivityRead, db: Session
) -> list[activity_file_import_contracts.StoredSession]:
    """Read the sessions an activity is written as: its legs when it is a multisport activity, else itself.

    Args:
        activity: The activity, unmasked.
        db: Database session.

    Returns:
        Each session's activity with its samples and laps, in time order, for the file encoder.
    """
    return activity_export_service.stored_sessions(activity, db)

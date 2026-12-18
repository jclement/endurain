"""ORM to schema transformation for the Strava sync rows."""

import modules.owg_strava_publish.models as owg_strava_publish_models
import modules.owg_strava_publish.schema as owg_strava_publish_schema


def to_record(row: owg_strava_publish_models.StravaSync) -> owg_strava_publish_schema.StravaSyncRecord:
    """Return a stored sync as the record the module's layers pass around.

    Args:
        row: The stored sync.

    Returns:
        The record.
    """
    return owg_strava_publish_schema.StravaSyncRecord.model_validate(row)

"""Audit actions written by the Strava publishing: an activity's data leaving the system for Strava.

Ids are stable forever: rows outlive the code. ``details`` carry enumerated values only.
"""

from typing import ClassVar

import jasil.audit as jasil_audit
from jasil.event_versioning import VersionedPayload
from pydantic import ConfigDict

import modules.owg_strava_publish.constants as owg_strava_publish_constants


class SyncRequestDetails(VersionedPayload):
    """Details of ``owg_strava_publish.sync.request``.

    Attributes:
        visibility: Who the owner asked to see the activity on Strava.
    """

    model_config = ConfigDict(extra="forbid")

    SCHEMA_VERSION: ClassVar[int] = 1

    visibility: owg_strava_publish_constants.StravaVisibility


SYNC_REQUEST = jasil_audit.AuditAction(
    id="owg_strava_publish.sync.request",
    category=jasil_audit.Category.DATA_TRANSFER,
    severity=jasil_audit.Severity.LOW,
    description_key="audit.owg_strava_publish.sync.request",
    description_default="A user asked for an activity to be synced to Strava",
    details_model=SyncRequestDetails,
)

#: Every action this package writes, registered by the composition root.
ACTIONS: tuple[jasil_audit.AuditAction, ...] = (SYNC_REQUEST,)

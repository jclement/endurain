"""The watch profile rules surface other modules may call.

Writes stage; the caller owns the commit.
"""

import uuid
from typing import Any

from sqlalchemy.orm import Session

import modules.users.users_profile.contracts as users_profile_contracts
import modules.users.users_watch_profile_rules.crud as watch_profile_rules_crud
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema
import modules.users.users_watch_profile_rules.service as watch_profile_rules_service


def get_rule_for_profile_name(
    user_id: uuid.UUID, profile_name: str, db: Session
) -> watch_profile_rules_schema.WatchProfileRuleRead | None:
    """Return the user's rule for a watch activity profile name, compared case-insensitively.

    Args:
        user_id: The owning user.
        profile_name: The profile name an activity's file gives.
        db: Database session.

    Returns:
        The rule, or ``None`` when the user has none for the name.
    """
    return watch_profile_rules_crud.get_rule_for_profile_name(user_id, profile_name, db)


def list_rules(user_id: uuid.UUID, db: Session) -> list[watch_profile_rules_schema.WatchProfileRuleRead]:
    """List every rule of a user, for their profile export.

    Args:
        user_id: The user whose rules to list.
        db: Database session.

    Returns:
        The user's rules, in creation order.
    """
    return watch_profile_rules_crud.get_user_rules(user_id, db)


def restore_profile_rules(
    records: list[dict[str, Any]], user_id: uuid.UUID, ids: users_profile_contracts.ProfileIdMaps, db: Session
) -> int:
    """Stage the watch profile rules of a profile archive; the caller commits.

    Args:
        records: The archived rules.
        user_id: The importing user.
        ids: The ids restored so far; the archived-to-stored gear ids are read from ``"gears"``.
        db: Database session.

    Returns:
        How many rules were staged.
    """
    return watch_profile_rules_service.restore_profile_rules(records, user_id, ids, db)

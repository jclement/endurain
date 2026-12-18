"""Watch profile rules (owg) as the application stores them, for tests on the real database."""

import uuid

from sqlalchemy.orm import Session

import modules.users.users_watch_profile_rules.crud as watch_profile_rules_crud
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema


def make_watch_profile_rule(
    db: Session, user_id: uuid.UUID, **overrides: object
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Stage a watch profile rule through the module's create function (flushed, not committed).

    A user has one rule per profile name, so a test that stages several for one user varies the name.

    Args:
        db: Database session.
        user_id: The rule's owner.
        **overrides: Field values of :class:`~modules.users.users_watch_profile_rules.schema.WatchProfileRuleCreate`,
            which replace the defaults of a "Distance Unicycle" rule that sets the unicycle type.

    Returns:
        The staged rule.
    """
    values: dict[str, object] = {"profile_name": "Distance Unicycle", "activity_type": "unicycle"}
    values.update(overrides)
    return watch_profile_rules_crud.create_user_rule(
        user_id, watch_profile_rules_schema.WatchProfileRuleCreate.model_validate(values), db
    )

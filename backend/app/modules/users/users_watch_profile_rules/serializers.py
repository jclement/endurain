"""ORM↔schema transformation for watch profile rules.

``crud`` calls these at its edges so ORM rows never leave the persistence layer.
"""

import modules.users.users_watch_profile_rules.models as watch_profile_rules_models
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema


def to_read_schema(
    rule: watch_profile_rules_models.UsersWatchProfileRule,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Transform a watch profile rule ORM row into its read schema.

    Args:
        rule: The rule ORM instance.

    Returns:
        The rule as a schema.
    """
    return watch_profile_rules_schema.WatchProfileRuleRead.model_validate(rule)

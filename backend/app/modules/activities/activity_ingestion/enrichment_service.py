"""Re-attach owner-scoped domain context to a freshly-parsed activity.

The file parsers (:mod:`modules.activities.activity_file_import`) are **pure** —
they derive only what the file bytes contain and never touch the DB, privacy
settings or gear. This adapter seam re-attaches the domain context the file
cannot carry:

* the owner's **privacy defaults** (visibility + ``hide_*`` flags),
* the **watch profile rule** (owg fork) — the activity type and gear the owner's rule for the watch activity
  profile the file names gives it,
* the **gear id** — the rule's, else whatever the source already resolved, else the user's
  default gear for the activity type,
* the **provider ids** on a provider sync.

It resolves no *provider* gear itself: the provider knows it is a provider, so
it resolves its own gear and hands ingestion the id. This seam only answers
"and if not, what is the default?".
"""

import uuid

from sqlalchemy.orm import Session

import core.logger as core_logger
import modules.activities.activity.constants as activity_constants
import modules.activities.activity.contracts as activity_contracts
import modules.activities.activity.integration_service as activity_integration
import modules.users.users_default_gear.integration_service as users_default_gear_integration
import modules.users.users_privacy_settings.integration_service as users_privacy_settings_integration
import modules.users.users_privacy_settings.schema as users_privacy_settings_schema
import modules.users.users_watch_profile_rules.integration_service as users_watch_profile_rules_integration
import modules.users.users_watch_profile_rules.schema as users_watch_profile_rules_schema

logger = core_logger.get_logger(__name__)


def apply_privacy_defaults(
    activity: activity_contracts.ActivityCore,
    user_privacy_settings: users_privacy_settings_schema.UserPrivacySettingsRead,
) -> None:
    """Give an activity its owner's privacy defaults, the ``visibility`` and every ``hide_*`` field, in place.

    Args:
        activity: The activity to set them on (mutated in place).
        user_privacy_settings: The activity owner's privacy-settings DTO.
    """
    ups = user_privacy_settings
    activity.visibility = users_privacy_settings_integration.resolve_visibility(ups.default_activity_visibility)
    activity.hide_start_time = ups.hide_activity_start_time or False
    activity.hide_location = ups.hide_activity_location or False
    activity.hide_map = ups.hide_activity_map or False
    activity.hide_hr = ups.hide_activity_hr or False
    activity.hide_calories = ups.hide_activity_calories or False
    activity.hide_power = ups.hide_activity_power or False
    activity.hide_cadence = ups.hide_activity_cadence or False
    activity.hide_elevation = ups.hide_activity_elevation or False
    activity.hide_speed = ups.hide_activity_speed or False
    activity.hide_pace = ups.hide_activity_pace or False
    activity.hide_laps = ups.hide_activity_laps or False
    activity.hide_workout_sets_steps = ups.hide_activity_workout_sets_steps or False
    activity.hide_gear = ups.hide_activity_gear or False


def resolve_gear_id(
    activity_type: int | None,
    user_id: uuid.UUID,
    db: Session,
    *,
    provider_gear_id: uuid.UUID | None = None,
) -> uuid.UUID | None:
    """Resolve the gear id to associate with a parsed activity.

    Prefers the gear the source already resolved (a provider sync matching its
    own synced gear), otherwise falls back to the user's default gear for the
    activity type.

    Args:
        activity_type: The parsed activity's sport-type code (may be ``None``).
        user_id: Owner user id.
        db: Database session.
        provider_gear_id: Gear id the source resolved, when it had one.

    Returns:
        The resolved gear id, or ``None`` when no gear applies.
    """
    gear_id = provider_gear_id
    if gear_id is None and activity_type is not None:
        gear_id = users_default_gear_integration.get_default_gear_for_activity_type(user_id, activity_type, db)
    logger.debug(
        "Resolved gear for a parsed activity",
        extra=core_logger.context(
            user_id=user_id,
            activity_type=activity_type,
            gear_id=gear_id,
            from_provider=provider_gear_id is not None,
        ),
    )
    return gear_id


def find_profile_rule(
    activity: activity_contracts.ActivityCore, user_id: uuid.UUID, db: Session
) -> users_watch_profile_rules_schema.WatchProfileRuleRead | None:
    """Return the owner's watch profile rule for the profile a parsed activity was recorded with.

    A multisport activity takes no rule: its legs do, each by its own profile.

    Args:
        activity: The parsed activity.
        user_id: Owner user id.
        db: Database session.

    Returns:
        The rule, or ``None`` when the file names no profile, the activity is multisport or the owner has no rule
        for the profile.
    """
    if activity.sport_profile_name is None or activity.activity_type is activity_constants.ActivityType.MULTISPORT:
        return None
    return users_watch_profile_rules_integration.get_rule_for_profile_name(user_id, activity.sport_profile_name, db)


def apply_profile_rule_to_stored(
    activity_id: uuid.UUID, parsed: activity_contracts.ActivityCore, user_id: uuid.UUID, db: Session
) -> None:
    """Give a stored activity just recomputed from a better source the type and gear its watch profile rule sets.

    A recompute writes only derived values, so an activity first stored from another copy (a Strava sync) keeps that
    copy's type and gear; the owner's rule for the profile the file names wins over them. The caller commits.

    Args:
        activity_id: The recomputed activity.
        parsed: The activity as the better source parsed it.
        user_id: Owner user id.
        db: Database session.
    """
    rule = find_profile_rule(parsed, user_id, db)
    if rule is None:
        return
    activity_integration.apply_profile_rule(
        activity_id,
        user_id,
        activity_type=rule.activity_type.stored if rule.activity_type is not None else None,
        gear_id=rule.gear_id,
        db=db,
    )
    logger.debug(
        "Applied a watch profile rule to a recomputed activity",
        extra=core_logger.context(activity_id=activity_id, user_id=user_id, rule_id=rule.id),
    )


def enrich_parsed_activity(
    activity: activity_contracts.ActivityCore,
    *,
    user_id: uuid.UUID,
    user_privacy_settings: users_privacy_settings_schema.UserPrivacySettingsRead,
    db: Session,
    from_garmin: bool = False,
    provider_gear_id: uuid.UUID | None = None,
    garminconnect_gear_id: str | None = None,
    garmin_connect_activity_id: int | None = None,
) -> None:
    """Populate owner privacy defaults, the watch profile rule, gear, and Garmin ids on a parsed activity in place.

    The parser produced a domain-free ``Activity`` (no privacy flags, gear, or
    provider ids); this fills those from the owner's context before persistence. A multisport
    activity gets no gear, default or provider's: its legs carry the gear. The owner's rule for the watch
    profile the file names sets the type before the default gear is looked up, and its gear beats the
    provider's and the default; an activity that takes the rule's gear drops the Garmin gear id, so a later
    Garmin gear sync does not put the provider's gear back.

    Args:
        activity: The parsed activity to enrich (mutated in place).
        user_id: Owner user id.
        user_privacy_settings: The owner's privacy-settings DTO.
        db: Database session.
        from_garmin: Whether the activity originates from a Garmin Connect sync.
        provider_gear_id: Gear id the source resolved, when it had one.
        garminconnect_gear_id: The Garmin Connect gear UUID recorded on the
            activity, for a Garmin sync.
        garmin_connect_activity_id: The Garmin Connect activity id, for a Garmin
            sync.
    """
    apply_privacy_defaults(activity, user_privacy_settings)

    rule = find_profile_rule(activity, user_id, db)
    if rule is not None and rule.activity_type is not None:
        activity.activity_type = rule.activity_type
    rule_gear_id = rule.gear_id if rule is not None else None

    # A multisport activity has no gear of its own; its legs carry it.
    has_gear = activity.activity_type is not activity_constants.ActivityType.MULTISPORT
    activity.gear_id = (
        rule_gear_id
        or resolve_gear_id(
            activity.activity_type.stored,
            user_id,
            db,
            provider_gear_id=provider_gear_id,
        )
        if has_gear
        else None
    )

    if from_garmin:
        activity.garminconnect_activity_id = garmin_connect_activity_id
        activity.garminconnect_gear_id = garminconnect_gear_id if has_gear and rule_gear_id is None else None
        logger.debug(
            "Attached Garmin provider ids to a parsed activity",
            extra=core_logger.context(
                user_id=user_id,
                garminconnect_activity_id=garmin_connect_activity_id,
            ),
        )

    logger.debug(
        "Enriched a parsed activity with owner context",
        extra=core_logger.context(
            user_id=user_id,
            visibility=activity.visibility,
            gear_id=activity.gear_id,
            profile_rule_id=rule.id if rule is not None else None,
        ),
    )

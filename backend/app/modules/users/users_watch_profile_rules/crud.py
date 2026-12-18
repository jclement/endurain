"""CRUD operations for watch profile rules."""

import uuid
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import core.etag as core_etag
import core.exceptions as core_exceptions
import core.sanitization as core_sanitization
import modules.users.users_watch_profile_rules.models as watch_profile_rules_models
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema
import modules.users.users_watch_profile_rules.serializers as watch_profile_rules_serializers

_COLLATION = core_sanitization.CASE_INSENSITIVE_COLLATION

_Rule = watch_profile_rules_models.UsersWatchProfileRule


def _flush_rule(db: Session) -> None:
    """Flush a staged rule, turning a clash with another of the user's rules into a conflict.

    The database enforces one rule per user and profile name, compared case-insensitively, so two concurrent
    requests cannot both succeed.

    Args:
        db: Database session holding the staged rule.

    Raises:
        ConflictError: If the user already has a rule for this profile name.
    """
    try:
        db.flush()
    except IntegrityError as err:
        raise core_exceptions.ConflictError("User already has a rule for this watch profile name.") from err


def _select_rule(
    user_id: uuid.UUID, rule_id: uuid.UUID, db: Session
) -> watch_profile_rules_models.UsersWatchProfileRule:
    """Select one of a user's rules as an ORM row.

    Args:
        user_id: The ID of the user.
        rule_id: The ID of the rule.
        db: Database session.

    Returns:
        The rule ORM row.

    Raises:
        NotFoundError: If the user has no such rule.
    """
    stmt = select(_Rule).where(_Rule.user_id == user_id, _Rule.id == rule_id)
    db_rule = db.execute(stmt).scalar_one_or_none()
    if db_rule is None:
        raise core_exceptions.NotFoundError("Watch profile rule not found")
    return db_rule


def get_user_rules(user_id: uuid.UUID, db: Session) -> list[watch_profile_rules_schema.WatchProfileRuleRead]:
    """Retrieve every rule of a user, in creation order.

    Args:
        user_id: The ID of the user.
        db: Database session.

    Returns:
        The user's rules.
    """
    stmt = select(_Rule).where(_Rule.user_id == user_id).order_by(_Rule.created_at, _Rule.id)
    return [watch_profile_rules_serializers.to_read_schema(rule) for rule in db.execute(stmt).scalars().all()]


def get_user_rules_page(
    user_id: uuid.UUID, db: Session, *, limit: int, offset: int
) -> list[watch_profile_rules_schema.WatchProfileRuleRead]:
    """Retrieve one window of a user's rules, ordered by profile name.

    Args:
        user_id: The ID of the user.
        db: Database session.
        limit: The most rules to return.
        offset: How many rules to skip.

    Returns:
        The rules in the window.
    """
    stmt = (
        select(_Rule)
        .where(_Rule.user_id == user_id)
        .order_by(_Rule.profile_name.collate(_COLLATION), _Rule.id)
        .limit(limit)
        .offset(offset)
    )
    return [watch_profile_rules_serializers.to_read_schema(rule) for rule in db.execute(stmt).scalars().all()]


def count_user_rules(user_id: uuid.UUID, db: Session) -> int:
    """Count a user's rules.

    Args:
        user_id: The ID of the user.
        db: Database session.

    Returns:
        The number of rules.
    """
    return db.execute(select(func.count(_Rule.id)).where(_Rule.user_id == user_id)).scalar_one()


def get_user_rule(
    user_id: uuid.UUID, rule_id: uuid.UUID, db: Session
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Retrieve one of a user's rules.

    Args:
        user_id: The ID of the user.
        rule_id: The ID of the rule.
        db: Database session.

    Returns:
        The rule.

    Raises:
        NotFoundError: If the user has no such rule.
    """
    return watch_profile_rules_serializers.to_read_schema(_select_rule(user_id, rule_id, db))


def get_rule_for_profile_name(
    user_id: uuid.UUID, profile_name: str, db: Session
) -> watch_profile_rules_schema.WatchProfileRuleRead | None:
    """Retrieve the user's rule for a watch profile name, compared case-insensitively.

    Args:
        user_id: The ID of the user.
        profile_name: The profile name a file gives.
        db: Database session.

    Returns:
        The rule, or ``None`` when the user has none for the name.
    """
    stmt = select(_Rule).where(_Rule.user_id == user_id, _Rule.profile_name.collate(_COLLATION) == profile_name.strip())
    db_rule = db.execute(stmt).scalar_one_or_none()
    return watch_profile_rules_serializers.to_read_schema(db_rule) if db_rule is not None else None


def create_user_rule(
    user_id: uuid.UUID,
    rule: watch_profile_rules_schema.WatchProfileRuleCreate,
    db: Session,
    *,
    created_at: datetime | None = None,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Stage a new rule (flushed, not committed).

    Args:
        user_id: The ID of the user.
        rule: The rule to create.
        db: Database session.
        created_at: Creation time to store; the transaction time when omitted.

    Returns:
        The created rule.

    Raises:
        ConflictError: If the user already has a rule for this profile name.
    """
    db_rule = _Rule(
        user_id=user_id,
        profile_name=rule.profile_name,
        activity_type=rule.activity_type.stored if rule.activity_type is not None else None,
        gear_id=rule.gear_id,
    )
    if created_at is not None:
        db_rule.created_at = created_at
    db.add(db_rule)
    _flush_rule(db)
    db.refresh(db_rule)
    return watch_profile_rules_serializers.to_read_schema(db_rule)


def update_user_rule(
    user_id: uuid.UUID,
    rule_id: uuid.UUID,
    rule: watch_profile_rules_schema.WatchProfileRuleUpdate,
    db: Session,
    *,
    if_match: str,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Stage the replacement of a user's rule (flushed, not committed).

    Args:
        user_id: The ID of the user who owns the rule.
        rule_id: The rule to replace.
        rule: The rule's new values.
        db: Database session.
        if_match: The ``If-Match`` precondition.

    Returns:
        The updated rule.

    Raises:
        NotFoundError: If the user has no such rule.
        ConflictError: If the new profile name matches another of the user's rules.
        PreconditionFailedError: When ``if_match`` does not name the row's version.
    """
    db_rule = _select_rule(user_id, rule_id, db)
    core_etag.require_if_match(if_match, db_rule.version, "watch profile rule")

    # The update is the whole rule: a type or gear the body leaves out is cleared, not kept from the old rule.
    db_rule.profile_name = rule.profile_name
    db_rule.activity_type = rule.activity_type.stored if rule.activity_type is not None else None
    db_rule.gear_id = rule.gear_id

    _flush_rule(db)
    db.refresh(db_rule)
    return watch_profile_rules_serializers.to_read_schema(db_rule)


def delete_user_rule(user_id: uuid.UUID, rule_id: uuid.UUID, db: Session, *, if_match: str) -> None:
    """Stage the deletion of a user's rule (flushed, not committed).

    Args:
        user_id: The ID of the user who owns the rule.
        rule_id: The ID of the rule to delete.
        db: Database session.
        if_match: The ``If-Match`` precondition, checked against the very row that is deleted.

    Raises:
        NotFoundError: If the user has no such rule.
        PreconditionFailedError: When ``if_match`` does not name the row's version.
    """
    db_rule = _select_rule(user_id, rule_id, db)
    core_etag.require_if_match(if_match, db_rule.version, "watch profile rule")
    db.delete(db_rule)
    db.flush()


def user_rule_exists(user_id: uuid.UUID, rule_id: uuid.UUID, db: Session) -> bool:
    """Report whether a user has a rule.

    Args:
        user_id: The ID of the user.
        rule_id: The ID of the rule.
        db: Database session.

    Returns:
        True when the user has such a rule.
    """
    stmt = select(select(_Rule.id).where(_Rule.user_id == user_id, _Rule.id == rule_id).exists())
    return bool(db.execute(stmt).scalar())

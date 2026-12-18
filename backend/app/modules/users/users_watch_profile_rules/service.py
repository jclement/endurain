"""Application logic for watch profile rules.

Decides who may edit which rule and which gear it may point at, and owns the commit for the user's own
requests. What other modules may consume lives in
:mod:`modules.users.users_watch_profile_rules.integration_service`.
"""

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from pydantic import ValidationError
from sqlalchemy.orm import Session

import core.etag as core_etag
import core.logger as core_logger
import core.pagination as core_pagination
import modules.gears.gear.constants as gears_constants
import modules.gears.gear.integration_service as gears_integration
import modules.users.users_profile.contracts as users_profile_contracts
import modules.users.users_watch_profile_rules.crud as watch_profile_rules_crud
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema

logger = core_logger.get_logger(__name__)


def list_rules(
    user_id: uuid.UUID, page: core_pagination.PageParams, db: Session
) -> watch_profile_rules_schema.WatchProfileRulePage:
    """List one page of a user's rules.

    Args:
        user_id: The user whose rules to list.
        page: The requested window.
        db: Database session.

    Returns:
        The page of rules, ordered by profile name.
    """
    rules = watch_profile_rules_crud.get_user_rules_page(user_id, db, limit=page.num_records, offset=page.offset)
    total = watch_profile_rules_crud.count_user_rules(user_id, db)
    return watch_profile_rules_schema.WatchProfileRulePage.build(rules, total, page.page_number, page.num_records)


def get_rule(user_id: uuid.UUID, rule_id: uuid.UUID, db: Session) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Return one of a user's rules.

    Args:
        user_id: The user who owns the rule.
        rule_id: The rule to fetch.
        db: Database session.

    Returns:
        The rule.

    Raises:
        NotFoundError: If the user has no such rule.
    """
    return watch_profile_rules_crud.get_user_rule(user_id, rule_id, db)


def create_rule(
    user_id: uuid.UUID, rule: watch_profile_rules_schema.WatchProfileRuleCreate, db: Session
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Create a rule for a user and commit.

    Args:
        user_id: The user the rule belongs to.
        rule: The rule to create.
        db: Database session.

    Returns:
        The created rule.

    Raises:
        NotFoundError: If the rule's gear is not the user's.
        ConflictError: If the user already has a rule for this profile name.
    """
    gears_integration.require_owned_gears(user_id, [rule.gear_id], db)
    created = watch_profile_rules_crud.create_user_rule(user_id, rule, db)
    db.commit()
    logger.info("Watch profile rule created", extra=core_logger.context(user_id=user_id, rule_id=created.id))
    return created


def update_rule(
    user_id: uuid.UUID,
    rule_id: uuid.UUID,
    rule: watch_profile_rules_schema.WatchProfileRuleUpdate,
    db: Session,
    *,
    if_match: str,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Replace a user's rule and commit.

    Args:
        user_id: The user who owns the rule.
        rule_id: The rule to replace.
        rule: The rule's new values.
        db: Database session.
        if_match: The ``If-Match`` precondition.

    Returns:
        The updated rule.

    Raises:
        NotFoundError: If the user has no such rule, or the rule's gear is not the user's.
        ConflictError: If the new profile name matches another of the user's rules.
        PreconditionFailedError: If the rule changed since the client read it.
    """
    with core_etag.refuse_stale_write(
        db,
        "watch profile rule",
        lambda: watch_profile_rules_crud.user_rule_exists(user_id, rule_id, db),
        "Watch profile rule not found",
    ):
        gears_integration.require_owned_gears(user_id, [rule.gear_id], db)
        updated = watch_profile_rules_crud.update_user_rule(user_id, rule_id, rule, db, if_match=if_match)
        db.commit()
    logger.info("Watch profile rule updated", extra=core_logger.context(user_id=user_id, rule_id=updated.id))
    return updated


def delete_rule(user_id: uuid.UUID, rule_id: uuid.UUID, db: Session, *, if_match: str) -> None:
    """Delete a user's rule and commit.

    Args:
        user_id: The user who owns the rule.
        rule_id: The rule to delete.
        db: Database session.
        if_match: The ``If-Match`` precondition.

    Raises:
        NotFoundError: If the user has no such rule.
        PreconditionFailedError: If the rule changed since the client read it.
    """
    with core_etag.refuse_stale_write(
        db,
        "watch profile rule",
        lambda: watch_profile_rules_crud.user_rule_exists(user_id, rule_id, db),
        "Watch profile rule not found",
    ):
        watch_profile_rules_crud.delete_user_rule(user_id, rule_id, db, if_match=if_match)
        db.commit()
    logger.info("Watch profile rule deleted", extra=core_logger.context(user_id=user_id, rule_id=rule_id))


def restore_profile_rules(
    records: list[dict[str, Any]], user_id: uuid.UUID, ids: users_profile_contracts.ProfileIdMaps, db: Session
) -> int:
    """Stage the watch profile rules of a profile archive, moved onto the restored gears; the caller commits.

    A rule whose gear was not restored keeps its type and loses its gear; one left with neither, or naming a profile
    the user already has a rule for, or otherwise invalid, is skipped.

    Args:
        records: The archived rules.
        user_id: The importing user.
        ids: The ids restored so far; the archived-to-stored gear ids are read from ``"gears"``.
        db: Database session.

    Returns:
        How many rules were staged.
    """
    gears_id_mapping = ids.get(gears_constants.PROFILE_ARCHIVE_KEY, {})
    restored = 0
    imported_at = datetime.now(UTC)
    for record in records:
        archived_gear_id = users_profile_contracts.archived_id(record.get("gear_id"))
        record = users_profile_contracts.without_row_identity(record)
        record["gear_id"] = gears_id_mapping.get(archived_gear_id) if archived_gear_id is not None else None
        try:
            rule = watch_profile_rules_schema.WatchProfileRuleCreate(**record)
        except ValidationError:
            logger.warning("Skipped an invalid watch profile rule")
            continue
        if watch_profile_rules_crud.get_rule_for_profile_name(user_id, rule.profile_name, db) is not None:
            logger.warning("Skipped a watch profile rule for a profile name the user already has a rule for")
            continue
        # Rising timestamps keep the archive order, as every rule would otherwise share the transaction time.
        watch_profile_rules_crud.create_user_rule(
            user_id, rule, db, created_at=imported_at + timedelta(microseconds=restored)
        )
        restored += 1

    logger.debug("Imported watch profile rules", extra=core_logger.context(count=restored))
    return restored

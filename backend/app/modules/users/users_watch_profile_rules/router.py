"""Watch profile rules API endpoints."""

from fastapi import APIRouter, Request, Response, Security, status

import core.dependencies as core_dependencies
import core.etag as core_etag
import core.idempotency as core_idempotency
import core.location as core_location
import core.pagination as core_pagination
import core.rate_limit as core_rate_limit
import modules.auth.dependencies as auth_dependencies
import modules.users.users_watch_profile_rules.schema as watch_profile_rules_schema
import modules.users.users_watch_profile_rules.service as watch_profile_rules_service

# Define the API router
router = APIRouter()


@router.get(
    "",
    response_model=watch_profile_rules_schema.WatchProfileRulePage,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account"])],
)
def get_watch_profile_rules(
    token_user_id: auth_dependencies.CurrentUserId,
    page: core_pagination.ListPage,
    db: core_dependencies.DbSession,
) -> watch_profile_rules_schema.WatchProfileRulePage:
    """Retrieve one page of the authenticated user's watch profile rules, ordered by profile name."""
    return watch_profile_rules_service.list_rules(token_user_id, page, db)


@router.get(
    "/{rule_id}",
    response_model=watch_profile_rules_schema.WatchProfileRuleRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account"])],
)
def get_watch_profile_rule(
    rule_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Retrieve one of the authenticated user's watch profile rules; its ``ETag`` is the version for ``If-Match``."""
    rule = watch_profile_rules_service.get_rule(token_user_id, rule_id, db)
    core_etag.set_etag(response, rule.version)
    return rule


@router.post(
    "",
    response_model=watch_profile_rules_schema.WatchProfileRuleRead,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account"]), core_idempotency.Idempotent],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def create_watch_profile_rule(
    request: Request,
    rule: watch_profile_rules_schema.WatchProfileRuleCreate,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Create a watch profile rule, which gives the activities imported with its profile a type and gear."""
    created = watch_profile_rules_service.create_rule(token_user_id, rule, db)
    core_location.set_location(response, request, "get_watch_profile_rule", rule_id=created.id)
    core_etag.set_etag(response, created.version)
    return created


@router.put(
    "/{rule_id}",
    response_model=watch_profile_rules_schema.WatchProfileRuleRead,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def update_watch_profile_rule(
    request: Request,
    rule_id: core_dependencies.UuidId,
    rule: watch_profile_rules_schema.WatchProfileRuleUpdate,
    token_user_id: auth_dependencies.CurrentUserId,
    db: core_dependencies.DbSession,
    response: Response,
    if_match: core_dependencies.IfMatch,
) -> watch_profile_rules_schema.WatchProfileRuleRead:
    """Replace one of the authenticated user's watch profile rules."""
    updated = watch_profile_rules_service.update_rule(token_user_id, rule_id, rule, db, if_match=if_match)
    core_etag.set_etag(response, updated.version)
    return updated


@router.delete(
    "/{rule_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    response_model=None,
    dependencies=[Security(auth_dependencies.check_scopes, scopes=["account"])],
)
@core_rate_limit.limiter.limit(core_rate_limit.WRITE)
def delete_watch_profile_rule(
    request: Request,
    rule_id: core_dependencies.UuidId,
    token_user_id: auth_dependencies.CurrentUserId,
    if_match: core_dependencies.IfMatch,
    db: core_dependencies.DbSession,
) -> None:
    """Delete one of the authenticated user's watch profile rules."""
    watch_profile_rules_service.delete_rule(token_user_id, rule_id, db, if_match=if_match)

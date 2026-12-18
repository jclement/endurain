"""Watch profile rule Pydantic schemas."""

import uuid
from typing import Annotated, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StrictInt, StrictStr, model_validator
from pydantic_core import PydanticCustomError

import core.pagination as core_pagination
import core.types as core_types
import modules.activities.activity.constants as activity_constants
import modules.activities.activity.schema as activity_schema

#: A profile name a client sends: a display name without the surrounding whitespace a watch never shows.
ProfileName = Annotated[core_types.DisplayName, AfterValidator(str.strip)]


class _WatchProfileRuleWrite(BaseModel):
    """What a client writes of a rule: the whole rule, as ``PUT`` replaces it.

    Attributes:
        profile_name: Watch activity profile name the rule matches, case-insensitively.
        activity_type: Activity type an activity recorded with the profile takes; ``None`` keeps the file's.
        gear_id: Gear an activity recorded with the profile takes; ``None`` leaves the gear to the usual defaults.
    """

    profile_name: ProfileName = Field(
        description="Watch activity profile name the rule matches, case-insensitively, such as `Distance Unicycle`"
    )
    activity_type: activity_constants.ActivityType | None = Field(
        default=None,
        description="Activity type an activity recorded with the profile takes; null keeps the type the file gives",
    )
    gear_id: uuid.UUID | None = Field(
        default=None,
        description=(
            "Gear an activity recorded with the profile takes, ahead of a provider's and the default gear; null "
            "leaves the gear to them"
        ),
    )

    model_config = ConfigDict(extra="forbid")

    @model_validator(mode="after")
    def _sets_type_or_gear(self) -> Self:
        """Require a rule to set a type or a gear, and refuse the multisport type, which only a group has.

        Returns:
            The rule.

        Raises:
            PydanticCustomError: When the rule sets neither, or sets the multisport type.
        """
        if self.activity_type is None and self.gear_id is None:
            raise PydanticCustomError("empty_rule", "A rule must set an activity type, a gear or both")
        if self.activity_type is activity_constants.ActivityType.MULTISPORT:
            raise PydanticCustomError("multisport_rule", "A rule cannot set the multisport type")
        return self


class WatchProfileRuleCreate(_WatchProfileRuleWrite):
    """Schema for creating a watch profile rule."""


class WatchProfileRuleUpdate(_WatchProfileRuleWrite):
    """Schema for replacing a watch profile rule.

    The rule is named by the path, so the body carries neither an id nor an owner.
    """


class WatchProfileRuleRead(BaseModel):
    """Schema for reading a watch profile rule.

    Attributes:
        id: Unique identifier for the rule.
        user_id: User who owns the rule.
        profile_name: Watch activity profile name the rule matches, case-insensitively.
        activity_type: Activity type an activity recorded with the profile takes; ``None`` keeps the file's.
        gear_id: Gear an activity recorded with the profile takes; ``None`` leaves the gear to the usual defaults.
        version: Optimistic-concurrency counter, also sent as the ETag.
    """

    id: uuid.UUID = Field(..., description="Unique identifier for the rule")
    user_id: uuid.UUID = Field(..., description="User who owns this rule")
    profile_name: StrictStr = Field(..., max_length=250, description="Watch activity profile name the rule matches")
    activity_type: activity_schema.StoredActivityType | None = Field(
        default=None, description="Activity type an activity recorded with the profile takes"
    )
    gear_id: uuid.UUID | None = Field(default=None, description="Gear an activity recorded with the profile takes")
    version: StrictInt = Field(default=1, ge=1, description="Optimistic-concurrency counter, also sent as the ETag")

    model_config = ConfigDict(from_attributes=True, extra="forbid")


#: One page of a user's watch profile rules.
WatchProfileRulePage = core_pagination.Page[WatchProfileRuleRead]

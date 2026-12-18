import type { ActivityType } from '@/features/activities/types'
import type { Schemas } from '@/types'

/** Raw watch profile rule payload (snake_case wire shape). */
export type WatchProfileRuleDto = Schemas['WatchProfileRuleRead']

/** Create body for a new rule. */
export type WatchProfileRuleCreateDto = Schemas['WatchProfileRuleCreate']

/** Replace body for a rule (the whole rule; what it leaves out is cleared). */
export type WatchProfileRuleUpdateDto = Schemas['WatchProfileRuleUpdate']

/**
 * A rule (owg fork) that gives an activity imported from a FIT file the type and gear of the watch
 * activity profile it was recorded with. Mapped from {@link WatchProfileRuleDto} at the service boundary.
 *
 * @property id - Stable unique identifier.
 * @property profileName - The watch profile name the rule matches, case-insensitively.
 * @property activityType - The type the activity takes, or `null` to keep the file's.
 * @property gearId - The gear the activity takes, or `null` to leave it to the defaults.
 */
export interface WatchProfileRule {
  id: string
  /** The row version, sent back in `If-Match` so an edit of a stale copy is refused. */
  version: number
  profileName: string
  activityType: ActivityType | null
  gearId: string | null
}

/** The editable rule fields shared by create and replace. At least one of type and gear is set. */
export type WatchProfileRuleInput = Omit<WatchProfileRule, 'id' | 'version'>

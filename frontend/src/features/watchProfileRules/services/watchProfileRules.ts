import type {
  WatchProfileRule,
  WatchProfileRuleCreateDto,
  WatchProfileRuleDto,
  WatchProfileRuleInput,
  WatchProfileRuleUpdateDto,
} from '@/features/watchProfileRules/types'

import { apiFetch } from '@/services/http'
import { ifMatchHeaders, rowVersion } from '@/services/ifMatch'
import { fetchAllPages } from '@/services/pagination'

const RULES_PATH = '/profile/watch-profile-rules'

/**
 * Maps a raw rule payload to the clean {@link WatchProfileRule} model.
 *
 * @param dto - Raw rule payload from the backend.
 * @returns The normalized rule.
 */
export function mapWatchProfileRule(dto: WatchProfileRuleDto): WatchProfileRule {
  return {
    id: dto.id,
    version: rowVersion(dto.version),
    profileName: dto.profile_name,
    activityType: dto.activity_type ?? null,
    gearId: dto.gear_id ?? null,
  }
}

/**
 * Builds the wire body shared by create and replace. Every field is sent, so a replace clears what
 * the input leaves `null`.
 *
 * @param input - The clean rule input from the form.
 * @returns The snake-cased body.
 */
function toWire(
  input: WatchProfileRuleInput,
): WatchProfileRuleCreateDto & WatchProfileRuleUpdateDto {
  return {
    profile_name: input.profileName,
    activity_type: input.activityType,
    gear_id: input.gearId,
  }
}

/**
 * Fetches every watch profile rule of the authenticated user, ordered by profile name.
 *
 * @param signal - Optional abort signal for cancellation.
 * @returns The rules, mapped to the clean model.
 * @throws {HttpError} When the request fails.
 */
export async function fetchWatchProfileRules(signal?: AbortSignal): Promise<WatchProfileRule[]> {
  const dtos = await fetchAllPages<WatchProfileRuleDto>(RULES_PATH, undefined, { signal })
  return dtos.map(mapWatchProfileRule)
}

/**
 * Creates a watch profile rule for the authenticated user.
 *
 * @param input - The clean rule input.
 * @returns The created rule.
 * @throws {HttpError} When the request fails (`409` when a rule names the profile already).
 */
export async function createWatchProfileRule(
  input: WatchProfileRuleInput,
): Promise<WatchProfileRule> {
  const dto = await apiFetch<WatchProfileRuleDto>(RULES_PATH, {
    method: 'POST',
    body: JSON.stringify(toWire(input)),
    idempotent: true,
  })
  return mapWatchProfileRule(dto)
}

/**
 * Replaces a watch profile rule of the authenticated user.
 *
 * @param id - The rule id.
 * @param input - The clean rule input.
 * @param version - The rule version the form was loaded at, for `If-Match`.
 * @returns The updated rule.
 * @throws {HttpError} When the request fails, including `412` when stale.
 */
export async function updateWatchProfileRule(
  id: string,
  input: WatchProfileRuleInput,
  version: number,
): Promise<WatchProfileRule> {
  const dto = await apiFetch<WatchProfileRuleDto>(`${RULES_PATH}/${id}`, {
    method: 'PUT',
    headers: ifMatchHeaders(version),
    body: JSON.stringify(toWire(input)),
  })
  return mapWatchProfileRule(dto)
}

/**
 * Deletes a watch profile rule of the authenticated user.
 *
 * @param id - The rule id.
 * @param version - The rule version the list was read at, for `If-Match`.
 * @throws {HttpError} When the request fails (`412` when the rule changed since it was read).
 */
export async function deleteWatchProfileRule(id: string, version: number): Promise<void> {
  await apiFetch(`${RULES_PATH}/${id}`, {
    method: 'DELETE',
    headers: ifMatchHeaders(version),
    responseType: 'void',
  })
}

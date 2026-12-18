import type { StravaSync, StravaSyncDto, StravaVisibility } from '@/features/stravaSync/types'
import type { Schemas } from '@/types'

import { apiFetch } from '@/services/http'

/**
 * Maps the wire sync to the shape the activity page shows.
 *
 * @param dto - The sync as the server answers it.
 * @returns The sync.
 */
function mapStravaSync(dto: StravaSyncDto): StravaSync {
  return {
    status: dto.status ?? null,
    stravaUrl: dto.strava_url ?? null,
    isPushPending: dto.is_push_pending ?? false,
    lastError: dto.last_error ?? null,
  }
}

/**
 * Reads the Strava sync of one of the user's activities.
 *
 * @param activityId - The activity.
 * @returns The sync.
 * @throws {HttpError} When the request fails, including 404 for another user's activity.
 */
export async function fetchStravaSync(activityId: string): Promise<StravaSync> {
  return mapStravaSync(await apiFetch<StravaSyncDto>(`/activities/${activityId}/strava-sync`))
}

/**
 * Asks for one of the user's activities to be synced to Strava. A background pass uploads it.
 *
 * @param activityId - The activity.
 * @param visibility - Who may see the activity on Strava.
 * @returns The sync.
 * @throws {HttpError} When the request fails.
 */
export async function requestStravaSync(
  activityId: string,
  visibility: StravaVisibility,
): Promise<StravaSync> {
  const payload: Schemas['StravaSyncRequest'] = { visibility }
  const dto = await apiFetch<StravaSyncDto>(`/activities/${activityId}/strava-sync`, {
    method: 'POST',
    body: JSON.stringify(payload),
  })
  return mapStravaSync(dto)
}

import type { Schemas } from '@/types'

/** Wire shape of an activity's Strava sync. */
export type StravaSyncDto = Schemas['StravaSyncRead']

/** Where an activity's Strava sync is. */
export type StravaSyncStatus = NonNullable<StravaSyncDto['status']>

/** Who may see an activity on Strava, as the sync asks for it. */
export type StravaVisibility = NonNullable<Schemas['StravaSyncRequest']['visibility']>

/** An activity's Strava sync, as the activity page shows it to its owner. */
export interface StravaSync {
  /** Where the sync is; `null` when none was asked for. */
  status: StravaSyncStatus | null
  /** Where Strava shows the activity, once it holds it. */
  stravaUrl: string | null
  /** Whether an edit is waiting to be pushed to Strava. */
  isPushPending: boolean
  /** Why the upload, or the latest push of an edit, failed. */
  lastError: string | null
}

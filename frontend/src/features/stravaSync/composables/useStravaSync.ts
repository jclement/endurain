import { computed, type MaybeRefOrGetter, toValue } from 'vue'
import { useMutation, useQuery, useQueryClient } from '@tanstack/vue-query'

import type { StravaSync, StravaVisibility } from '@/features/stravaSync/types'

import { queryKeys } from '@/services/queryKeys'
import { fetchStravaSync, requestStravaSync } from '@/features/stravaSync/services/stravaSync'

/** How often a sync with work in flight is read again: the server works on it once a minute. */
const IN_FLIGHT_REFETCH_MS = 15_000

/**
 * Whether the server still has work to do on a sync.
 *
 * @param sync - The sync, or `undefined` before it is read.
 * @returns `true` while the upload is pending or processing, or an edit waits to be pushed.
 */
export function isStravaSyncInFlight(sync: StravaSync | undefined): boolean {
  return sync?.status === 'pending' || sync?.status === 'uploading' || !!sync?.isPushPending
}

/**
 * Reads the Strava sync of one of the user's activities, again every few seconds while work is in flight.
 *
 * @param activityId - The activity, or `null` while unknown.
 * @returns The query.
 */
export function useStravaSyncQuery(activityId: MaybeRefOrGetter<string | null>) {
  return useQuery<StravaSync>({
    queryKey: computed(() => queryKeys.activities.stravaSync(toValue(activityId) ?? '')),
    queryFn: () => fetchStravaSync(toValue(activityId) ?? ''),
    enabled: computed(() => !!toValue(activityId)),
    refetchInterval: (query) =>
      isStravaSyncInFlight(query.state.data) ? IN_FLIGHT_REFETCH_MS : false,
  })
}

/**
 * Asks for an activity to be synced to Strava, and stores the answer as its sync.
 *
 * @returns The mutation.
 */
export function useRequestStravaSyncMutation() {
  const client = useQueryClient()
  return useMutation<StravaSync, Error, { activityId: string; visibility: StravaVisibility }>({
    mutationFn: ({ activityId, visibility }) => requestStravaSync(activityId, visibility),
    onSuccess: (sync, { activityId }) => {
      client.setQueryData(queryKeys.activities.stravaSync(activityId), sync)
    },
  })
}

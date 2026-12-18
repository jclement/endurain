import { storeToRefs } from 'pinia'
import { useQuery } from '@tanstack/vue-query'

import type { WatchProfileRule, WatchProfileRuleInput } from '@/features/watchProfileRules/types'

import { useInvalidatingMutation } from '@/composables/useInvalidatingMutation'
import { queryKeys } from '@/services/queryKeys'
import { useAuthStore } from '@/features/auth/stores/auth'
import {
  createWatchProfileRule,
  deleteWatchProfileRule,
  fetchWatchProfileRules,
  updateWatchProfileRule,
} from '@/features/watchProfileRules/services/watchProfileRules'

/**
 * The authenticated user's watch profile rules. Gated on authentication so it never fires on the
 * login screen.
 *
 * @returns The TanStack Query result for the rules.
 */
export function useWatchProfileRulesQuery() {
  const { isAuthenticated } = storeToRefs(useAuthStore())

  return useQuery({
    queryKey: queryKeys.watchProfileRules.list(),
    queryFn: ({ signal }) => fetchWatchProfileRules(signal),
    enabled: isAuthenticated,
  })
}

/**
 * Create mutation. Invalidates the rules on settle so the list refetches the server's state.
 *
 * @returns The TanStack Query mutation for creating a rule.
 */
export function useCreateWatchProfileRuleMutation() {
  return useInvalidatingMutation<WatchProfileRule, WatchProfileRuleInput>({
    mutationKey: queryKeys.watchProfileRules.all(),
    mutationFn: (input) => createWatchProfileRule(input),
  })
}

/**
 * Replace mutation. Invalidates the rules on settle.
 *
 * @returns The TanStack Query mutation for replacing a rule.
 */
export function useUpdateWatchProfileRuleMutation() {
  return useInvalidatingMutation<
    WatchProfileRule,
    { id: string; input: WatchProfileRuleInput; version: number }
  >({
    mutationKey: queryKeys.watchProfileRules.all(),
    mutationFn: ({ id, input, version }) => updateWatchProfileRule(id, input, version),
  })
}

/**
 * Delete mutation. Invalidates the rules on settle.
 *
 * @returns The TanStack Query mutation for deleting a rule.
 */
export function useDeleteWatchProfileRuleMutation() {
  return useInvalidatingMutation<void, { id: string; version: number }>({
    mutationKey: queryKeys.watchProfileRules.all(),
    mutationFn: ({ id, version }) => deleteWatchProfileRule(id, version),
  })
}

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { Pencil, Plus, Trash2, Watch } from '@lucide/vue'

import type { Gear } from '@/features/gears/types'
import type { WatchProfileRule } from '@/features/watchProfileRules/types'

import WatchProfileRuleFormDialog from '@/features/watchProfileRules/components/WatchProfileRuleFormDialog.vue'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { EmptyState } from '@/components/ui/empty-state'
import { ErrorState } from '@/components/ui/error-state'
import { Skeleton } from '@/components/ui/skeleton'
import { useToasts } from '@/composables/useToasts'
import { isStaleWrite } from '@/services/ifMatch'
import { presentActivityType } from '@/features/activities/utils/activityType'
import { useGearTypeOptionsQuery } from '@/features/profile/composables/useDefaultGear'
import {
  useDeleteWatchProfileRuleMutation,
  useWatchProfileRulesQuery,
} from '@/features/watchProfileRules/composables/useWatchProfileRules'

const { t } = useI18n()
const toasts = useToasts()

const rulesQuery = useWatchProfileRulesQuery()
// The gears the default-gear selectors offer are the ones a rule may set too.
const gearsQuery = useGearTypeOptionsQuery()
const deleteMutation = useDeleteWatchProfileRuleMutation()

const rules = computed(() => rulesQuery.data.value ?? [])
const gears = computed<Gear[]>(() =>
  Object.values(gearsQuery.data.value ?? {})
    .flat()
    .sort((a, b) => a.nickname.localeCompare(b.nickname)),
)
const isLoading = computed(() => rulesQuery.isPending.value || gearsQuery.isPending.value)
const isError = computed(() => rulesQuery.isError.value || gearsQuery.isError.value)

/** Refetches both backing queries after an error. */
function retry(): void {
  void rulesQuery.refetch()
  void gearsQuery.refetch()
}

/**
 * What a rule does, as one line: the type and gear it sets.
 *
 * @param rule - The rule.
 * @returns The translated summary.
 */
function summary(rule: WatchProfileRule): string {
  const type = rule.activityType
    ? t(presentActivityType(rule.activityType).labelKey)
    : t('settings.profile.watchProfileRules.list.keepType')
  const gear = rule.gearId
    ? (gears.value.find((candidate) => candidate.id === rule.gearId)?.nickname ??
      t('settings.profile.watchProfileRules.list.unknownGear'))
    : t('settings.profile.watchProfileRules.list.defaultGear')
  return `${type} · ${gear}`
}

// Add/edit dialog state. A `null` target means "add".
const isFormOpen = ref(false)
const ruleToEdit = ref<WatchProfileRule | null>(null)

/** Opens the dialog in add mode. */
function openAdd(): void {
  ruleToEdit.value = null
  isFormOpen.value = true
}

/** Opens the dialog in edit mode for the given rule. */
function openEdit(rule: WatchProfileRule): void {
  ruleToEdit.value = rule
  isFormOpen.value = true
}

// Delete confirmation state.
const isDeleteOpen = ref(false)
const ruleToDelete = ref<WatchProfileRule | null>(null)

/** Opens the delete confirmation for the given rule. */
function openDelete(rule: WatchProfileRule): void {
  ruleToDelete.value = rule
  isDeleteOpen.value = true
}

/** Deletes the pending rule and reports the outcome. */
function confirmDelete(): void {
  const rule = ruleToDelete.value
  if (!rule) {
    return
  }
  deleteMutation.mutate(
    { id: rule.id, version: rule.version },
    {
      onSuccess: () => {
        isDeleteOpen.value = false
        toasts.success(t('settings.profile.watchProfileRules.delete.success'))
      },
      onError: (error) => {
        if (isStaleWrite(error)) {
          isDeleteOpen.value = false
        }
        toasts.error(
          isStaleWrite(error)
            ? t('app.staleError')
            : t('settings.profile.watchProfileRules.delete.error'),
        )
      },
    },
  )
}
</script>

<template>
  <Card class="flex flex-col gap-3">
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div class="flex flex-col gap-1">
        <h2 class="text-card-heading">{{ t('settings.profile.watchProfileRules.title') }}</h2>
        <p class="text-body">{{ t('settings.profile.watchProfileRules.subtitle') }}</p>
      </div>
      <Button v-if="!isLoading && !isError" variant="outline" size="sm" @click="openAdd">
        <Plus class="size-4" aria-hidden="true" />
        {{ t('settings.profile.watchProfileRules.buttonAdd') }}
      </Button>
    </div>

    <div v-if="isLoading" class="flex flex-col gap-2" aria-busy="true">
      <Skeleton v-for="row in 2" :key="row" class="h-10 w-full" />
    </div>

    <ErrorState
      v-else-if="isError"
      :title="t('settings.profile.watchProfileRules.error.title')"
      :description="t('settings.profile.watchProfileRules.error.description')"
      @retry="retry"
    >
      <template #action="{ retry: onRetry }">
        <Button variant="outline" @click="onRetry">
          {{ t('settings.profile.watchProfileRules.error.retry') }}
        </Button>
      </template>
    </ErrorState>

    <EmptyState
      v-else-if="rules.length === 0"
      :title="t('settings.profile.watchProfileRules.empty.title')"
      :description="t('settings.profile.watchProfileRules.empty.description')"
    >
      <template #icon>
        <Watch class="size-8" aria-hidden="true" />
      </template>
    </EmptyState>

    <ul v-else class="divide-y divide-border">
      <li v-for="rule in rules" :key="rule.id" class="flex items-center gap-3 py-2">
        <div class="min-w-0 flex-1">
          <p class="truncate font-medium text-foreground">
            <bdi>{{ rule.profileName }}</bdi>
          </p>
          <p class="truncate text-hint">{{ summary(rule) }}</p>
        </div>
        <div class="flex shrink-0 items-center gap-1">
          <button
            type="button"
            class="inline-flex size-8 items-center justify-center rounded-input text-muted-foreground transition-colors hover:bg-accent hover:text-accent-foreground focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-ring/30"
            :aria-label="
              t('settings.profile.watchProfileRules.list.edit', { name: rule.profileName })
            "
            @click="openEdit(rule)"
          >
            <Pencil class="size-4" aria-hidden="true" />
          </button>
          <button
            type="button"
            class="inline-flex size-8 items-center justify-center rounded-input text-muted-foreground transition-colors hover:bg-destructive/10 hover:text-destructive focus-visible:outline-none focus-visible:ring-3 focus-visible:ring-destructive/30"
            :aria-label="
              t('settings.profile.watchProfileRules.list.delete', { name: rule.profileName })
            "
            @click="openDelete(rule)"
          >
            <Trash2 class="size-4" aria-hidden="true" />
          </button>
        </div>
      </li>
    </ul>

    <WatchProfileRuleFormDialog
      v-model:open="isFormOpen"
      :rule="ruleToEdit"
      :gears="gears"
      @success="(message) => toasts.success(message)"
      @error="(message) => toasts.error(message)"
    />

    <ConfirmDialog
      v-model:open="isDeleteOpen"
      :title="t('settings.profile.watchProfileRules.delete.title')"
      :description="
        t('settings.profile.watchProfileRules.delete.body', {
          name: ruleToDelete?.profileName ?? '',
        })
      "
      :confirm-label="t('settings.profile.watchProfileRules.delete.confirm')"
      :cancel-label="t('settings.profile.watchProfileRules.delete.cancel')"
      :close-label="t('settings.profile.watchProfileRules.delete.close')"
      :pending="deleteMutation.isPending.value"
      @confirm="confirmDelete"
    />
  </Card>
</template>

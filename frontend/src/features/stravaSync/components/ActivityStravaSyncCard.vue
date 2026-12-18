<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ExternalLink } from '@lucide/vue'

import type { StravaVisibility } from '@/features/stravaSync/types'

import { Alert } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Card } from '@/components/ui/card'
import { FormDialog } from '@/components/ui/form-dialog'
import { FormField } from '@/components/ui/form-field'
import { Select } from '@/components/ui/select'
import { Skeleton } from '@/components/ui/skeleton'
import { INTEGRATION_LOGOS } from '@/constants/integrationLogos'
import { useToasts } from '@/composables/useToasts'
import {
  useRequestStravaSyncMutation,
  useStravaSyncQuery,
} from '@/features/stravaSync/composables/useStravaSync'

const props = defineProps<{
  /** The owner's activity whose Strava sync is shown. */
  activityId: string
  /** Whether the activity is private here, so Strava gets it as only me whatever is chosen. */
  isPrivate: boolean
}>()

const { t } = useI18n()
const toasts = useToasts()

const syncQuery = useStravaSyncQuery(() => props.activityId)
const sync = computed(() => syncQuery.data.value)
const requestMutation = useRequestStravaSyncMutation()

const isDialogOpen = ref(false)
const visibility = ref<StravaVisibility>('default')

/** Whether the owner can ask for a sync: none was asked for, or the last one failed. */
const canRequest = computed(() => sync.value?.status === null || sync.value?.status === 'failed')

const statusText = computed(() => {
  switch (sync.value?.status) {
    case 'pending':
      return t('activities.stravaSync.pending')
    case 'uploading':
      return t('activities.stravaSync.uploading')
    case 'synced':
      return sync.value.isPushPending
        ? t('activities.stravaSync.pushPending')
        : t('activities.stravaSync.synced')
    case 'failed':
      return t('activities.stravaSync.failed')
    default:
      return t('activities.stravaSync.notSynced')
  }
})

/** Asks for the sync with the chosen visibility, then closes the dialog. */
async function submit(): Promise<void> {
  try {
    await requestMutation.mutateAsync({
      activityId: props.activityId,
      visibility: visibility.value,
    })
    isDialogOpen.value = false
    toasts.success(t('activities.stravaSync.requested'))
  } catch {
    toasts.error(t('activities.stravaSync.requestError'))
  }
}
</script>

<template>
  <Card class="flex flex-col gap-3" data-testid="strava-sync-card">
    <div class="flex items-center gap-2">
      <img :src="INTEGRATION_LOGOS.stravaMark" alt="" class="size-5 object-contain" />
      <h2 class="text-card-heading">{{ t('activities.stravaSync.title') }}</h2>
    </div>

    <Skeleton v-if="syncQuery.isPending.value" class="h-5 w-48" />
    <p v-else-if="syncQuery.isError.value" class="text-hint">
      {{ t('activities.stravaSync.loadError') }}
    </p>
    <template v-else-if="sync">
      <p class="text-body">{{ statusText }}</p>
      <Alert v-if="sync.lastError" :kind="sync.status === 'failed' ? 'error' : 'warning'">
        <span v-if="sync.status === 'synced'">{{ t('activities.stravaSync.pushFailed') }} </span>
        {{ sync.lastError }}
      </Alert>
      <div class="flex flex-wrap items-center gap-2">
        <Button v-if="sync.stravaUrl" as-child variant="outline" size="sm">
          <a :href="sync.stravaUrl" target="_blank" rel="noopener noreferrer">
            <ExternalLink class="size-4" />
            {{ t('activities.stravaSync.view') }}
          </a>
        </Button>
        <Button v-if="canRequest" variant="outline" size="sm" @click="isDialogOpen = true">
          {{
            sync.status === 'failed'
              ? t('activities.stravaSync.retry')
              : t('activities.stravaSync.sync')
          }}
        </Button>
      </div>
    </template>

    <FormDialog
      v-if="canRequest"
      v-model:open="isDialogOpen"
      :title="t('activities.stravaSync.dialogTitle')"
      :description="t('activities.stravaSync.dialogBody')"
      :submit-label="t('activities.stravaSync.sync')"
      :cancel-label="t('activities.stravaSync.cancel')"
      :close-label="t('activities.stravaSync.close')"
      :submitting="requestMutation.isPending.value"
      :can-submit="true"
      @submit="submit"
    >
      <FormField :label="t('activities.stravaSync.visibilityLabel')">
        <template #default="{ fieldId }">
          <Select :id="fieldId" v-model="visibility" :disabled="requestMutation.isPending.value">
            <option value="default">{{ t('activities.stravaSync.visibilityDefault') }}</option>
            <option value="followers_only">
              {{ t('activities.stravaSync.visibilityFollowersOnly') }}
            </option>
            <option value="only_me">{{ t('activities.stravaSync.visibilityOnlyMe') }}</option>
          </Select>
        </template>
      </FormField>
      <p v-if="isPrivate" class="text-hint">{{ t('activities.stravaSync.privateNote') }}</p>
    </FormDialog>
  </Card>
</template>

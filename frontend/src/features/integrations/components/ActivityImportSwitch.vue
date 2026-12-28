<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ActivityImportProvider } from '@/features/integrations/types'

import { Switch } from '@/components/ui/switch'
import { useToasts } from '@/composables/useToasts'
import { useSetActivityImportMutation } from '@/features/integrations/composables/useIntegrations'
import { isStaleWrite } from '@/services/ifMatch'

const props = defineProps<{
  provider: ActivityImportProvider
  /** Whether new activities are imported automatically, as the profile was read. */
  enabled: boolean
  /** The integrations row version the profile was read at, sent as `If-Match`. */
  integrationsVersion: number
}>()

const { t } = useI18n()
const toasts = useToasts()
const mutation = useSetActivityImportMutation(props.provider)

/** Shows the requested state while it is being saved, and the stored one otherwise. */
const model = computed({
  get: () =>
    mutation.isPending.value ? (mutation.variables.value?.enabled ?? props.enabled) : props.enabled,
  set: (enabled: boolean) => {
    mutation.mutate(
      { enabled, version: props.integrationsVersion },
      {
        onError: (error) =>
          toasts.error(
            t(isStaleWrite(error) ? 'app.staleError' : 'settings.integrations.autoImportError'),
          ),
      },
    )
  },
})
</script>

<template>
  <Switch v-model="model" :disabled="mutation.isPending.value" class="w-full">
    {{ t('settings.integrations.autoImport') }}
  </Switch>
</template>

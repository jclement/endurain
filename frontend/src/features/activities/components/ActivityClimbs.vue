<script setup lang="ts">
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ActivityType } from '@/features/activities/types'
import type { ClimbProfile } from '@/features/activities/utils/climbs'
import type { Units } from '@/features/activities/utils/format'

import { Card } from '@/components/ui/card'
import { useUnitFormat } from '@/composables/useUnitFormat'
import {
  formatDistance,
  formatElevation,
  formatHmsDuration,
} from '@/features/activities/utils/format'

const props = defineProps<{
  profile: ClimbProfile
  activityType: ActivityType
  units: Units
  /** Whether the viewer may see times, which give the speed away. */
  showTime: boolean
}>()

const { t } = useI18n()
const { formatMetric, percent } = useUnitFormat()

const rows = computed(() =>
  props.profile.climbs.map((climb) => ({
    start: formatMetric(formatDistance(climb.startM, props.activityType, props.units)),
    length: formatMetric(formatDistance(climb.lengthM, props.activityType, props.units)),
    gain: formatMetric(formatElevation(climb.gainM, props.units)),
    avgGrade: percent(climb.avgGrade, 1),
    maxGrade: percent(climb.maxGrade, 1),
    time: formatHmsDuration(climb.timeSeconds),
  })),
)
</script>

<template>
  <Card class="flex flex-col gap-3" data-testid="climbs">
    <div class="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-1">
      <h2 class="text-card-heading">{{ t('activities.climbs.title') }}</h2>
      <p class="text-caption">
        {{ t('activities.climbs.maxGrade') }}:
        <span class="font-medium text-foreground">{{ percent(profile.maxGrade, 1) }}</span>
      </p>
    </div>
    <div class="overflow-x-auto">
      <table class="w-full min-w-[28rem] border-collapse text-meta">
        <thead>
          <tr class="text-caption border-b border-border text-left">
            <th class="py-2 pe-3 font-medium">{{ t('activities.climbs.start') }}</th>
            <th class="py-2 pe-3 font-medium">{{ t('activities.climbs.length') }}</th>
            <th class="py-2 pe-3 font-medium">{{ t('activities.metrics.elevationGain') }}</th>
            <th class="py-2 pe-3 font-medium">{{ t('activities.climbs.avgGrade') }}</th>
            <th class="py-2 pe-3 font-medium">{{ t('activities.climbs.maxGrade') }}</th>
            <th v-if="showTime" class="py-2 font-medium">{{ t('activities.laps.time') }}</th>
          </tr>
        </thead>
        <tbody>
          <tr
            v-for="(row, index) in rows"
            :key="index"
            class="border-b border-border/60 last:border-0"
          >
            <td class="py-2 pe-3 text-muted-foreground">{{ row.start }}</td>
            <td class="py-2 pe-3 text-foreground">{{ row.length }}</td>
            <td class="py-2 pe-3 text-foreground">{{ row.gain }}</td>
            <td class="py-2 pe-3 text-foreground">{{ row.avgGrade }}</td>
            <td class="py-2 pe-3 font-medium text-foreground">{{ row.maxGrade }}</td>
            <td v-if="showTime" class="py-2 text-muted-foreground">{{ row.time }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </Card>
</template>

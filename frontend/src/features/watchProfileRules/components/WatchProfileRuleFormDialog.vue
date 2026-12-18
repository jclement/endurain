<script setup lang="ts">
import { computed, watch } from 'vue'
import { useI18n } from 'vue-i18n'

import type { ActivityType } from '@/features/activities/types'
import type { Gear } from '@/features/gears/types'
import type { WatchProfileRule, WatchProfileRuleInput } from '@/features/watchProfileRules/types'

import { FormDialog } from '@/components/ui/form-dialog'
import { FormField } from '@/components/ui/form-field'
import { Select } from '@/components/ui/select'
import { inputFieldClass } from '@/components/ui/input/fieldClasses'
import { useForm } from '@/composables/useForm'
import { applyServerFieldErrors } from '@/services/fieldErrors'
import { isStaleWrite } from '@/services/ifMatch'
import { isProblem } from '@/services/problems'
import {
  ACTIVITY_TYPE_LABEL_KEYS,
  activityTypeIsMultisport,
  isActivityType,
  presentActivityType,
  sortActivityTypesByLabel,
} from '@/features/activities/utils/activityType'
import {
  useCreateWatchProfileRuleMutation,
  useUpdateWatchProfileRuleMutation,
} from '@/features/watchProfileRules/composables/useWatchProfileRules'

const open = defineModel<boolean>('open', { required: true })

const props = withDefaults(
  defineProps<{
    /** The rule being edited, or `null`/absent when adding a new one. */
    rule?: WatchProfileRule | null
    /** The gears a rule may set. */
    gears: Gear[]
  }>(),
  { rule: null },
)

const emit = defineEmits<{
  success: [message: string]
  error: [message: string]
}>()

const { t, locale } = useI18n()

const createMutation = useCreateWatchProfileRuleMutation()
const updateMutation = useUpdateWatchProfileRuleMutation()

/** Form shape: an empty string is "keep the file's type" / "leave the gear to the defaults". */
interface RuleFormValues {
  profileName: string
  activityType: ActivityType | ''
  gearId: string
}

const FORM_KEYS = ['profileName', 'activityType', 'gearId'] as const

/** Every type but multisport, which only a group of legs has, sorted by label. */
const activityTypeOptions = computed(() =>
  sortActivityTypesByLabel(
    Object.keys(ACTIVITY_TYPE_LABEL_KEYS)
      .filter(isActivityType)
      .filter((value) => !activityTypeIsMultisport(value)),
    t,
    locale.value,
  ).map((value) => ({ value, labelKey: presentActivityType(value).labelKey })),
)

/** Projects the form values onto the clean {@link WatchProfileRuleInput}. */
function buildInput(values: RuleFormValues): WatchProfileRuleInput {
  return {
    profileName: values.profileName.trim(),
    activityType: values.activityType || null,
    gearId: values.gearId || null,
  }
}

/**
 * Persists the rule, emitting the outcome to the parent and closing on success.
 *
 * @param values - The validated form values.
 */
async function submitForm(values: RuleFormValues): Promise<void> {
  if (props.rule && !isDirty.value) {
    open.value = false
    return
  }
  const input = buildInput(values)
  try {
    if (props.rule) {
      await updateMutation.mutateAsync({ id: props.rule.id, input, version: props.rule.version })
      emit('success', t('settings.profile.watchProfileRules.form.updateSuccess'))
    } else {
      await createMutation.mutateAsync(input)
      emit('success', t('settings.profile.watchProfileRules.form.createSuccess'))
    }
    open.value = false
  } catch (error) {
    if (applyServerFieldErrors(error, setErrors, t, FORM_KEYS)) {
      return
    }
    if (isStaleWrite(error)) {
      open.value = false
      emit('error', t('app.staleError'))
    } else if (isProblem(error, 'conflict')) {
      setErrors({ profileName: t('settings.profile.watchProfileRules.form.nameTaken') })
    } else if (isProblem(error, 'not-found')) {
      emit('error', t('settings.profile.watchProfileRules.form.gearMissing'))
    } else {
      emit('error', t('settings.profile.watchProfileRules.form.saveError'))
    }
  }
}

const { values, errors, isSubmitting, handleSubmit, reset, isDirty, markPristine, setErrors } =
  useForm<RuleFormValues>({
    initialValues: { profileName: '', activityType: '', gearId: '' },
    onSubmit: submitForm,
  })

const isEditing = computed(() => props.rule !== null)

/** A rule needs a profile name and sets a type, a gear or both. */
const canSubmit = computed(
  () => values.profileName.trim() !== '' && (values.activityType !== '' || values.gearId !== ''),
)

/** Seeds the form from the rule being edited, or empty values. */
function populate(): void {
  reset()
  const rule = props.rule
  if (!rule) {
    return
  }
  values.profileName = rule.profileName
  values.activityType = rule.activityType ?? ''
  values.gearId = rule.gearId ?? ''
  markPristine()
}

// Re-seed each time the dialog opens; the parent sets `rule` before opening.
watch(open, (isOpen) => {
  if (isOpen) {
    populate()
  }
})
</script>

<template>
  <FormDialog
    v-model:open="open"
    :title="
      isEditing
        ? t('settings.profile.watchProfileRules.form.editTitle')
        : t('settings.profile.watchProfileRules.form.addTitle')
    "
    :description="t('settings.profile.watchProfileRules.form.description')"
    :submit-label="
      isEditing
        ? t('settings.profile.watchProfileRules.form.save')
        : t('settings.profile.watchProfileRules.form.create')
    "
    :cancel-label="t('settings.profile.watchProfileRules.form.cancel')"
    :close-label="t('settings.profile.watchProfileRules.form.close')"
    :submitting="isSubmitting"
    :can-submit="canSubmit"
    @submit="handleSubmit"
  >
    <div class="grid grid-cols-1 gap-3">
      <FormField
        :label="t('settings.profile.watchProfileRules.form.profileName')"
        :hint="t('settings.profile.watchProfileRules.form.profileNameHint')"
        :error="errors.profileName"
        required
      >
        <template #default="{ fieldId }">
          <input
            :id="fieldId"
            v-model="values.profileName"
            :class="inputFieldClass"
            type="text"
            maxlength="250"
            autocomplete="off"
            :disabled="isSubmitting"
          />
        </template>
      </FormField>

      <FormField
        :label="t('settings.profile.watchProfileRules.form.activityType')"
        :error="errors.activityType"
      >
        <template #default="{ fieldId }">
          <Select :id="fieldId" v-model="values.activityType" :disabled="isSubmitting">
            <option value="">{{ t('settings.profile.watchProfileRules.form.keepType') }}</option>
            <option v-for="option in activityTypeOptions" :key="option.value" :value="option.value">
              {{ t(option.labelKey) }}
            </option>
          </Select>
        </template>
      </FormField>

      <FormField :label="t('settings.profile.watchProfileRules.form.gear')" :error="errors.gearId">
        <template #default="{ fieldId }">
          <Select :id="fieldId" v-model="values.gearId" :disabled="isSubmitting">
            <option value="">{{ t('settings.profile.watchProfileRules.form.defaultGear') }}</option>
            <option v-for="gear in gears" :key="gear.id" :value="gear.id">
              {{ gear.nickname }}
            </option>
          </Select>
        </template>
      </FormField>
    </div>
  </FormDialog>
</template>

import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { WatchProfileRuleDto } from '@/features/watchProfileRules/types'

import { apiFetch } from '@/services/http'
import {
  activityTypeIsCycling,
  activityTypeToGearType,
  presentActivityType,
} from '@/features/activities/utils/activityType'
import { GEAR_TYPE } from '@/features/gears/utils/gearType'
import {
  createWatchProfileRule,
  fetchWatchProfileRules,
  mapWatchProfileRule,
  updateWatchProfileRule,
} from '@/features/watchProfileRules/services/watchProfileRules'

vi.mock('@/services/http', () => ({
  apiFetch: vi.fn<typeof apiFetch>(),
}))

const ruleDto: WatchProfileRuleDto = {
  id: '00000000-0000-4000-8000-000000000001',
  user_id: '00000000-0000-4000-8000-000000000005',
  profile_name: 'Distance Unicycle',
  activity_type: 'unicycle',
  gear_id: null,
  version: 2,
}

describe('the unicycle types (owg)', () => {
  it('are cycling types that take bike gear and have a label', () => {
    for (const type of ['unicycle', 'mountain_unicycle'] as const) {
      expect(activityTypeIsCycling(type)).toBe(true)
      expect(activityTypeToGearType(type)).toBe(GEAR_TYPE.BICYCLE)
    }
    expect(presentActivityType('mountain_unicycle').labelKey).toBe(
      'activities.types.mountainUnicycle',
    )
  })
})

describe('watch profile rule service', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('maps the wire shape, an absent gear to null', () => {
    expect(mapWatchProfileRule(ruleDto)).toEqual({
      id: ruleDto.id,
      version: 2,
      profileName: 'Distance Unicycle',
      activityType: 'unicycle',
      gearId: null,
    })
  })

  it('lists every page of rules', async () => {
    vi.mocked(apiFetch).mockResolvedValue({ items: [ruleDto], next: null })

    const rules = await fetchWatchProfileRules()

    expect(rules.map((rule) => rule.profileName)).toEqual(['Distance Unicycle'])
  })

  it('creates a rule with every field, so a type-only rule sends a null gear', async () => {
    vi.mocked(apiFetch).mockResolvedValue(ruleDto)

    await createWatchProfileRule({
      profileName: 'Distance Unicycle',
      activityType: 'unicycle',
      gearId: null,
    })

    expect(apiFetch).toHaveBeenCalledWith('/profile/watch-profile-rules', {
      method: 'POST',
      body: JSON.stringify({
        profile_name: 'Distance Unicycle',
        activity_type: 'unicycle',
        gear_id: null,
      }),
      idempotent: true,
    })
  })

  it('replaces a rule with a PUT guarded by If-Match', async () => {
    vi.mocked(apiFetch).mockResolvedValue(ruleDto)

    await updateWatchProfileRule(
      ruleDto.id,
      { profileName: 'MTB', activityType: null, gearId: '00000000-0000-4000-8000-000000000009' },
      2,
    )

    expect(apiFetch).toHaveBeenCalledWith(`/profile/watch-profile-rules/${ruleDto.id}`, {
      method: 'PUT',
      headers: { 'If-Match': '"2"' },
      body: JSON.stringify({
        profile_name: 'MTB',
        activity_type: null,
        gear_id: '00000000-0000-4000-8000-000000000009',
      }),
    })
  })
})

import { beforeEach, describe, expect, it, vi } from 'vitest'

import { flushPromises, mount } from '@vue/test-utils'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

import type { Schemas } from '@/types'

import { apiFetch } from '@/services/http'
import i18n from '@/i18n'
import ActivityStravaSyncCard from '@/features/stravaSync/components/ActivityStravaSyncCard.vue'

vi.mock('@/services/http', () => ({ apiFetch: vi.fn<typeof apiFetch>() }))

const activityId = '00000000-0000-4000-8000-000000000009'

/** Passthrough stub so the reka-ui portal/focus-trap is skipped and the dialog renders inline. */
const passthrough = { template: '<div><slot /></div>' }

function syncDto(overrides: Partial<Schemas['StravaSyncRead']> = {}): Schemas['StravaSyncRead'] {
  return {
    activity_id: activityId,
    status: null,
    requested_visibility: null,
    strava_activity_id: null,
    strava_url: null,
    is_push_pending: false,
    last_error: null,
    requested_at: null,
    ...overrides,
  }
}

async function mountCard(dto: Schemas['StravaSyncRead'], isPrivate = false) {
  vi.mocked(apiFetch).mockResolvedValue(dto)
  const wrapper = mount(ActivityStravaSyncCard, {
    props: { activityId, isPrivate },
    global: {
      plugins: [i18n, [VueQueryPlugin, { queryClient: new QueryClient() }]],
      stubs: {
        Dialog: passthrough,
        DialogContent: passthrough,
        DialogHeader: passthrough,
        DialogTitle: passthrough,
        DialogDescription: passthrough,
        DialogFooter: passthrough,
      },
    },
  })
  await flushPromises()
  return wrapper
}

function buttonLabelled(wrapper: Awaited<ReturnType<typeof mountCard>>, label: string) {
  return wrapper.findAll('button').filter((button) => button.text() === label)
}

describe('ActivityStravaSyncCard', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('offers a sync with a visibility choice and sends the chosen one', async () => {
    const wrapper = await mountCard(syncDto())

    expect(wrapper.text()).toContain('This activity is not on Strava.')
    await buttonLabelled(wrapper, 'Sync to Strava')[0]!.trigger('click')
    await wrapper.find('select').setValue('only_me')
    vi.mocked(apiFetch).mockResolvedValue(
      syncDto({ status: 'pending', requested_visibility: 'only_me' }),
    )
    await wrapper.find('form').trigger('submit')
    await flushPromises()

    const calls = vi.mocked(apiFetch).mock.calls
    const [path, init] = calls[calls.length - 1]!
    expect(path).toBe(`/activities/${activityId}/strava-sync`)
    expect(init).toMatchObject({ method: 'POST', body: JSON.stringify({ visibility: 'only_me' }) })
    expect(wrapper.text()).toContain('Waiting to upload to Strava…')
  })

  it('links a synced activity to Strava and offers no way to sync or unsync it again', async () => {
    const wrapper = await mountCard(
      syncDto({
        status: 'synced',
        strava_activity_id: 42,
        strava_url: 'https://www.strava.com/activities/42',
      }),
    )

    expect(wrapper.find('a').attributes('href')).toBe('https://www.strava.com/activities/42')
    expect(wrapper.text()).toContain("Syncing can't be undone")
    expect(buttonLabelled(wrapper, 'Sync to Strava')).toHaveLength(0)
  })

  it('shows why a sync failed and lets the owner try again', async () => {
    const wrapper = await mountCard(
      syncDto({ status: 'failed', last_error: 'Strava did not allow uploads. Re-link Strava.' }),
    )

    expect(wrapper.text()).toContain('Strava did not allow uploads. Re-link Strava.')
    expect(buttonLabelled(wrapper, 'Try again')).toHaveLength(1)
  })
})

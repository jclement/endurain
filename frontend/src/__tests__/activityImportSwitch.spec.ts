import { beforeEach, describe, expect, it, vi } from 'vitest'

import { flushPromises, mount } from '@vue/test-utils'
import { QueryClient, VueQueryPlugin } from '@tanstack/vue-query'

import { apiFetch } from '@/services/http'
import i18n from '@/i18n'
import ActivityImportSwitch from '@/features/integrations/components/ActivityImportSwitch.vue'
import { queryKeys } from '@/services/queryKeys'

vi.mock('@/services/http', async (importOriginal) => ({
  ...(await importOriginal<typeof import('@/services/http')>()),
  apiFetch: vi.fn<typeof apiFetch>(),
}))

function mountSwitch(enabled: boolean) {
  const queryClient = new QueryClient()
  const invalidate = vi.spyOn(queryClient, 'invalidateQueries')
  const wrapper = mount(ActivityImportSwitch, {
    props: { provider: 'garmin', enabled, integrationsVersion: 7 },
    global: { plugins: [i18n, [VueQueryPlugin, { queryClient }]] },
  })
  return { wrapper, invalidate, input: wrapper.find<HTMLInputElement>('input') }
}

describe('ActivityImportSwitch', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('shows the stored state', () => {
    expect(mountSwitch(true).input.element.checked).toBe(true)
    expect(mountSwitch(false).input.element.checked).toBe(false)
  })

  it('saves the new state against the version it was read at, then refetches the profile', async () => {
    vi.mocked(apiFetch).mockResolvedValue(undefined)
    const { input, invalidate } = mountSwitch(true)

    await input.setValue(false)
    await flushPromises()

    expect(apiFetch).toHaveBeenCalledWith('/garmin/activity-import', {
      method: 'PUT',
      headers: { 'If-Match': '"7"' },
      body: JSON.stringify({ enabled: false }),
      responseType: 'void',
    })
    expect(invalidate).toHaveBeenCalledWith({ queryKey: queryKeys.profile.all() })
  })

  it('returns to the stored state when the save fails', async () => {
    vi.mocked(apiFetch).mockRejectedValue(new Error('refused'))
    const { input, invalidate } = mountSwitch(true)

    await input.setValue(false)
    await flushPromises()

    expect(input.element.checked).toBe(true)
    expect(input.element.disabled).toBe(false)
    expect(invalidate).toHaveBeenCalled()
  })
})

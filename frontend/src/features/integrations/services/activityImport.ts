import type { ActivityImportProvider } from '@/features/integrations/types'

import { apiFetch } from '@/services/http'
import { ifMatchHeaders } from '@/services/ifMatch'

/**
 * Turns the automatic import of a provider's new activities on or off.
 *
 * @param provider - The provider whose import to set.
 * @param enabled - Whether new activities are imported automatically.
 * @param version - The integrations version the profile was read at, for `If-Match`.
 * @throws {HttpError} When the request fails, including 412 when the integrations changed meanwhile.
 */
export async function setActivityImport(
  provider: ActivityImportProvider,
  enabled: boolean,
  version: number,
): Promise<void> {
  await apiFetch(`/${provider}/activity-import`, {
    method: 'PUT',
    headers: ifMatchHeaders(version),
    body: JSON.stringify({ enabled }),
    responseType: 'void',
  })
}

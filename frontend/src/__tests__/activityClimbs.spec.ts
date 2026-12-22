import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import type { ActivityStreams } from '@/features/activities/types'

import ActivityClimbs from '@/features/activities/components/ActivityClimbs.vue'
import { activityTypeHasClimbs, buildClimbProfile } from '@/features/activities/utils/climbs'
import i18n from '@/i18n'

/** A stretch of road: its length in metres and its grade in percent. */
type Stretch = [lengthM: number, grade: number]

/** Rides the stretches at 5 m/s with one sample a second, adding `noise` to each elevation. */
function ride(stretches: Stretch[], noise: (row: number) => number = () => 0): ActivityStreams {
  const distance = [0]
  const elevation = [1000]
  for (const [lengthM, grade] of stretches) {
    for (let ridden = 0; ridden < lengthM; ridden += 5) {
      distance.push((distance[distance.length - 1] ?? 0) + 5)
      elevation.push((elevation[elevation.length - 1] ?? 0) + (5 * grade) / 100)
    }
  }
  return {
    offsetsMs: distance.map((_, row) => row * 1000),
    distance,
    elevation: elevation.map((value, row) => value + noise(row)),
    latitude: null,
    longitude: null,
    heartRate: null,
    power: null,
    cadence: null,
    speed: null,
    pace: null,
    temperature: null,
    hrZones: null,
  }
}

describe('buildClimbProfile', () => {
  it('measures a climb between flat roads', () => {
    const profile = buildClimbProfile(
      ride([
        [2000, 0],
        [900, 6],
        [1000, 0],
      ]),
    )
    expect(profile?.climbs).toHaveLength(1)
    const climb = profile?.climbs[0]
    expect(climb?.startM).toBeCloseTo(2000, -2)
    expect(climb?.lengthM).toBeCloseTo(900, -2)
    // Smoothing rounds off the corners at the foot and the top.
    expect(Math.abs((climb?.gainM ?? 0) - 54)).toBeLessThan(1)
    expect(climb?.avgGrade).toBeCloseTo(6, 0)
    expect(climb?.maxGrade).toBeCloseTo(6, 1)
    expect(climb?.timeSeconds).toBeCloseTo(180, -1)
  })

  it('finds a short steep ramp (177 m at 12.7%)', () => {
    const profile = buildClimbProfile(
      ride([
        [500, 0],
        [177, 12.7],
        [500, 0],
      ]),
    )
    expect(profile?.climbs).toHaveLength(1)
    expect(profile?.maxGrade).toBeCloseTo(12.7, 1)
  })

  it('reports the steepest 100 m inside a gentler climb', () => {
    const profile = buildClimbProfile(
      ride([
        [500, 0],
        [400, 4],
        [150, 10],
        [400, 4],
        [500, 0],
      ]),
    )
    expect(profile?.climbs).toHaveLength(1)
    expect(profile?.climbs[0]?.maxGrade).toBeCloseTo(10, 1)
    expect(profile?.climbs[0]?.avgGrade).toBeLessThan(6)
  })

  it('keeps a climb whole over a short dip and splits it over a long one', () => {
    const over = (dip: Stretch) =>
      buildClimbProfile(ride([[500, 0], [500, 6], dip, [500, 6], [500, 0]]))?.climbs
    expect(over([50, -2])).toHaveLength(1)
    expect(over([500, -3])).toHaveLength(2)
  })

  it('ignores river-path drags, descents and sensor noise', () => {
    const profile = buildClimbProfile(
      ride(
        [
          [5000, 0.5],
          [1000, -6],
        ],
        (row) => (row % 2 === 0 ? 0.5 : -0.5),
      ),
    )
    expect(profile?.climbs).toEqual([])
    expect(profile?.maxGrade).toBeLessThan(1.5)
  })

  it('does not invent a climb across missing ground', () => {
    const streams = ride([[2000, 0]])
    streams.distance =
      streams.distance?.map((m, row) => (m !== null && row > 200 ? m + 500 : m)) ?? null
    streams.elevation =
      streams.elevation?.map((m, row) => (m !== null && row > 200 ? m + 60 : m)) ?? null
    expect(buildClimbProfile(streams)).toEqual({ climbs: [], maxGrade: 0 })
  })

  it('skips samples without a reading', () => {
    const streams = ride([
      [500, 0],
      [500, 8],
    ])
    if (streams.elevation) {
      streams.elevation[120] = null
    }
    const climb = buildClimbProfile(streams)?.climbs[0]
    expect(climb?.gainM).toBeCloseTo(40, 0)
  })

  it('returns null without the channels or under 100 m', () => {
    expect(buildClimbProfile({ ...ride([[500, 5]]), elevation: null })).toBeNull()
    expect(buildClimbProfile({ ...ride([[500, 5]]), distance: null })).toBeNull()
    expect(buildClimbProfile(ride([[60, 10]]))).toBeNull()
  })
})

describe('activityTypeHasClimbs', () => {
  it('leaves out swims and lift-served sports', () => {
    expect(activityTypeHasClimbs('ride')).toBe(true)
    expect(activityTypeHasClimbs('unicycle')).toBe(true)
    expect(activityTypeHasClimbs('alpine_ski')).toBe(false)
    expect(activityTypeHasClimbs('snowboard')).toBe(false)
  })
})

describe('ActivityClimbs', () => {
  const climb = {
    startM: 19100,
    lengthM: 900,
    gainM: 57,
    avgGrade: 6.33,
    maxGrade: 8.5,
    timeSeconds: 245,
  }
  const mountCard = (showTime: boolean) =>
    mount(ActivityClimbs, {
      global: { plugins: [i18n] },
      props: {
        profile: { climbs: [climb], maxGrade: 9.9 },
        activityType: 'ride',
        units: 'metric',
        showTime,
      },
    })

  it('lists the climbs and the steepest 100 m of the ride', () => {
    const text = mountCard(true).text()
    for (const value of ['19.10 km', '0.90 km', '57 m', '6.3%', '8.5%', '9.9%', '04:05']) {
      expect(text).toContain(value)
    }
  })

  it('leaves the time out when the viewer may not see it', () => {
    expect(mountCard(false).text()).not.toContain('04:05')
  })
})

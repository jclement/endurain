import type { ActivityStreams, ActivityType } from '../types'
import { activityTypeIsSnowboarding, activityTypeIsSwimming } from './activityType'

/** Spacing of the resampled elevation profile, in metres. */
const STEP_M = 10

/** Profile points averaged on each side of a point: a 40 m window against sensor noise. */
const SMOOTHING_RADIUS = 2

/** Length the steepest grade is measured over, in metres. */
const GRADE_WINDOW_M = 100

/** Two samples further apart than this leave the ground between them unknown, in metres. */
const MAX_SAMPLE_GAP_M = 200

/** Grade a climb has to beat, as a fraction. */
const MIN_GRADE = 0.03

/** Least elevation gained by a climb, in metres. */
const MIN_GAIN_M = 10

/** Metres lost against a steady {@link MIN_GRADE} rise that end a climb (200 m of flat road). */
const MAX_SETBACK_M = 6

/** One climb of an activity. */
export interface Climb {
  /** Distance from the activity start to the foot of the climb, in metres. */
  startM: number
  /** Length, in metres. */
  lengthM: number
  /** Elevation of the top above the foot, in metres. */
  gainM: number
  /** Average grade, in percent. */
  avgGrade: number
  /** Steepest grade held over 100 m, in percent. */
  maxGrade: number
  /** Time from the foot to the top, stops included, in seconds. */
  timeSeconds: number
}

/** The climbing of an activity. */
export interface ClimbProfile {
  /** The climbs, in the order they were ridden. */
  climbs: Climb[]
  /** Steepest grade held over 100 m anywhere in the activity, in percent. */
  maxGrade: number
}

/** A sample with a distance and an elevation. */
interface ProfileSample {
  distance: number
  elevation: number
  offsetMs: number
}

/**
 * Whether climbs mean anything for an activity type: not in the water, nor where a lift does the
 * climbing.
 *
 * @param type - The activity type.
 * @returns Whether climbs are worth showing.
 */
export function activityTypeHasClimbs(type: ActivityType): boolean {
  return !activityTypeIsSwimming(type) && !activityTypeIsSnowboarding(type) && type !== 'alpine_ski'
}

/** Reads the samples holding both a distance and an elevation, split where too much is missing. */
function profileSections(streams: ActivityStreams): ProfileSample[][] {
  const sections: ProfileSample[][] = []
  let previous: ProfileSample | undefined
  streams.distance?.forEach((distance, row) => {
    const elevation = streams.elevation?.[row] ?? null
    const offsetMs = streams.offsetsMs[row]
    if (distance === null || elevation === null || offsetMs === undefined) {
      return
    }
    if (previous && distance < previous.distance) {
      return
    }
    const sample = { distance, elevation, offsetMs }
    const section = sections[sections.length - 1]
    if (!section || !previous || distance - previous.distance > MAX_SAMPLE_GAP_M) {
      sections.push([sample])
    } else {
      section.push(sample)
    }
    previous = sample
  })
  return sections
}

/** Resamples a section's elevation every {@link STEP_M} from its first sample. */
function resample(section: ProfileSample[]): number[] {
  const start = section[0]?.distance ?? 0
  const end = section[section.length - 1]?.distance ?? 0
  const elevations: number[] = []
  let next = 1
  for (let distance = start; distance <= end; distance += STEP_M) {
    while (next < section.length - 1 && (section[next]?.distance ?? end) < distance) {
      next += 1
    }
    const before = section[next - 1]
    const after = section[next]
    if (!before || !after) {
      break
    }
    const span = after.distance - before.distance
    const share = span > 0 ? (distance - before.distance) / span : 0
    elevations.push(before.elevation + share * (after.elevation - before.elevation))
  }
  return elevations
}

/** Averages each point with its neighbours, over a window that shrinks towards both ends. */
function smooth(values: number[]): number[] {
  return values.map((_, index) => {
    const radius = Math.min(SMOOTHING_RADIUS, index, values.length - 1 - index)
    const window = values.slice(index - radius, index + radius + 1)
    return window.reduce((sum, value) => sum + value, 0) / window.length
  })
}

/** The steepest rise over {@link GRADE_WINDOW_M} between two points, in percent, if they span it. */
function steepestGrade(elevations: number[], from: number, to: number): number | null {
  const steps = GRADE_WINDOW_M / STEP_M
  let steepest: number | null = null
  for (let index = from; index + steps <= to; index += 1) {
    const rise = (elevations[index + steps] ?? 0) - (elevations[index] ?? 0)
    steepest = Math.max(steepest ?? -Infinity, (rise / GRADE_WINDOW_M) * 100)
  }
  return steepest
}

/**
 * Finds the stretches rising faster than {@link MIN_GRADE}, as pairs of profile indices.
 *
 * Measured against a steady rise at that grade, a climb runs from a low point to the next high one,
 * and ends once the ground falls {@link MAX_SETBACK_M} behind.
 */
function findRises(elevations: number[]): [foot: number, top: number][] {
  const lead = elevations.map((elevation, index) => elevation - MIN_GRADE * STEP_M * index)
  const at = (index: number): number => lead[index] ?? 0
  const rises: [number, number][] = []
  let foot = 0
  let top = 0
  lead.forEach((value, index) => {
    if (value > at(top)) {
      top = index
    } else if (value < at(foot) || at(top) - value > MAX_SETBACK_M) {
      rises.push([foot, top])
      foot = index
      top = index
    }
  })
  rises.push([foot, top])
  return rises
}

/** Seconds from leaving one distance to reaching another. */
function secondsBetween(section: ProfileSample[], startM: number, endM: number): number {
  const leaving = section.filter((sample) => sample.distance <= startM).pop()
  const reaching = section.find((sample) => sample.distance >= endM)
  return leaving && reaching ? (reaching.offsetMs - leaving.offsetMs) / 1000 : 0
}

/**
 * Finds an activity's climbs and its steepest 100 m from the distance and elevation channels.
 *
 * @param streams - The activity's samples.
 * @returns The climbing, or `null` when the channels are missing or cover less than 100 m.
 */
export function buildClimbProfile(streams: ActivityStreams): ClimbProfile | null {
  const climbs: Climb[] = []
  let maxGrade: number | null = null
  for (const section of profileSections(streams)) {
    const elevations = smooth(resample(section))
    const sectionGrade = steepestGrade(elevations, 0, elevations.length - 1)
    if (sectionGrade === null) {
      continue
    }
    maxGrade = Math.max(maxGrade ?? -Infinity, sectionGrade)
    for (const [foot, top] of findRises(elevations)) {
      const gainM = (elevations[top] ?? 0) - (elevations[foot] ?? 0)
      const steepest = steepestGrade(elevations, foot, top)
      if (gainM < MIN_GAIN_M || steepest === null) {
        continue
      }
      const startM = (section[0]?.distance ?? 0) + foot * STEP_M
      const lengthM = (top - foot) * STEP_M
      climbs.push({
        startM,
        lengthM,
        gainM,
        avgGrade: (gainM / lengthM) * 100,
        maxGrade: steepest,
        timeSeconds: secondsBetween(section, startM, startM + lengthM),
      })
    }
  }
  return maxGrade === null ? null : { climbs, maxGrade }
}

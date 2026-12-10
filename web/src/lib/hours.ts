import type { HourlyClicks } from "./api";

export interface HourSlot {
  /** "2026-12-10T14", the API's UTC hour bucket. */
  hour: string;
  /** Published noisy count, or null when the hour has no published count. */
  clicks: number | null;
}

export function hourBucket(moment: Date): string {
  return moment.toISOString().slice(0, 13);
}

/**
 * The last `count` closed UTC hours before `now`, oldest first, with the
 * published count for each. The current hour is left out because its count is
 * only published once the hour is over.
 */
export function lastClosedHours(published: HourlyClicks[], now: Date, count = 24): HourSlot[] {
  const byHour = new Map(published.map((entry) => [entry.hour, entry.clicks]));
  const currentHour = Date.UTC(now.getUTCFullYear(), now.getUTCMonth(), now.getUTCDate(), now.getUTCHours());
  const slots: HourSlot[] = [];
  for (let back = count; back >= 1; back--) {
    const hour = hourBucket(new Date(currentHour - back * 3_600_000));
    slots.push({ hour, clicks: byHour.get(hour) ?? null });
  }
  return slots;
}

/** Standard deviation of discrete Laplace noise with parameter exp(-epsilon). */
export function noiseStandardDeviation(epsilon: number): number {
  const a = Math.exp(-epsilon);
  return Math.sqrt((2 * a) / (1 - a) ** 2);
}

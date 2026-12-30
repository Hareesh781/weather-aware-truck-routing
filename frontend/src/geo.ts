import type { LngLat, Route } from "./types";

export const MILES_PER_DEGREE = 69;

/** Fast flat-earth distance in miles; plenty for screen-scale work. */
export function miles(a: LngLat, b: LngLat): number {
  const scale = Math.cos((((a[1] + b[1]) / 2) * Math.PI) / 180);
  return Math.hypot((a[0] - b[0]) * scale, a[1] - b[1]) * MILES_PER_DEGREE;
}

/** Where the truck is after `seconds`; it waits at the destination once there. */
export function positionAt(route: Route, seconds: number): LngLat {
  const segment =
    route.segments.find((s) => seconds <= s.seconds[s.seconds.length - 1]) ??
    route.segments[route.segments.length - 1];
  const times = segment.seconds;
  let hi = times.findIndex((t) => t >= seconds);
  if (hi === -1) hi = times.length - 1;
  if (hi === 0) return segment.coordinates[0];
  const span = times[hi] - times[hi - 1];
  const t = span ? Math.min((seconds - times[hi - 1]) / span, 1) : 1;
  const [a, b] = [segment.coordinates[hi - 1], segment.coordinates[hi]];
  return [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t];
}

/** The spot on `route` farthest from the other routes, so labels do not overlap. */
export function labelPoint(route: Route, others: Route[]): LngLat {
  const sample = (r: Route) =>
    Array.from({ length: 41 }, (_, i) => positionAt(r, (r.duration_s * i) / 40));
  const rivals = others.flatMap(sample);
  const candidates = sample(route).slice(6, 35);
  let best = candidates[Math.floor(candidates.length / 2)];
  let bestGap = -1;
  for (const point of candidates) {
    const gap = Math.min(...rivals.map((r) => miles(point, r)));
    if (gap > bestGap) [best, bestGap] = [point, gap];
  }
  return best;
}

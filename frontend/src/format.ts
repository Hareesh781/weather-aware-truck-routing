/**
 * The API sends times as local wall-clock plus offset ("2027-01-05T08:00-06:00").
 * They are shown in the place's own time, never converted to the browser's zone.
 */
const wall = (iso: string) => Date.parse(`${iso.slice(0, 16)}Z`);

const clock = new Intl.DateTimeFormat("en-US", {
  weekday: "short",
  hour: "numeric",
  minute: "2-digit",
  timeZone: "UTC",
});

export const formatTime = (iso: string, addSeconds = 0) =>
  clock.format(wall(iso) + addSeconds * 1000).replace(/,? at /, " ");

export function formatDuration(seconds: number): string {
  const minutes = Math.round(seconds / 60);
  const h = Math.floor(minutes / 60);
  const m = minutes % 60;
  return h ? `${h} h ${m} min` : `${m} min`;
}

export const formatMiles = (miles: number) =>
  `${miles >= 10 ? Math.round(miles).toLocaleString("en-US") : miles} mi`;

/** Value for <input type="datetime-local">, at the next full hour. */
export function nextHour(now = new Date()): string {
  const d = new Date(now);
  d.setHours(d.getHours() + 1, 0, 0, 0);
  return new Date(d.getTime() - d.getTimezoneOffset() * 60_000).toISOString().slice(0, 16);
}

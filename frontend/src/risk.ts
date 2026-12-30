import type { Checkpoint, Level } from "./types";

/** Index = risk level sent by the API. Colors always appear with their name. */
export const LEVELS: { name: string; color: string; ink: string }[] = [
  { name: "Low", color: "#0aac23", ink: "#fff" },
  { name: "Moderate", color: "#fbb315", ink: "#0b0b0b" },
  { name: "High", color: "#f0803c", ink: "#0b0b0b" },
  { name: "Severe", color: "#c81e3a", ink: "#fff" },
  { name: "No Travel", color: "#4a1259", ink: "#fff" },
];

export const levelName = (level: Level) => LEVELS[level].name;

/** e.g. "Severe: wind 41 mph with this load". */
export function describe(c: Checkpoint): string {
  if (!c.cause) return "Low";
  const amount = {
    wind: `wind ${c.wind_mph} mph`,
    rain: `rain ${c.rain_in_hr} in/hr`,
    snow: `snow ${c.snow_in_hr} in/hr`,
  }[c.cause];
  return `${levelName(c.level)}: ${amount}${c.load_adjusted ? " with this load" : ""}`;
}

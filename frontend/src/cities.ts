import cities from "./cities.json";
import type { Place } from "./types";

const STATES: Record<string, string> = {
  al: "alabama", az: "arizona", ar: "arkansas", ca: "california", co: "colorado", ct: "connecticut",
  de: "delaware", fl: "florida", ga: "georgia", id: "idaho", il: "illinois", in: "indiana", ia: "iowa",
  ks: "kansas", ky: "kentucky", la: "louisiana", me: "maine", md: "maryland", ma: "massachusetts",
  mi: "michigan", mn: "minnesota", ms: "mississippi", mo: "missouri", mt: "montana", ne: "nebraska",
  nv: "nevada", nh: "new hampshire", nj: "new jersey", nm: "new mexico", ny: "new york",
  nc: "north carolina", nd: "north dakota", oh: "ohio", ok: "oklahoma", or: "oregon", pa: "pennsylvania",
  ri: "rhode island", sc: "south carolina", sd: "south dakota", tn: "tennessee", tx: "texas", ut: "utah",
  vt: "vermont", va: "virginia", wa: "washington", wv: "west virginia", wi: "wisconsin", wy: "wyoming",
};

const normalize = (text: string) =>
  text.toLowerCase().replace(/[.,]/g, " ").replace(/\s+/g, " ").trim();

// The file is sorted by population, so the first match is the likeliest.
const index = (cities as [string, number, number][]).map(([label, lat, lon]) => ({
  key: normalize(label),
  place: { label, lat, lon },
}));

/** Major US cities whose "city state" starts with the query. No network needed. */
export function matchCities(query: string, limit = 5): Place[] {
  const typed = normalize(query);
  if (typed.length < 2) return [];
  const spelled = typed.replace(/ ([a-z]{2})$/, (all, code) => (STATES[code] ? ` ${STATES[code]}` : all));
  return index
    .filter(({ key }) => key.startsWith(typed) || key.startsWith(spelled))
    .slice(0, limit)
    .map(({ place }) => place);
}

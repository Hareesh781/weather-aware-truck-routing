import type { Place, Plan, PlanRequest } from "./types";

async function send<T>(url: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (error) {
    if ((error as Error).name === "AbortError") throw error;
    throw new Error("Could not reach the server. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(body?.error ?? "The server had a problem. Please try again.");
  return body as T;
}

const searches = new Map<string, Place[]>();

export async function searchPlaces(query: string, signal?: AbortSignal): Promise<Place[]> {
  const key = query.trim().toLowerCase();
  const known = searches.get(key);
  if (known) return known;
  const url = `/api/geocode?q=${encodeURIComponent(query)}`;
  const { places } = await send<{ places: Place[] }>(url, { signal });
  searches.set(key, places);
  return places;
}

let latest: { key: string; plan: Promise<Plan> } | null = null;

/**
 * Plans a trip. The form calls this early, as soon as it is complete, and the
 * same promise answers the button, so most of the wait is over by then.
 */
export function planTrip(request: PlanRequest): Promise<Plan> {
  const key = JSON.stringify(request);
  if (latest?.key === key) return latest.plan;
  const plan = send<Plan>("/api/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: key,
  });
  latest = { key, plan };
  plan.catch(() => {
    if (latest?.key === key) latest = null; // let the button try again
  });
  return plan;
}

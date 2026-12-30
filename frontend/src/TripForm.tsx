import { useEffect, useState, type FormEvent } from "react";
import { planTrip, searchPlaces } from "./api";
import { matchCities } from "./cities";
import { nextHour } from "./format";
import { PlaceInput } from "./PlaceInput";
import type { Place, PlanRequest } from "./types";

interface Props {
  busy: boolean;
  onSubmit: (request: PlanRequest) => void;
  onError: (message: string) => void;
}

interface Entry {
  text: string;
  place: Place | null;
}

const entry = (label: string, lat: number, lon: number): Entry => ({
  text: label,
  place: { label, lat, lon },
});

/** Uses the chosen suggestion, or looks up what was typed. */
async function resolve({ text, place }: Entry): Promise<Entry> {
  if (place) return { text, place };
  const first = matchCities(text)[0] ?? (await searchPlaces(text))[0];
  if (!first) throw new Error(`No place found for "${text}". Try a city and state.`);
  return { text: first.label, place: first };
}

export function TripForm({ busy, onSubmit, onError }: Props) {
  const [origin, setOrigin] = useState(entry("Chicago, Illinois", 41.8781, -87.6298));
  const [destination, setDestination] = useState(entry("Denver, Colorado", 39.7392, -104.9903));
  const [departure, setDeparture] = useState(nextHour);
  const [load, setLoad] = useState("42000");
  const [interval, setInterval] = useState(25);

  const request = (from: Place, to: Place): PlanRequest => ({
    origin: from,
    destination: to,
    departure,
    load_lb: Number(load),
    interval_mi: interval,
  });

  // Start planning in the background once the form is complete and stops changing.
  useEffect(() => {
    const ready = origin.place && destination.place && departure && load && Number(load) <= 80000;
    if (!ready) return;
    const early = request(origin.place!, destination.place!);
    const timer = setTimeout(() => planTrip(early).catch(() => {}), 500);
    return () => clearTimeout(timer);
  }, [origin.place, destination.place, departure, load, interval]);

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      const [from, to] = await Promise.all([resolve(origin), resolve(destination)]);
      setOrigin(from);
      setDestination(to);
      onSubmit(request(from.place!, to.place!));
    } catch (error) {
      onError((error as Error).message);
    }
  }

  return (
    <form onSubmit={submit} className="trip-form">
      <PlaceInput label="Origin" {...origin} onChange={(text, place) => setOrigin({ text, place })} />
      <PlaceInput
        label="Destination"
        {...destination}
        onChange={(text, place) => setDestination({ text, place })}
      />
      <div className="field">
        <label htmlFor="departure">Departure (origin's local time)</label>
        <input
          id="departure"
          type="datetime-local"
          required
          value={departure}
          onChange={(e) => setDeparture(e.target.value)}
        />
      </div>
      <div className="field">
        <label htmlFor="load">Load weight (lb)</label>
        <input
          id="load"
          type="number"
          inputMode="numeric"
          min={0}
          max={80000}
          required
          value={load}
          onChange={(e) => setLoad(e.target.value)}
        />
      </div>
      <fieldset className="field wide">
        <legend>Check weather every</legend>
        <div className="segmented">
          {[10, 25, 50].map((value) => (
            <label key={value}>
              <input
                type="radio"
                name="interval"
                checked={interval === value}
                onChange={() => setInterval(value)}
              />
              <span>{value} mi</span>
            </label>
          ))}
        </div>
      </fieldset>
      <button type="submit" className="primary wide" disabled={busy}>
        {busy ? "Checking routes and weather…" : "Compare routes"}
      </button>
    </form>
  );
}

import { describe, expect, it } from "vitest";
import { matchCities } from "./cities";
import { formatDuration, formatTime } from "./format";
import { labelPoint, positionAt } from "./geo";
import { nearestPoints, valuesAt } from "./heatmap";
import type { Heatmap, Route } from "./types";

const heat: Heatmap = {
  hours: 1,
  radius_mi: 12,
  step_deg: 0.1,
  points: [[-100, 40], [-99, 40]],
  layers: { wind: [[0, 100], [100, 300]], rain: [[50, 0], [50, 0]], snow: [[0, 0], [0, 0]] },
};

const route = (lat: number) =>
  ({
    duration_s: 200,
    segments: [
      { level: 0, coordinates: [[-100, lat], [-99, lat]], seconds: [0, 100] },
      { level: 1, coordinates: [[-99, lat], [-98, lat]], seconds: [100, 200] },
    ],
  }) as unknown as Route;

describe("heatmap", () => {
  it("blends between forecast hours", () => {
    expect([...valuesAt(heat, "wind", 0.5)]).toEqual([50, 200]);
    expect([...valuesAt(heat, "wind", 1)]).toEqual([100, 300]);
  });
  it("uses the worst condition for the combined layer", () => {
    expect([...valuesAt(heat, "all", 0)]).toEqual([50, 100]);
  });
  it("weights nearby points more, adding up to 1", () => {
    const found = nearestPoints([-100, 40], heat.points);
    expect(found[0][0]).toBe(0);
    expect(found[0][1]).toBeGreaterThan(0.99);
    expect(found.reduce((sum, [, w]) => sum + w, 0)).toBeCloseTo(1);
  });
});

describe("city suggestions", () => {
  const labels = (query: string) => matchCities(query).map((p) => p.label);
  it("matches while typing, biggest city first", () => {
    expect(labels("dal")).toEqual(["Dallas, Texas"]);
    expect(labels("portland")[0]).toBe("Portland, Oregon");
  });
  it("understands state codes and punctuation", () => {
    expect(labels("Kansas City, MO")).toEqual(["Kansas City, Missouri"]);
    expect(labels("st louis")).toEqual(["St. Louis, Missouri"]);
  });
  it("leaves addresses to the full search", () => {
    expect(labels("1600 Pennsylvania Ave")).toEqual([]);
  });
});

describe("truck position", () => {
  it("moves with the route's own timing and stops at the end", () => {
    expect(positionAt(route(40), 0)).toEqual([-100, 40]);
    expect(positionAt(route(40), 150)).toEqual([-98.5, 40]);
    expect(positionAt(route(40), 9999)).toEqual([-98, 40]);
  });
  it("labels a route on its own line", () => {
    expect(labelPoint(route(40), [route(41)])[1]).toBe(40);
  });
});

describe("format", () => {
  it("keeps the place's own clock time", () => {
    expect(formatTime("2027-01-05T08:00:00-06:00")).toContain("8:00");
    expect(formatTime("2027-01-05T23:30-08:00", 3600)).toContain("12:30");
  });
  it("carries rounded minutes into hours", () => {
    expect(formatDuration(3599)).toBe("1 h 0 min");
  });
});

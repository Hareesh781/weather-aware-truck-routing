/**
 * Draws the forecast as a colored band along the routes.
 *
 * The slow part (which forecast points influence which pixel) is done once per
 * plan. Each frame is then a small weighted sum, so the slider and playback can
 * redraw on every animation frame without another network request.
 */
import { MILES_PER_DEGREE, positionAt } from "./geo";
import { LEVELS } from "./risk";
import type { Heatmap, Layer, LngLat, Route } from "./types";

const LONG_SIDE_PX = 260;
const NEIGHBORS = 4;
const RAMP_STEPS = 500; // scores 0-5 in hundredths

const mercatorY = (lat: number) => Math.log(Math.tan(Math.PI / 4 + (lat * Math.PI) / 360));
const milesPerLonDegree = (lat: number) => MILES_PER_DEGREE * Math.cos((lat * Math.PI) / 180);
const inverseY = (y: number) => (Math.atan(Math.exp(y)) * 360) / Math.PI - 90;

/** RGBA per score: each level's color sits mid-band and blends into the next. */
export function buildRamp(): Uint8ClampedArray {
  const ramp = new Uint8ClampedArray((RAMP_STEPS + 1) * 4);
  const colors = LEVELS.map(({ color }) =>
    [1, 3, 5].map((i) => parseInt(color.slice(i, i + 2), 16)),
  );
  for (let i = 0; i <= RAMP_STEPS; i++) {
    const score = i / 100;
    const at = Math.min(Math.max(score - 0.5, 0), 4);
    const low = Math.min(Math.floor(at), 3);
    for (let c = 0; c < 3; c++) {
      ramp[i * 4 + c] = colors[low][c] + (colors[low + 1][c] - colors[low][c]) * (at - low);
    }
    ramp[i * 4 + 3] = 255 * Math.min(0.14 + score * 0.26, 0.78);
  }
  return ramp;
}

/** Score per forecast point at a fractional hour. "all" takes the worst condition. */
export function valuesAt(heat: Heatmap, layer: Layer, hour: number): Float32Array {
  const h0 = Math.min(Math.max(Math.floor(hour), 0), heat.hours);
  const h1 = Math.min(h0 + 1, heat.hours);
  const t = hour - h0;
  const names = layer === "all" ? (["wind", "rain", "snow"] as const) : ([layer] as const);
  const out = new Float32Array(heat.points.length);
  for (const name of names) {
    const [a, b] = [heat.layers[name][h0], heat.layers[name][h1]];
    for (let i = 0; i < out.length; i++) out[i] = Math.max(out[i], a[i] + (b[i] - a[i]) * t);
  }
  return out;
}

export class HeatmapPainter {
  readonly canvas = document.createElement("canvas");
  readonly corners: [LngLat, LngLat, LngLat, LngLat];
  private readonly ctx: CanvasRenderingContext2D;
  private readonly image: ImageData;
  private readonly ramp = buildRamp();
  /** Visible pixels, their edge fade, and NEIGHBORS (index, weight) pairs each. */
  private readonly pixels: Uint32Array;
  private readonly fade: Float32Array;
  private readonly indexes: Uint16Array;
  private readonly weights: Float32Array;

  constructor(
    private readonly heat: Heatmap,
    routes: Route[],
  ) {
    const radius = heat.radius_mi;
    const spine = routes.flatMap((r) => {
      const count = Math.ceil(r.distance_mi / (radius / 3));
      return Array.from({ length: count + 1 }, (_, i) => positionAt(r, (r.duration_s * i) / count));
    });
    const lats = spine.map((p) => p[1]);
    const lons = spine.map((p) => p[0]);
    const padLat = radius / MILES_PER_DEGREE;
    const maxAbsLat = Math.max(...lats.map(Math.abs)) + padLat;
    const padLon = padLat / Math.cos((maxAbsLat * Math.PI) / 180);
    const west = Math.min(...lons) - padLon;
    const east = Math.max(...lons) + padLon;
    const south = Math.min(...lats) - padLat;
    const north = Math.max(...lats) + padLat;
    this.corners = [[west, north], [east, north], [east, south], [west, south]];

    const top = mercatorY(north);
    const bottom = mercatorY(south);
    const spanX = ((east - west) * Math.PI) / 180;
    const scale = LONG_SIDE_PX / Math.max(spanX, top - bottom);
    const width = Math.max(Math.round(spanX * scale), 2);
    const height = Math.max(Math.round((top - bottom) * scale), 2);
    this.canvas.width = width;
    this.canvas.height = height;
    this.ctx = this.canvas.getContext("2d")!;
    this.image = this.ctx.createImageData(width, height);

    const pixels: number[] = [];
    const fade: number[] = [];
    const indexes: number[] = [];
    const weights: number[] = [];
    for (let y = 0; y < height; y++) {
      const lat = inverseY(top - ((y + 0.5) / height) * (top - bottom));
      const lonScale = milesPerLonDegree(lat);
      for (let x = 0; x < width; x++) {
        const here: LngLat = [west + ((x + 0.5) / width) * (east - west), lat];
        let nearestSq = Infinity;
        for (const p of spine) {
          const dx = (here[0] - p[0]) * lonScale;
          const dy = (lat - p[1]) * MILES_PER_DEGREE;
          nearestSq = Math.min(nearestSq, dx * dx + dy * dy);
        }
        if (nearestSq >= radius * radius) continue;
        const nearest = Math.sqrt(nearestSq);
        const edge = Math.min((radius - nearest) / (radius * 0.4), 1);
        pixels.push(y * width + x);
        fade.push(edge * edge * (3 - 2 * edge));
        for (const [index, weight] of nearestPoints(here, heat.points)) {
          indexes.push(index);
          weights.push(weight);
        }
      }
    }
    this.pixels = Uint32Array.from(pixels);
    this.fade = Float32Array.from(fade);
    this.indexes = Uint16Array.from(indexes);
    this.weights = Float32Array.from(weights);
  }

  draw(layer: Layer, hour: number) {
    const values = valuesAt(this.heat, layer, hour);
    const { data } = this.image;
    for (let p = 0; p < this.pixels.length; p++) {
      let score = 0;
      for (let k = p * NEIGHBORS; k < (p + 1) * NEIGHBORS; k++) {
        score += values[this.indexes[k]] * this.weights[k];
      }
      const from = Math.min(Math.round(score), RAMP_STEPS) * 4;
      const to = this.pixels[p] * 4;
      data[to] = this.ramp[from];
      data[to + 1] = this.ramp[from + 1];
      data[to + 2] = this.ramp[from + 2];
      data[to + 3] = this.ramp[from + 3] * this.fade[p];
    }
    this.ctx.putImageData(this.image, 0, 0);
  }
}

/** The closest points with inverse-square weights that add up to 1. */
export function nearestPoints(here: LngLat, points: LngLat[]): [number, number][] {
  const lonScale = milesPerLonDegree(here[1]);
  const best: [index: number, distanceSq: number][] = [];
  for (let i = 0; i < points.length; i++) {
    const dx = (points[i][0] - here[0]) * lonScale;
    const dy = (points[i][1] - here[1]) * MILES_PER_DEGREE;
    const d = dx * dx + dy * dy;
    if (best.length === NEIGHBORS && d >= best[NEIGHBORS - 1][1]) continue;
    let at = best.length;
    while (at > 0 && best[at - 1][1] > d) at--;
    best.splice(at, 0, [i, d]);
    if (best.length > NEIGHBORS) best.pop();
  }
  while (best.length < NEIGHBORS) best.push([best[0][0], Infinity]);
  const raw = best.map(([, d]) => 1 / (d + 1));
  const total = raw.reduce((a, b) => a + b, 0);
  return best.map(([i], k) => [i, raw[k] / total]);
}

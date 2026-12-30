export type Level = 0 | 1 | 2 | 3 | 4;
export type Layer = "all" | "wind" | "rain" | "snow";
export type LngLat = [number, number];

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface PlanRequest {
  origin: Place;
  destination: Place;
  departure: string;
  load_lb: number;
  interval_mi: number;
}

export interface Checkpoint {
  mile: number;
  lat: number;
  lon: number;
  elapsed_s: number;
  eta: string;
  timezone: string;
  wind_mph: number;
  gust_mph: number | null;
  rain_in_hr: number;
  snow_in_hr: number;
  level: Level;
  cause: "wind" | "rain" | "snow" | null;
  load_adjusted: boolean;
}

export interface Segment {
  level: Level;
  coordinates: LngLat[];
  seconds: number[];
}

export interface Route {
  id: string;
  rank: number;
  travelable: boolean;
  distance_mi: number;
  duration_s: number;
  delay_s: number;
  average_risk: number;
  worst_level: Level;
  miles_by_level: number[];
  checkpoints: Checkpoint[];
  segments: Segment[];
}

export interface Heatmap {
  hours: number;
  radius_mi: number;
  step_deg: number;
  points: LngLat[];
  /** Risk score x100, indexed [hour][point]. */
  layers: Record<Exclude<Layer, "all">, number[][]>;
}

export interface Plan {
  origin: Place;
  destination: Place;
  departure: string;
  timezone: string;
  load_lb: number;
  interval_mi: number;
  routing_engine: string;
  weather_grid_mi: number;
  recommendation: { route_id: string | null; reason: string };
  routes: Route[];
  heatmap: Heatmap;
}

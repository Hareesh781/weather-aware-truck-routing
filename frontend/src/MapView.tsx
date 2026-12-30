import { useEffect, useRef, useState } from "react";
import maplibregl, { type CanvasSource, type GeoJSONSource } from "maplibre-gl";
import { formatDuration, formatMiles, formatTime } from "./format";
import { labelPoint, positionAt } from "./geo";
import { HeatmapPainter } from "./heatmap";
import { LEVELS, describe } from "./risk";
import type { Checkpoint, Layer, LngLat, Plan, Route } from "./types";

const BASEMAP = "https://tiles.openfreemap.org/styles/positron";
const HEAT = "heat";
const LEVEL_COLOR = [
  "match",
  ["get", "level"],
  ...LEVELS.flatMap(({ color }, level) => [level, color]),
  "#888",
] as unknown as maplibregl.ExpressionSpecification;

interface Props {
  plan: Plan | null;
  selectedId: string;
  hour: number;
  layer: Layer;
  /** A checkpoint picked in the table; a new object each time so repeats work. */
  focus: { index: number } | null;
  onSelect: (id: string) => void;
}

const feature = (geometry: GeoJSON.Geometry, properties: object): GeoJSON.Feature => ({
  type: "Feature",
  geometry,
  properties: { ...properties },
});
const collection = (features: GeoJSON.Feature[]): GeoJSON.FeatureCollection => ({
  type: "FeatureCollection",
  features,
});

const lines = (routes: Route[]) =>
  collection(
    routes.flatMap((r) =>
      r.segments.map((s) =>
        feature({ type: "LineString", coordinates: s.coordinates }, { route: r.id, level: s.level }),
      ),
    ),
  );
const dots = (routes: Route[]) =>
  collection(
    routes.flatMap((r) =>
      r.checkpoints.map((c, index) =>
        feature({ type: "Point", coordinates: [c.lon, c.lat] }, { route: r.id, level: c.level, index }),
      ),
    ),
  );

function popupContent(route: Route, c: Checkpoint): HTMLElement {
  const box = document.createElement("div");
  const add = (tag: string, text: string) =>
    box.appendChild(Object.assign(document.createElement(tag), { textContent: text }));
  add("strong", `Route ${route.id}, mile ${Math.round(c.mile)}`);
  add("p", `ETA ${formatTime(c.eta)} ${c.timezone}`);
  add("p", describe(c)).style.fontWeight = "600";
  // Gusts are an hourly figure, so in calm air they can read below the wind at the ETA.
  const gusts = c.gust_mph != null && c.gust_mph > c.wind_mph ? `, gusts ${c.gust_mph}` : "";
  add("p", `Wind ${c.wind_mph} mph${gusts}`);
  add("p", `Rain ${c.rain_in_hr} in/hr, snow ${c.snow_in_hr} in/hr`);
  return box;
}

function pin(className: string, text: string): HTMLElement {
  return Object.assign(document.createElement("div"), { className, textContent: text });
}

export function MapView({ plan, selectedId, hour, layer, focus, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const [map, setMap] = useState<maplibregl.Map | null>(null);
  const popup = useRef<maplibregl.Popup>();
  const painter = useRef<HeatmapPainter>();
  const truck = useRef<maplibregl.Marker>();
  const latest = useRef({ plan, onSelect });
  latest.current = { plan, onSelect };
  const selected = plan?.routes.find((r) => r.id === selectedId);

  // Create the map once, with empty route layers above the roads and below the labels.
  useEffect(() => {
    const instance = new maplibregl.Map({
      container: container.current!,
      style: BASEMAP,
      center: [-97, 39.5],
      zoom: 3.6,
      attributionControl: { compact: true, customAttribution: "Weather: Open-Meteo" },
    });
    instance.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right");
    popup.current = new maplibregl.Popup({ closeButton: false, offset: 12, maxWidth: "260px" });

    instance.on("load", () => {
      const labels = instance.getStyle().layers.find((l) => l.type === "symbol")?.id;
      instance.addSource("lines", { type: "geojson", data: collection([]) });
      instance.addSource("dots", { type: "geojson", data: collection([]) });
      const round = { "line-cap": "round", "line-join": "round" } as const;
      instance.addLayer({ id: "casing", type: "line", source: "lines", layout: round }, labels);
      instance.addLayer(
        { id: "lines", type: "line", source: "lines", layout: round, paint: { "line-color": LEVEL_COLOR } },
        labels,
      );
      instance.addLayer({
        id: "dots",
        type: "circle",
        source: "dots",
        paint: { "circle-color": LEVEL_COLOR, "circle-stroke-color": "#fff" },
      });

      instance.on("mousemove", "dots", (e) => showPopup(e.features![0].properties));
      instance.on("click", "dots", (e) => showPopup(e.features![0].properties));
      instance.on("mouseleave", "dots", () => popup.current!.remove());
      instance.on("click", "lines", (e) => latest.current.onSelect(e.features![0].properties.route));
      for (const id of ["dots", "lines"]) {
        instance.on("mouseenter", id, () => (instance.getCanvas().style.cursor = "pointer"));
        instance.on("mouseleave", id, () => (instance.getCanvas().style.cursor = ""));
      }
      setMap(instance);
    });

    function showPopup({ route: id, index }: Record<string, any>) {
      const route = latest.current.plan?.routes.find((r) => r.id === id);
      const c = route?.checkpoints[index];
      if (route && c) popup.current!.setLngLat([c.lon, c.lat]).setDOMContent(popupContent(route, c)).addTo(instance);
    }
    return () => {
      setMap(null);
      instance.remove();
    };
  }, []);

  // A new plan: routes, end pins, heatmap surface and view.
  useEffect(() => {
    if (!map || !plan) return;
    popup.current!.remove();
    (map.getSource("lines") as GeoJSONSource).setData(lines(plan.routes));
    (map.getSource("dots") as GeoJSONSource).setData(dots(plan.routes));

    const heat = new HeatmapPainter(plan.heatmap, plan.routes);
    painter.current = heat;
    map.addSource(HEAT, { type: "canvas", canvas: heat.canvas, coordinates: heat.corners, animate: false });
    map.addLayer({ id: HEAT, type: "raster", source: HEAT, paint: { "raster-fade-duration": 0 } }, "casing");

    const markers = (
      [["Start", plan.origin], ["End", plan.destination]] as const
    ).map(([name, place]) =>
      new maplibregl.Marker({ element: pin("end-pin", name), anchor: "bottom", offset: [0, -10] })
        .setLngLat([place.lon, place.lat])
        .addTo(map),
    );
    truck.current = new maplibregl.Marker({ element: pin("truck", "🚚") })
      .setLngLat([plan.origin.lon, plan.origin.lat])
      .addTo(map);

    const bounds = new maplibregl.LngLatBounds();
    plan.routes.forEach((r) => r.segments.forEach((s) => s.coordinates.forEach((c) => bounds.extend(c))));
    const wide = map.getContainer().clientWidth > 700;
    map.fitBounds(bounds, {
      padding: wide ? { top: 60, left: 60, right: 60, bottom: 180 } : { top: 50, left: 30, right: 30, bottom: 50 },
      duration: 600,
    });
    return () => {
      markers.forEach((m) => m.remove());
      truck.current?.remove();
      painter.current = undefined;
      if (map.getLayer(HEAT)) map.removeLayer(HEAT);
      if (map.getSource(HEAT)) map.removeSource(HEAT);
    };
  }, [map, plan]);

  // Route emphasis and labels follow the selection.
  useEffect(() => {
    if (!map || !plan) return;
    const pick = (on: number | string, off: number | string) =>
      ["case", ["==", ["get", "route"], selectedId], on, off] as unknown as maplibregl.ExpressionSpecification;
    map.setPaintProperty("casing", "line-color", pick("#14395f", "#ffffff"));
    map.setPaintProperty("casing", "line-width", pick(9, 5.5));
    map.setPaintProperty("lines", "line-width", pick(5, 3));
    map.setPaintProperty("lines", "line-opacity", pick(1, 0.8));
    map.setPaintProperty("dots", "circle-radius", pick(6, 3.5));
    map.setPaintProperty("dots", "circle-stroke-width", pick(2, 1));
    for (const id of ["casing", "lines"]) map.setLayoutProperty(id, "line-sort-key", pick(1, 0));
    map.setLayoutProperty("dots", "circle-sort-key", pick(1, 0));

    const labels = plan.routes.map((route) => {
      const element = document.createElement("button");
      element.type = "button";
      element.className = route.id === selectedId ? "route-label selected" : "route-label";
      const summary = `${route.id}  ${formatDuration(route.duration_s)}, ${formatMiles(route.distance_mi)}`;
      const roomy = map.getContainer().clientWidth > 700 || route.id === selectedId;
      element.textContent = roomy ? summary : route.id; // full labels would overlap on a phone
      element.setAttribute("aria-label", `Select route ${summary}`);
      element.addEventListener("click", () => latest.current.onSelect(route.id));
      const at: LngLat = labelPoint(route, plan.routes.filter((r) => r !== route));
      return new maplibregl.Marker({ element, anchor: "bottom", offset: [0, -8] }).setLngLat(at).addTo(map);
    });
    return () => labels.forEach((l) => l.remove());
  }, [map, plan, selectedId]);

  // The slider only repaints the small heatmap canvas and moves the truck.
  useEffect(() => {
    if (!map || !painter.current) return;
    painter.current.draw(layer, hour);
    const source = map.getSource(HEAT) as CanvasSource | undefined;
    source?.play(); // play + pause uploads exactly one new frame
    source?.pause();
    map.triggerRepaint();
  }, [map, plan, layer, hour]);
  useEffect(() => {
    if (selected) truck.current?.setLngLat(positionAt(selected, hour * 3600));
  }, [map, plan, selected, hour]);

  useEffect(() => {
    const c = focus && selected?.checkpoints[focus.index];
    if (!map || !c || !selected) return;
    map.easeTo({ center: [c.lon, c.lat], zoom: Math.max(map.getZoom(), 7) });
    popup.current!.setLngLat([c.lon, c.lat]).setDOMContent(popupContent(selected, c)).addTo(map);
    // Only a new pick should move the map, not a route change, so `focus` is the one trigger.
  }, [focus]);

  return <div ref={container} className="map" aria-label="Map of routes, checkpoints and weather" />;
}

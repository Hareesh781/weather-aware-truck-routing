import { useCallback, useRef, useState } from "react";
import { planTrip } from "./api";
import { CheckpointTable } from "./CheckpointTable";
import { ForecastSlider } from "./ForecastSlider";
import { HowItWorks } from "./HowItWorks";
import { MapView } from "./MapView";
import { RouteList } from "./RouteList";
import { TripForm } from "./TripForm";
import type { Layer, Plan, PlanRequest } from "./types";

export function App() {
  const [plan, setPlan] = useState<Plan | null>(null);
  const [selectedId, setSelectedId] = useState("A");
  const [hour, setHour] = useState(0);
  const [layer, setLayer] = useState<Layer>("all");
  const [focus, setFocus] = useState<{ index: number } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const newest = useRef<PlanRequest>();

  const submit = useCallback(async (request: PlanRequest) => {
    newest.current = request;
    setBusy(true);
    setError("");
    try {
      const next = await planTrip(request);
      if (newest.current !== request) return;
      setPlan(next);
      setSelectedId("A"); // the API returns routes best first
      setHour(0);
      setFocus(null);
    } catch (problem) {
      if (newest.current === request) setError((problem as Error).message);
    } finally {
      if (newest.current === request) setBusy(false);
    }
  }, []);

  const selected = plan?.routes.find((r) => r.id === selectedId);
  return (
    <div className="app">
      <aside className="panel">
        <header>
          <h1>Weather-aware truck routing</h1>
        </header>
        <TripForm busy={busy} onSubmit={submit} onError={setError} />
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        {plan && selected && (
          <div className={busy ? "results stale" : "results"}>
            <RouteList plan={plan} selectedId={selectedId} onSelect={setSelectedId} />
            <CheckpointTable route={selected} onFocus={(index) => setFocus({ index })} />
            <p className="note">
              Times assume continuous driving, without rest breaks. Routes: {plan.routing_engine}. Weather:
              Open-Meteo, one forecast per {plan.weather_grid_mi} mi area.
            </p>
          </div>
        )}
        <HowItWorks key={plan ? "closed" : "open"} open={!plan} />
      </aside>
      <main>
        <MapView
          plan={plan}
          selectedId={selectedId}
          hour={hour}
          layer={layer}
          focus={focus}
          onSelect={setSelectedId}
        />
        {plan && <ForecastSlider plan={plan} hour={hour} layer={layer} onHour={setHour} onLayer={setLayer} />}
      </main>
    </div>
  );
}

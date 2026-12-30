import { formatDuration, formatMiles, formatTime } from "./format";
import { LEVELS } from "./risk";
import type { Plan, Route } from "./types";

interface Props {
  plan: Plan;
  selectedId: string;
  onSelect: (id: string) => void;
}

export function RouteList({ plan, selectedId, onSelect }: Props) {
  const { recommendation, routes } = plan;
  return (
    <section aria-label="Route options">
      <div className={recommendation.route_id ? "verdict" : "verdict stop"} role="status">
        <h2>{recommendation.route_id ? `Take route ${recommendation.route_id}` : "Do not travel"}</h2>
        <p>{recommendation.reason}</p>
      </div>
      <ul className="routes">
        {routes.map((route) => (
          <li key={route.id}>
            <RouteCard route={route} selected={route.id === selectedId} onSelect={onSelect} />
          </li>
        ))}
      </ul>
      {routes.length < 3 && (
        <p className="note">
          Only {routes.length} distinct {routes.length === 1 ? "route exists" : "routes exist"} for this trip.
        </p>
      )}
    </section>
  );
}

function RouteCard({ route, selected, onSelect }: { route: Route; selected: boolean; onSelect: (id: string) => void }) {
  const last = route.checkpoints[route.checkpoints.length - 1];
  const present = route.miles_by_level.map((miles, level) => ({ miles, level })).filter((r) => r.miles > 0);
  return (
    <button type="button" className="route" aria-pressed={selected} onClick={() => onSelect(route.id)}>
      <span className="route-top">
        <span className="route-id">{route.id}</span>
        <strong>{formatDuration(route.duration_s)}</strong>
        <span>{formatMiles(route.distance_mi)}</span>
        <span className="arrive">
          Arrive {formatTime(last.eta)} {last.timezone}
        </span>
      </span>
      <span className="bar" aria-hidden="true">
        {present.map(({ miles, level }) => (
          <i key={level} style={{ flexGrow: miles, background: LEVELS[level].color }} />
        ))}
      </span>
      <span className="mix">
        {present.map(({ miles, level }) => (
          <span key={level}>
            <i style={{ background: LEVELS[level].color }} />
            {LEVELS[level].name} {formatMiles(miles)}
          </span>
        ))}
      </span>
      <span className="route-foot">
        Average risk {route.average_risk.toFixed(2)} of 4
        {route.delay_s >= 60 ? `, ${formatDuration(route.delay_s)} slower than the fastest` : ", fastest"}
      </span>
    </button>
  );
}

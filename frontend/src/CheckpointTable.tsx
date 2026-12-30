import { formatTime } from "./format";
import { LEVELS } from "./risk";
import type { Route } from "./types";

interface Props {
  route: Route;
  onFocus: (index: number) => void;
}

export function CheckpointTable({ route, onFocus }: Props) {
  return (
    <section className="checkpoints" aria-label={`Checkpoints on route ${route.id}`}>
      <h2>Route {route.id} checkpoints</h2>
      <table>
        <thead>
          <tr>
            <th className="num">Mile</th>
            <th>ETA</th>
            <th className="num">Wind<small>mph</small></th>
            <th className="num">Rain<small>in/hr</small></th>
            <th className="num">Snow<small>in/hr</small></th>
            <th>Risk</th>
          </tr>
        </thead>
        <tbody>
          {route.checkpoints.map((c, i) => (
            <tr key={c.mile} onClick={() => onFocus(i)}>
              <td className="num">
                <button type="button" aria-label={`Show mile ${c.mile} on the map`}>
                  {Math.round(c.mile)}
                </button>
              </td>
              <td>
                {formatTime(c.eta)} <small>{c.timezone}</small>
              </td>
              <td className="num">{c.wind_mph.toFixed(0)}</td>
              <td className="num">{c.rain_in_hr.toFixed(2)}</td>
              <td className="num">{c.snow_in_hr.toFixed(1)}</td>
              <td>
                <span className="tag" style={{ background: LEVELS[c.level].color, color: LEVELS[c.level].ink }}>
                  {LEVELS[c.level].name}
                </span>
                {c.load_adjusted && <small> load</small>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

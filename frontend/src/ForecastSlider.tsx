import { useEffect, useRef, useState } from "react";
import { formatTime } from "./format";
import { LEVELS } from "./risk";
import type { Layer, Plan } from "./types";

interface Props {
  plan: Plan;
  hour: number;
  layer: Layer;
  onHour: (hour: number) => void;
  onLayer: (layer: Layer) => void;
}

const HOURS_PER_SECOND = 4;
const LAYERS: [Layer, string][] = [
  ["all", "Overall risk"],
  ["wind", "Wind"],
  ["rain", "Rain"],
  ["snow", "Snow"],
];

export function ForecastSlider({ plan, hour, layer, onHour, onLayer }: Props) {
  const [playing, setPlaying] = useState(false);
  const current = useRef(hour);
  current.current = hour;
  const max = plan.heatmap.hours;

  useEffect(() => {
    if (!playing) return;
    let frame = 0;
    let last = performance.now();
    const tick = (now: number) => {
      const next = Math.min(current.current + ((now - last) / 1000) * HOURS_PER_SECOND, max);
      last = now;
      onHour(next);
      if (next >= max) setPlaying(false);
      else frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
  }, [playing, max, onHour]);

  const time = `${formatTime(plan.departure, hour * 3600)} ${plan.timezone}`;
  return (
    <section className="forecast" aria-label="Weather forecast heatmap">
      <div className="forecast-row">
        <button
          type="button"
          className="play"
          aria-label={playing ? "Pause forecast" : "Play forecast"}
          onClick={() => {
            if (!playing && hour >= max) onHour(0);
            setPlaying(!playing);
          }}
        >
          {playing ? "❚❚" : "▶"}
        </button>
        <div className="track">
          <input
            type="range"
            min={0}
            max={max}
            step={0.25}
            value={hour}
            aria-label="Hours after departure"
            aria-valuetext={`${Math.round(hour)} hours after departure, ${time}`}
            onChange={(e) => {
              setPlaying(false);
              onHour(Number(e.target.value));
            }}
          />
          <div className="ticks" aria-hidden="true">
            {[0, 12, 24, 36, 48].map((h) => (
              <span key={h}>{h} h</span>
            ))}
          </div>
        </div>
        <output>
          <strong>{time}</strong>
          <small>{Math.round(hour)} h after departure</small>
        </output>
      </div>
      <div className="forecast-row">
        <div className="segmented small" role="group" aria-label="Heatmap layer">
          {LAYERS.map(([value, name]) => (
            <label key={value}>
              <input type="radio" name="layer" checked={layer === value} onChange={() => onLayer(value)} />
              <span>{name}</span>
            </label>
          ))}
        </div>
        <ul className="legend" aria-label="Risk colors">
          {LEVELS.map(({ name, color }) => (
            <li key={name}>
              <i style={{ background: color }} />
              {name}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}

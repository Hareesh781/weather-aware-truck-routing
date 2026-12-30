import { useEffect, useId, useRef, useState } from "react";
import { searchPlaces } from "./api";
import { matchCities } from "./cities";
import type { Place } from "./types";

interface Props {
  label: string;
  text: string;
  place: Place | null;
  onChange: (text: string, place: Place | null) => void;
}

const MAX_OPTIONS = 6;
const merge = (places: Place[]) =>
  [...new Map(places.map((p) => [p.label, p])).values()].slice(0, MAX_OPTIONS);

/** Type-ahead place search (ARIA combobox): major cities at once, then every place. */
export function PlaceInput({ label, text, place, onChange }: Props) {
  const id = useId();
  const [options, setOptions] = useState<Place[]>([]);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(-1);
  const typed = useRef(false);

  useEffect(() => {
    if (place || !typed.current || text.trim().length < 2) {
      setOptions([]);
      return;
    }
    const cities = matchCities(text);
    setOptions(cities);
    setActive(-1);
    const controller = new AbortController();
    const timer = setTimeout(() => {
      searchPlaces(text, controller.signal)
        .then((places) => setOptions(merge([...cities, ...places])))
        .catch(() => {}); // Submitting repeats the search and reports any problem.
    }, 150);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [text, place]);

  const choose = (option: Place) => {
    onChange(option.label, option);
    setOpen(false);
  };
  const visible = open && options.length > 0;

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        value={text}
        placeholder="City or address"
        autoComplete="off"
        required
        role="combobox"
        aria-expanded={visible}
        aria-controls={`${id}-list`}
        aria-activedescendant={visible && active >= 0 ? `${id}-${active}` : undefined}
        onChange={(e) => {
          typed.current = true;
          onChange(e.target.value, null);
          setOpen(true);
        }}
        onFocus={(e) => {
          e.target.select();
          setOpen(true);
        }}
        onBlur={() => {
          setOpen(false);
          if (!place && options.length) choose(options[0]);
        }}
        onKeyDown={(e) => {
          if (!visible) return;
          if (e.key === "ArrowDown" || e.key === "ArrowUp") {
            e.preventDefault();
            const step = e.key === "ArrowDown" ? 1 : -1;
            setActive((a) => (a + step + options.length) % options.length);
          } else if (e.key === "Enter") {
            e.preventDefault();
            choose(options[Math.max(active, 0)]);
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {visible && (
        <ul id={`${id}-list`} role="listbox" aria-label={`${label} suggestions`}>
          {options.map((option, i) => (
            <li
              key={option.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseDown={(e) => {
                e.preventDefault();
                choose(option);
              }}
            >
              {option.label}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

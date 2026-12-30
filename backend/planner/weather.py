"""Hourly forecasts from Open-Meteo, shared between nearby points and cached."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from math import ceil

from django.conf import settings
from django.core.cache import cache

from .exceptions import UpstreamError
from .http import request_json
from .risk import Weather

HOUR = 3600
CACHE_SECONDS = 60 * 60
BATCH_SIZE = 100
MAX_FORECAST_DAYS = 16
FORECAST_SPANS = (6, 10, MAX_FORECAST_DAYS)  # few sizes, so changing the date reuses the cache
# Weather models are ~2-15 miles wide, so nearby points can share one forecast.
# The finest step that fits the request budget is used.
GRID_STEPS = (0.1, 0.15, 0.2, 0.3, 0.4, 0.6, 0.8)


@dataclass(frozen=True)
class Forecast:
    timezone: str
    times: list  # unix seconds, hourly
    wind: list  # mph at that instant
    gusts: list  # mph, maximum over the hour before
    rain: list  # inches over the hour before
    snow: list  # inches over the hour before

    def at(self, when):
        """(Weather, gust mph) at a unix time.

        Wind is an instant value, so it is interpolated. Rain and snow are totals
        for the hour *ending* at each timestamp, so 14:20 uses the 15:00 value.
        """
        position = (when - self.times[0]) / HOUR
        if not 0 <= position <= len(self.times) - 1:
            raise UpstreamError("The weather forecast does not reach far enough for this trip.")
        before, ending = int(position), ceil(position)
        t = position - before
        values = self.wind[before], self.wind[ending], self.rain[ending], self.snow[ending]
        if None in values:
            raise UpstreamError("The weather forecast is incomplete for part of this trip.")
        wind = values[0] + (values[1] - values[0]) * t
        return Weather(wind, values[2], values[3]), self.gusts[ending]


def snap(point, step):
    return round(round(point[0] / step) * step, 3), round(round(point[1] / step) * step, 3)


def choose_step(points, budget):
    """The finest grid step that keeps the number of distinct forecasts in budget."""
    return next(
        (s for s in GRID_STEPS if len({snap(p, s) for p in points}) <= budget), GRID_STEPS[-1]
    )


def fetch_forecasts(cells, days):
    """{cell: Forecast} for (lat, lon) cells, `days` days ahead from today."""
    days = next(span for span in FORECAST_SPANS if span >= days)
    cells = list(dict.fromkeys(cells))
    keys = {cell: f"wx:{cell[0]}:{cell[1]}:{days}" for cell in cells}
    cached = cache.get_many(keys.values())
    result = {c: cached[k] for c, k in keys.items() if k in cached}
    missing = [c for c in cells if c not in result]
    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        with ThreadPoolExecutor(min(4, len(batches))) as pool:
            for batch, forecasts in zip(batches, pool.map(lambda b: _fetch(b, days), batches)):
                result.update(zip(batch, forecasts))
        cache.set_many({keys[c]: result[c] for c in missing}, CACHE_SECONDS)
    return result


def _fetch(batch, days):
    data = request_json(
        "GET",
        f"{settings.OPEN_METEO_URL}/v1/forecast",
        service="weather",
        timeout=6,  # replies normally take about a second, so retry a stuck one early
        attempts=3,
        params={
            "latitude": ",".join(str(lat) for lat, _ in batch),
            "longitude": ",".join(str(lon) for _, lon in batch),
            "hourly": "wind_speed_10m,wind_gusts_10m,rain,showers,snowfall",
            "wind_speed_unit": "mph",
            "precipitation_unit": "inch",
            "timeformat": "unixtime",
            "timezone": "auto",
            "past_days": 1,
            "forecast_days": days,
        },
    )
    places = data if isinstance(data, list) else [data]
    if len(places) != len(batch):
        raise UpstreamError("The weather service sent an incomplete reply.")
    return [_parse(place) for place in places]


def _parse(place):
    hourly = place["hourly"]
    # Open-Meteo splits liquid rain into large-scale "rain" and convective "showers".
    rain = [
        None if r is None and s is None else (r or 0.0) + (s or 0.0)
        for r, s in zip(hourly["rain"], hourly["showers"])
    ]
    return Forecast(
        timezone=place["timezone"],
        times=hourly["time"],
        wind=hourly["wind_speed_10m"],
        gusts=hourly["wind_gusts_10m"],
        rain=rain,
        snow=hourly["snowfall"],
    )

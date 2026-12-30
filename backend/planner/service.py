"""Plan a trip: routes -> checkpoints -> weather at each ETA -> risk -> ranking."""
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from math import ceil
from zoneinfo import ZoneInfo

from .corridor import corridor_radius, lattice
from .exceptions import PlanningError
from .geometry import simplify
from .ranking import explain, score_route
from .risk import assess, heat_scores
from .routing import find_routes
from .weather import MAX_FORECAST_DAYS, choose_step, fetch_forecasts, snap

HEATMAP_HOURS = 48
CHECKPOINT_BUDGET = 260  # distinct forecasts for checkpoints per plan
CORRIDOR_BUDGET = 160  # and for the heatmap
LINE_TOLERANCE_MI = 0.06
PAST_GRACE = timedelta(hours=1)


def checkpoint_miles(distance_mi, interval_mi):
    """0, interval, 2 x interval, ... and always the destination."""
    miles = [i * interval_mi for i in range(ceil(distance_mi / interval_mi))] or [0]
    # Drop a last stop that would sit right beside the destination.
    if len(miles) > 1 and distance_mi - miles[-1] < interval_mi * 0.1:
        miles.pop()
    return [*(float(m) for m in miles), distance_mi]


def stretches(miles):
    """The part of the route each checkpoint speaks for: halfway to each neighbour."""
    middles = [(a + b) / 2 for a, b in zip(miles, miles[1:])]
    return list(zip([0.0, *middles], [*middles, miles[-1]]))


def origin_zone(origin):
    cell = snap(origin, 0.1)
    return ZoneInfo(fetch_forecasts([cell], 1)[cell].timezone)


def resolve_departure(local_time, origin, now):
    """Read a wall-clock time in the origin's own time zone."""
    departure = local_time.replace(tzinfo=origin_zone(origin))
    if departure < now - PAST_GRACE:
        raise PlanningError("Departure is in the past. Choose a later time.")
    return departure


def forecast_days(end, now):
    """Days to request so every local calendar covers `end`."""
    days = (end.astimezone(UTC).date() - now.astimezone(UTC).date()).days + 3
    if days > MAX_FORECAST_DAYS:
        raise PlanningError(
            "Forecasts reach about 13 days ahead, and this trip runs past that. Choose an earlier departure."
        )
    return days


def plan_trip(origin, destination, departure, load_lb, interval_mi, now=None):
    now = now or datetime.now(UTC)
    start, end = (origin["lat"], origin["lon"]), (destination["lat"], destination["lon"])
    pool = ThreadPoolExecutor(1)
    try:
        routing = pool.submit(find_routes, start, end, load_lb)
        leave = resolve_departure(departure, start, now)
        # Check the slider's range now, so a far-off date fails without waiting for routes.
        forecast_days(leave + timedelta(hours=HEATMAP_HOURS), now)
        paths, engine = routing.result()
    finally:
        pool.shutdown(wait=False)

    longest = max(max(p.duration_s for p in paths), HEATMAP_HOURS * 3600)
    days = forecast_days(leave + timedelta(seconds=longest), now)

    stops = [_stops(path, interval_mi) for path in paths]
    points = [stop["point"] for route in stops for stop in route]
    step = choose_step(points, CHECKPOINT_BUDGET)
    radius = corridor_radius(max(p.distance_mi for p in paths))
    heat_points, heat_step = lattice(paths, radius, CORRIDOR_BUDGET)
    # Checkpoint forecasts join the heatmap, so its colors agree with the route's.
    heat_points = list(dict.fromkeys([*(snap(p, step) for p in points), *heat_points]))
    forecasts = fetch_forecasts(heat_points, days)

    leave_ts = leave.timestamp()
    routes = [
        _build_route(path, route_stops, forecasts, step, leave_ts, load_lb)
        for path, route_stops in zip(paths, stops)
    ]
    routes.sort(key=lambda r: r["score"].sort_key)
    scores = [route.pop("score") for route in routes]
    fastest = min(s.duration_s for s in scores)
    for rank, (route, score) in enumerate(zip(routes, scores), start=1):
        route.update(
            id="ABC"[rank - 1],
            rank=rank,
            travelable=score.travelable,
            miles_by_level=score.miles_by_level,
            average_risk=score.average_risk,
            delay_s=round(score.duration_s - fastest),
        )
    return {
        "origin": origin,
        "destination": destination,
        "departure": leave.isoformat(),
        "timezone": leave.tzname(),
        "load_lb": load_lb,
        "interval_mi": interval_mi,
        "routing_engine": engine,
        "weather_grid_mi": round(step * 69),
        "recommendation": {
            "route_id": "A" if scores[0].travelable else None,
            "reason": explain(scores[0], scores[1:]),
        },
        "routes": routes,
        "heatmap": _build_heatmap(heat_points, heat_step, radius, forecasts, leave_ts, load_lb),
    }


def _stops(path, interval_mi):
    miles = checkpoint_miles(path.distance_mi, interval_mi)
    result = []
    for mile, stretch in zip(miles, stretches(miles)):
        point, seconds = path.at_mile(mile)
        result.append({"mile": mile, "stretch": stretch, "point": point, "seconds": seconds})
    return result


def _build_route(path, stops, forecasts, step, leave_ts, load_lb):
    checkpoints, weighted = [], []
    for stop in stops:
        eta = leave_ts + stop["seconds"]
        forecast = forecasts[snap(stop["point"], step)]
        weather, gust = forecast.at(eta)
        result = assess(weather, load_lb)
        local = datetime.fromtimestamp(eta, ZoneInfo(forecast.timezone))
        weighted.append((stop["stretch"][1] - stop["stretch"][0], result.level))
        checkpoints.append(
            {
                "mile": round(stop["mile"], 1),
                "lat": round(stop["point"][0], 5),
                "lon": round(stop["point"][1], 5),
                "elapsed_s": round(stop["seconds"]),
                "eta": local.isoformat(timespec="minutes"),
                "timezone": local.tzname(),
                "wind_mph": round(weather.wind_mph, 1),
                "gust_mph": gust,
                "rain_in_hr": round(weather.rain_in_hr, 3),
                "snow_in_hr": round(weather.snow_in_hr, 2),
                "level": result.level,
                "cause": result.cause,
                "load_adjusted": result.load_adjusted and result.cause == "wind",
            }
        )
    return {
        "score": score_route(weighted, path.duration_s),
        "distance_mi": round(path.distance_mi, 1),
        "duration_s": round(path.duration_s),
        "worst_level": max(level for _, level in weighted),
        "checkpoints": checkpoints,
        "segments": _segments(path, stops, checkpoints),
    }


def _segments(path, stops, checkpoints):
    """Simplified line pieces, one per run of equal risk, with a time at each vertex."""
    runs = []
    for stop, checkpoint in zip(stops, checkpoints):
        start, end = stop["stretch"]
        if runs and runs[-1][2] == checkpoint["level"]:
            runs[-1][1] = end
        else:
            runs.append([start, end, checkpoint["level"]])
    segments = []
    for start, end, level in runs:
        points, seconds = path.slice(start, end)
        keep = simplify(points, LINE_TOLERANCE_MI)
        segments.append(
            {
                "level": level,
                "coordinates": [[round(points[i][1], 5), round(points[i][0], 5)] for i in keep],
                "seconds": [round(seconds[i]) for i in keep],
            }
        )
    return segments


def _build_heatmap(points, step, radius_mi, forecasts, leave_ts, load_lb):
    """Risk scores x100 for each layer, as [hour][point]."""
    layers = {"wind": [], "rain": [], "snow": []}
    for hour in range(HEATMAP_HOURS + 1):
        scores = [
            heat_scores(forecasts[p].at(leave_ts + hour * 3600)[0], load_lb) for p in points
        ]
        for layer, column in zip(layers.values(), zip(*scores)):
            layer.append([int(s * 100) for s in column])
    return {
        "hours": HEATMAP_HOURS,
        "radius_mi": radius_mi,
        "step_deg": step,
        "points": [[lon, lat] for lat, lon in points],
        "layers": layers,
    }

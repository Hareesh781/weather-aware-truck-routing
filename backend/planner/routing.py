"""Three distinct truck routes from public routing APIs.

Valhalla is preferred because it has a real truck profile. Its public server
refuses trips over 1,500 km, so long hauls (and Valhalla outages or trips where
it cannot find three routes) use OSRM.
All routes in one plan come from the same engine, so their times are comparable.

Routing APIs often return one or two alternatives. The rest are made by asking
the same engine for a route through a highway off to one side of the direct one.
"""
import time
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from math import ceil, cos, radians
from threading import Lock

from django.conf import settings

from .exceptions import PlanningError, UpstreamError
from .geometry import Path, decode_polyline, haversine, shared_fraction
from .http import UpstreamRejected, request_json

ROUTE_COUNT = 3
VALHALLA_MAX_MI = 1_500 / 1.609344
TRACTOR_TRAILER_LB = 35_000  # empty weight added to the load for the truck profile
LB_PER_TONNE = 2204.62

# Sideways distance of each detour, as a share of the direct distance.
# The first pair is requested together with the direct route, the others only if needed.
DETOUR_OFFSETS = ((0.14, -0.14), (0.24, -0.24), (0.35, -0.35))
MAX_SHARED = 0.8  # a new route may share at most this much road with another
MAX_SLOWDOWN = 1.6  # and take at most this many times as long as the fastest


class Valhalla:
    name = "Valhalla (truck profile)"

    def __init__(self, load_lb):
        # Rounded up, so small changes to the load can reuse a cached route.
        self.weight_t = ceil((load_lb + TRACTOR_TRAILER_LB) / LB_PER_TONNE)

    def routes(self, origin, destination, via=None, alternatives=0):
        stops = [self._stop(origin), self._stop(destination)]
        if via:
            stops.insert(1, {**self._stop(via), **_HIGHWAY_SNAP, "type": "through"})
        body = {
            "locations": stops,
            "costing": "truck",
            "costing_options": {"truck": {"weight": self.weight_t}},
            "units": "miles",
            "directions_type": "maneuvers",
        }
        if alternatives:
            body["alternates"] = alternatives
        data = request_json("POST", f"{settings.VALHALLA_URL}/route", service="routing", json=body)
        trips = [data["trip"], *(a["trip"] for a in data.get("alternates", []))]
        return [Path.from_steps(self._steps(trip)) for trip in trips]

    @staticmethod
    def _stop(point):
        return {"lat": point[0], "lon": point[1]}

    @staticmethod
    def _steps(trip):
        for leg in trip["legs"]:
            shape = decode_polyline(leg["shape"])
            for m in leg["maneuvers"]:
                yield shape[m["begin_shape_index"] : m["end_shape_index"] + 1], m["length"], m["time"]


class Osrm:
    name = "OSRM"

    def __init__(self, _load_lb):
        pass

    def routes(self, origin, destination, via=None, alternatives=0):
        stops = [origin, *([_snap_to_highway(via)] if via else []), destination]
        coords = ";".join(f"{lon:.5f},{lat:.5f}" for lat, lon in stops)
        data = request_json(
            "GET",
            f"{settings.OSRM_URL}/route/v1/driving/{coords}",
            service="routing",
            params={
                "alternatives": alternatives or "false",
                "steps": "true",
                "overview": "false",
                "geometries": "polyline6",
            },
        )
        return [Path.from_steps(self._steps(route)) for route in data["routes"]]

    @staticmethod
    def _steps(route):
        for leg in route["legs"]:
            for step in leg["steps"]:
                yield decode_polyline(step["geometry"]), step["distance"] / 1609.344, step["duration"]


# Look up to 100 km away: deserts and mountains can be far from any main highway.
_HIGHWAY_SNAP = {
    "radius": 20_000,
    "search_cutoff": 100_000,
    "search_filter": {"min_road_class": "trunk"},
}


def _snap_to_highway(point):
    """Move a detour point onto the nearest motorway or trunk road."""
    body = {"locations": [{"lat": point[0], "lon": point[1], **_HIGHWAY_SNAP}], "costing": "truck"}
    found = request_json("POST", f"{settings.VALHALLA_URL}/locate", service="routing", json=body)
    edges = found[0].get("edges") or []
    if not edges:
        raise UpstreamRejected("No highway near the detour point.")
    return edges[0]["correlated_lat"], edges[0]["correlated_lon"]


def detour_point(origin, destination, offset):
    """A point beside the middle of the trip, `offset` x the direct distance away."""
    lat, lon = (origin[0] + destination[0]) / 2, (origin[1] + destination[1]) / 2
    scale = cos(radians(lat))
    east, north = (destination[1] - origin[1]) * scale, destination[0] - origin[0]
    return lat + offset * east, lon - offset * north / scale


def has_spur(path, via, reach_mi=3.0):
    """True if the path drives out to the detour point and back on the same road."""
    turn = min(range(len(path.points)), key=lambda i: haversine(path.points[i], via))
    mile = path.miles[turn]
    if not reach_mi < mile < path.distance_mi - reach_mi:
        return False
    before, after = path.at_mile(mile - reach_mi)[0], path.at_mile(mile + reach_mi)[0]
    return haversine(before, after) < 0.25


def is_distinct(candidate, chosen, max_shared=MAX_SHARED, max_slowdown=MAX_SLOWDOWN):
    if candidate.duration_s > max_slowdown * min(p.duration_s for p in chosen):
        return False
    return all(shared_fraction(candidate, p) <= max_shared for p in chosen)


def _collect(engine, origin, destination):
    chosen, spare = [], []

    def consider(path):
        if len(chosen) < ROUTE_COUNT:
            (chosen if not chosen or is_distinct(path, chosen) else spare).append(path)

    def detour(offset):
        via = detour_point(origin, destination, offset)
        try:
            path = engine.routes(origin, destination, via=via)[0]
        except UpstreamError:
            return None  # one failed detour must not fail the plan
        return None if has_spur(path, via) else path

    pool = ThreadPoolExecutor(3)
    try:
        direct = pool.submit(engine.routes, origin, destination, alternatives=ROUTE_COUNT - 1)
        first, *later = DETOUR_OFFSETS
        pending = [pool.submit(detour, offset) for offset in first]
        for path in direct.result():
            consider(path)
        while len(chosen) < ROUTE_COUNT and pending:
            for path in [future.result() for future in pending]:
                if path:
                    consider(path)
            need_more = len(chosen) < ROUTE_COUNT and later
            pending = [pool.submit(detour, offset) for offset in later.pop(0)] if need_more else []
    finally:
        pool.shutdown(wait=False, cancel_futures=True)

    # Short or remote trips may have no truly separate roads: relax, never duplicate.
    for path in sorted(spare, key=lambda p: p.duration_s):
        if len(chosen) < ROUTE_COUNT and is_distinct(path, chosen, max_shared=0.95, max_slowdown=2.5):
            chosen.append(path)
    return sorted(chosen, key=lambda p: p.duration_s)


def compute_routes(origin, destination, load_lb):
    """Up to three distinct Paths, fastest first, and the engine's name.

    An engine that finds fewer than three hands over to the next one; the fuller
    answer wins. Near Valhalla's limit its detours would be refused, so skip it.
    """
    near_limit = haversine(origin, destination) > VALHALLA_MAX_MI * 0.75
    best, name, error = [], "", None
    for engine in [Osrm] if near_limit else [Valhalla, Osrm]:
        try:
            paths = _collect(engine(load_lb), origin, destination)
        except UpstreamError as exc:
            error = exc
            continue
        if len(paths) > len(best):
            best, name = paths, engine.name
        if len(best) == ROUTE_COUNT:
            break
    if best:
        return best, name
    if isinstance(error, UpstreamRejected):
        raise PlanningError("No drivable route was found between these places.") from error
    raise error


class _SharedResults:
    """A small cache where a second caller waits for the first instead of repeating it."""

    def __init__(self, size, seconds):
        self.size, self.seconds = size, seconds
        self.entries, self.lock = OrderedDict(), Lock()

    def get(self, key, compute):
        with self.lock:
            expires, future = self.entries.get(key, (0, None))
            owner = expires < time.monotonic()
            if owner:
                future = Future()
                self.entries[key] = (time.monotonic() + self.seconds, future)
                while len(self.entries) > self.size:
                    self.entries.popitem(last=False)
        if owner:
            try:
                future.set_result(compute())
            except Exception as exc:  # passed on to every waiting caller
                with self.lock:
                    self.entries.pop(key, None)  # never remember a failure
                future.set_exception(exc)
        return future.result()


_results = _SharedResults(size=24, seconds=3600)


def find_routes(origin, destination, load_lb):
    """`compute_routes`, reused when only the date or checkpoint spacing changes."""
    key = origin, destination, Valhalla(load_lb).weight_t
    return _results.get(key, lambda: compute_routes(origin, destination, load_lb))

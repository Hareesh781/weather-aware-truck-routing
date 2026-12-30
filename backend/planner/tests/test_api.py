"""End-to-end planning with the outside services replaced by fakes."""
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase

from planner import routing, weather
from planner.exceptions import UpstreamError
from planner.risk import Risk
from planner.weather import Forecast

from .test_geometry import straight

HOUR = 3600
ORIGIN = {"label": "West", "lat": 40.0, "lon": -100.0}
DESTINATION = {"label": "East", "lat": 40.0, "lon": -99.0}


def forecast(wind=5.0, rain=0.0, snow=0.0, hours=24 * 10):
    start = int(datetime.now(UTC).timestamp()) // HOUR * HOUR - 24 * HOUR
    pick = lambda v: [v(i - 24) if callable(v) else v for i in range(hours)]
    return Forecast(
        "America/Chicago", [start + i * HOUR for i in range(hours)],
        pick(wind), pick(wind), pick(rain), pick(snow),
    )


class ForecastTests(SimpleTestCase):
    def test_wind_is_interpolated_and_rain_uses_the_hour_in_progress(self):
        f = Forecast("UTC", [0, HOUR, 2 * HOUR], [10, 20, 30], [0, 0, 0], [0.1, 0.2, 0.3], [0, 1, 2])
        now, _gust = f.at(HOUR + HOUR // 3)
        self.assertAlmostEqual(now.wind_mph, 23.33, places=2)
        self.assertEqual((now.rain_in_hr, now.snow_in_hr), (0.3, 2))
        self.assertEqual(f.at(HOUR)[0].rain_in_hr, 0.2)

    def test_missing_data_is_an_error_not_clear_weather(self):
        f = Forecast("UTC", [0, HOUR], [10, None], [0, 0], [0, 0], [0, 0])
        with self.assertRaises(UpstreamError):
            f.at(100)
        with self.assertRaises(UpstreamError):
            f.at(5 * HOUR)

    def test_rain_and_showers_are_added(self):
        place = {"timezone": "UTC", "hourly": {
            "time": [0], "wind_speed_10m": [1], "wind_gusts_10m": [1],
            "rain": [0.2], "showers": [0.1], "snowfall": [0]}}
        self.assertAlmostEqual(weather._parse(place).rain[0], 0.3)


class RoutingTests(SimpleTestCase):
    def test_detours_fill_missing_alternatives(self):
        class Engine:
            def routes(self, origin, destination, via=None, alternatives=0):
                return [straight(via[0], hours=1.2) if via else straight(40)]

        paths = routing._collect(Engine(), (40, -100), (40, -99))
        self.assertEqual(len(paths), 3)
        self.assertEqual(len({p.points[50][0] for p in paths}), 3)

    def test_early_request_and_plan_share_one_calculation(self):
        shared, calls = routing._SharedResults(size=2, seconds=60), []

        def slow():
            calls.append(1)
            time.sleep(0.05)
            return "routes"

        with ThreadPoolExecutor(3) as pool:
            results = list(pool.map(lambda _: shared.get("trip", slow), range(3)))
        self.assertEqual((results, len(calls)), (["routes"] * 3, 1))

    def test_failures_are_not_cached(self):
        shared = routing._SharedResults(size=2, seconds=60)
        with (
            self.assertRaises(UpstreamError),
            patch("planner.routing.compute_routes", side_effect=UpstreamError("down")),
        ):
            shared.get("trip", lambda: routing.compute_routes(None, None, 0))
        self.assertEqual(shared.get("trip", lambda: "ok"), "ok")

    def test_next_engine_is_used_when_the_first_finds_too_few(self):
        two, three = [straight(40), straight(41)], [straight(40), straight(41), straight(42)]
        with patch("planner.routing._collect", side_effect=[two, three]):
            paths, engine = routing.compute_routes((40, -100), (40, -99), 0)
        self.assertEqual((len(paths), engine), (3, "OSRM"))
        with patch("planner.routing._collect", side_effect=[two, UpstreamError("down")]):
            paths, _engine = routing.compute_routes((40, -100), (40, -99), 0)
        self.assertEqual(len(paths), 2)

    def test_spur_is_detected(self):
        out = [(40 + i * 0.01, -99.5) for i in range(21)]
        spur = routing.Path.from_steps(
            [([(40, -100), (40, -99.5)], 26, 1800), (out, 14, 900), (out[::-1], 14, 900),
             ([(40, -99.5), (40, -99)], 26, 1800)]
        )
        self.assertTrue(routing.has_spur(spur, out[-1]))
        self.assertFalse(routing.has_spur(straight(40), (40, -99.5)))


class PlanApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()

    def plan(self, by_lat, **overrides):
        """Three parallel routes at lat 40, 41 and 42; `by_lat` picks each forecast."""
        local = datetime.now(UTC) + timedelta(hours=1) - timedelta(hours=5)
        body = {
            "origin": ORIGIN, "destination": DESTINATION, "load_lb": 20_000, "interval_mi": 10,
            "departure": local.replace(tzinfo=None).isoformat(timespec="minutes"), **overrides,
        }
        paths = [straight(40, hours=1), straight(41, hours=2), straight(42, hours=3)]
        with (
            patch("planner.service.find_routes", return_value=(paths, "fake")),
            patch("planner.service.fetch_forecasts",
                  side_effect=lambda cells, days: {c: by_lat(round(c[0])) for c in cells}),
        ):
            return self.client.post("/api/plan", body, content_type="application/json")

    def test_safer_route_beats_faster_route(self):
        data = self.plan(lambda lat: forecast(wind=40 if lat == 40 else 5)).json()
        self.assertEqual(data["recommendation"]["route_id"], "A")
        self.assertEqual([r["duration_s"] for r in data["routes"]], [7200, 10800, 3600])
        self.assertEqual(data["routes"][2]["worst_level"], Risk.HIGH)

    def test_heavier_load_turns_severe_into_no_travel(self):
        def windy(_lat):
            return forecast(wind=50)

        light, heavy = self.plan(windy).json(), self.plan(windy, load_lb=30_001).json()
        self.assertEqual(light["recommendation"]["route_id"], "A")
        self.assertIsNone(heavy["recommendation"]["route_id"])
        self.assertTrue(heavy["routes"][0]["checkpoints"][0]["load_adjusted"])

    def test_weather_is_read_at_the_arrival_time(self):
        # Wind rises 5 mph every hour, so later checkpoints must see stronger wind.
        data = self.plan(lambda _lat: forecast(wind=lambda i: max(0, 10 + 5 * i))).json()
        slow = next(r for r in data["routes"] if r["duration_s"] == 3 * HOUR)
        winds = [c["wind_mph"] for c in slow["checkpoints"]]
        self.assertAlmostEqual(winds[-1] - winds[0], 15, delta=0.2)

    def test_heatmap_has_every_hour_and_point(self):
        heat = self.plan(lambda _lat: forecast()).json()["heatmap"]
        for layer in heat["layers"].values():
            self.assertEqual(len(layer), 49)
            self.assertTrue(all(len(row) == len(heat["points"]) for row in layer))

    def test_segments_join_up(self):
        for route in self.plan(lambda lat: forecast(wind=30)).json()["routes"]:
            ends = [(s["coordinates"][0], s["coordinates"][-1]) for s in route["segments"]]
            for (_, end), (start, _) in zip(ends, ends[1:]):
                self.assertEqual(end, start)

    def test_bad_input_gets_a_clear_message(self):
        cases = [
            ({"load_lb": -1}, 400, "negative"),
            ({"load_lb": 90_000}, 400, "80,000"),
            ({"interval_mi": 30}, 400, "valid choice"),
            ({"departure": "soon"}, 400, "departure"),
            ({"destination": ORIGIN}, 400, "1 mile apart"),
            ({"departure": "2020-01-01T08:00"}, 422, "past"),
            ({"departure": "2099-01-01T08:00"}, 422, "13 days"),
        ]
        for change, status, words in cases:
            with self.subTest(change=change):
                response = self.plan(lambda _lat: forecast(), **change)
                self.assertEqual(response.status_code, status)
                self.assertIn(words, response.json()["error"])

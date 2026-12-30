from django.test import SimpleTestCase

from planner.geometry import Path, decode_polyline, haversine, shared_fraction, simplify
from planner.service import checkpoint_miles, stretches


def straight(lat, start=-100.0, end=-99.0, n=101, hours=1.0):
    points = [(lat, start + (end - start) * i / (n - 1)) for i in range(n)]
    return Path.from_steps([(points, haversine(points[0], points[-1]), hours * 3600)])


class GeometryTests(SimpleTestCase):
    def test_haversine(self):
        self.assertAlmostEqual(haversine((40.7128, -74.006), (34.0522, -118.2437)), 2445, delta=5)

    def test_decode_polyline(self):
        self.assertEqual(
            decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5),
            [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)],
        )

    def test_eta_follows_the_speed_of_each_step(self):
        path = Path.from_steps(
            [([(40, -100), (40, -99)], 50, 3600), ([(40, -99), (40, -98)], 50, 7200)]
        )
        self.assertAlmostEqual(path.at_mile(25)[1], 1800)
        self.assertAlmostEqual(path.at_mile(75)[1], 3600 + 3600)
        self.assertEqual(path.duration_s, 10800)

    def test_slice_has_exact_ends(self):
        path = straight(40)
        points, seconds = path.slice(10, 20)
        self.assertAlmostEqual(haversine(points[0], points[-1]), 10, delta=0.05)
        self.assertEqual(seconds, sorted(seconds))

    def test_simplify_keeps_corners(self):
        points = [(40, -100), (40, -99.5), (40, -99), (40.5, -99), (41, -99)]
        self.assertEqual(simplify(points, 0.1), [0, 2, 4])

    def test_shared_fraction(self):
        self.assertEqual(shared_fraction(straight(40), straight(40)), 1)
        self.assertEqual(shared_fraction(straight(40), straight(41)), 0)


class CheckpointTests(SimpleTestCase):
    def test_every_interval_plus_the_destination(self):
        self.assertEqual(checkpoint_miles(60, 25), [0, 25, 50, 60])
        self.assertEqual(checkpoint_miles(50, 25), [0, 25, 50])
        self.assertEqual(checkpoint_miles(51, 25), [0, 25, 51])
        self.assertEqual(checkpoint_miles(6, 10), [0, 6])

    def test_stretches_cover_the_route_once(self):
        parts = stretches([0, 25, 50, 60])
        self.assertEqual(parts, [(0, 12.5), (12.5, 37.5), (37.5, 55), (55, 60)])

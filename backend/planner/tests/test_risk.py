from django.test import SimpleTestCase

from planner.risk import Risk, Weather, assess, heat_scores, rain_risk, snow_risk, wind_risk

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Risk


class ThresholdTests(SimpleTestCase):
    def check(self, classify, cases):
        for value, expected in cases:
            with self.subTest(value=value):
                self.assertEqual(classify(value), expected)

    def test_wind(self):
        self.check(
            lambda mph: wind_risk(mph, load_lb=0),
            [(0, LOW), (24.9, LOW), (25, MODERATE), (34.9, MODERATE), (35, HIGH), (44.9, HIGH),
             (45, SEVERE), (54.9, SEVERE), (55, NO_TRAVEL), (90, NO_TRAVEL)],
        )

    def test_rain(self):
        self.check(
            rain_risk,
            [(0, LOW), (0.099, LOW), (0.10, MODERATE), (0.249, MODERATE), (0.25, HIGH), (0.499, HIGH),
             (0.50, SEVERE), (1.00, SEVERE), (1.01, NO_TRAVEL)],
        )

    def test_snow(self):
        self.check(
            snow_risk,
            [(0, LOW), (0.49, LOW), (0.5, MODERATE), (0.99, MODERATE), (1.0, HIGH), (1.99, HIGH),
             (2.0, SEVERE), (3.0, SEVERE), (3.01, NO_TRAVEL)],
        )


class LoadRuleTests(SimpleTestCase):
    def test_load_rules(self):
        cases = [
            # mph, load, expected: "more than" means the limit itself is not affected
            (55, 0, NO_TRAVEL),
            (45, 30_000, SEVERE),
            (45, 30_001, NO_TRAVEL),
            (54.9, 30_001, NO_TRAVEL),
            (44.9, 30_001, HIGH),
            (35, 40_000, HIGH),
            (35, 40_001, SEVERE),
            (44.9, 40_001, SEVERE),
            (34.9, 80_000, MODERATE),
        ]
        for mph, load, expected in cases:
            with self.subTest(mph=mph, load=load):
                self.assertEqual(wind_risk(mph, load), expected)

    def test_load_does_not_change_rain_or_snow(self):
        result = assess(Weather(10, 0.3, 1.5), load_lb=80_000)
        self.assertEqual((result.level, result.rain, result.snow), (HIGH, HIGH, HIGH))
        self.assertFalse(result.load_adjusted)


class AssessTests(SimpleTestCase):
    def test_worst_condition_wins(self):
        result = assess(Weather(26, 0.0, 2.5), load_lb=0)
        self.assertEqual((result.level, result.cause), (SEVERE, "snow"))

    def test_low_has_no_cause(self):
        self.assertIsNone(assess(Weather(5, 0, 0), 45_000).cause)

    def test_load_adjustment_is_reported(self):
        self.assertTrue(assess(Weather(40, 0, 0), 45_000).load_adjusted)


class HeatScoreTests(SimpleTestCase):
    def test_floor_of_score_always_matches_the_level(self):
        for load in (0, 35_000, 45_000):
            for i in range(700):
                weather = Weather(i / 10, i / 500, i / 150)
                result = assess(weather, load)
                floors = [int(s) for s in heat_scores(weather, load)]
                self.assertEqual(floors, [result.wind, result.rain, result.snow], (weather, load))

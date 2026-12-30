from django.test import SimpleTestCase

from planner.ranking import explain, score_route
from planner.risk import Risk

LOW, MODERATE, HIGH, SEVERE, NO_TRAVEL = Risk


def route(hours, **miles):
    return score_route([(m, Risk[name.upper()]) for name, m in miles.items()], hours * 3600)


class RankingTests(SimpleTestCase):
    def assertPrefers(self, better, worse):
        self.assertLess(better.sort_key, worse.sort_key)

    def test_order_of_preference(self):
        # Each winner is worse on every later criterion.
        self.assertPrefers(route(9, severe=300), route(5, low=299, no_travel=1))
        self.assertPrefers(route(9, high=300), route(5, low=299, severe=1))
        self.assertPrefers(route(9, moderate=300), route(5, low=299, high=1))
        self.assertPrefers(route(9, low=300), route(5, low=200, moderate=100))
        self.assertPrefers(route(5, low=300), route(9, low=300))

    def test_average_risk_is_weighted_by_miles(self):
        self.assertEqual(route(1, low=75, severe=25).average_risk, 0.75)

    def test_tiny_hazard_is_not_rounded_away(self):
        self.assertFalse(route(1, low=100, no_travel=0.01).travelable)

    def test_explanations_name_the_deciding_rule(self):
        clear = route(5, low=300)
        self.assertIn("5 mi, against 20 mi", explain(route(5, severe=5), [route(4, severe=20)]))
        self.assertIn("fewest High", explain(clear, [route(4, low=290, high=10)]))
        self.assertIn("average risk", explain(clear, [route(4, moderate=300)]))
        self.assertIn("60 min faster", explain(clear, [route(6, low=300)]))
        self.assertIn("only route that avoids", explain(clear, [route(4, no_travel=300)]))
        self.assertIn("Do not depart", explain(route(4, no_travel=1), [route(4, no_travel=9)]))

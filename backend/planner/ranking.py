"""Turn checkpoint risks into route totals, and put routes in order."""
from dataclasses import dataclass

from .risk import Risk


@dataclass(frozen=True)
class RouteScore:
    miles_by_level: tuple  # indexed by Risk
    average_risk: float  # mile-weighted, 0 (all Low) to 4 (all No Travel)
    duration_s: float

    @property
    def travelable(self):
        return self.miles_by_level[Risk.NO_TRAVEL] == 0

    @property
    def sort_key(self):
        """The brief's order: Severe miles, High miles, average risk, time.

        No Travel miles come first because a route with any cannot be driven.
        """
        miles = self.miles_by_level
        return (
            miles[Risk.NO_TRAVEL],
            miles[Risk.SEVERE],
            miles[Risk.HIGH],
            self.average_risk,
            self.duration_s,
        )


def score_route(stretches, duration_s):
    """`stretches` is an iterable of (miles, Risk)."""
    totals = [0.0] * len(Risk)
    for miles, level in stretches:
        totals[level] += miles
    distance = sum(totals)
    average = sum(level * miles for level, miles in enumerate(totals)) / distance if distance else 0.0
    # Rounding stops float noise from deciding a tie. A real hazard never rounds to 0.
    rounded = tuple(max(round(m, 1), 0.1) if m > 0 else 0.0 for m in totals)
    return RouteScore(rounded, round(average, 2), duration_s)


def explain(best, others):
    """One sentence on why `best` ranks first among RouteScores."""
    if not best.travelable:
        return (
            "Every route crosses No Travel conditions at the expected arrival times. "
            "Do not depart as planned; try another departure time."
        )
    if not others:
        return "This is the only route available."
    runner_up = min(others, key=lambda s: s.sort_key)
    if not runner_up.travelable:
        return "It is the only route that avoids No Travel conditions."
    for level, name in ((Risk.SEVERE, "Severe"), (Risk.HIGH, "High")):
        mine, theirs = best.miles_by_level[level], runner_up.miles_by_level[level]
        if mine != theirs:
            return f"It has the fewest {name} miles: {mine:g} mi, against {theirs:g} mi on the next best route."
    if best.average_risk != runner_up.average_risk:
        return (
            f"Severe and High miles are tied, and it has the lowest average risk: "
            f"{best.average_risk:.2f}, against {runner_up.average_risk:.2f} on the next best route."
        )
    minutes = round((runner_up.duration_s - best.duration_s) / 60)
    lead = "Weather risk is tied with the next best route"
    return f"{lead}, and it is {minutes} min faster." if minutes else f"{lead}, and travel times match."

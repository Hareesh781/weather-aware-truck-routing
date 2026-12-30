"""Weather risk rules from the assessment brief. Pure functions, no I/O.

Bands are half-open (25-34 mph means 25 <= wind < 35) so fractional forecasts
never fall between two bands. Rain and snow become No Travel strictly *above*
their last limit, as the brief writes ">1.00" and ">3.0".
"""
from dataclasses import dataclass
from enum import IntEnum


class Risk(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4


# Lower limits of Moderate, High, Severe and No Travel.
WIND_LIMITS = (25.0, 35.0, 45.0, 55.0)  # mph
RAIN_LIMITS = (0.10, 0.25, 0.50, 1.00)  # in/hr
SNOW_LIMITS = (0.5, 1.0, 2.0, 3.0)  # in/hr

NO_TRAVEL_LOAD_LB = 30_000  # above this, 45-54 mph wind is No Travel
SEVERE_LOAD_LB = 40_000  # above this, 35-44 mph wind is Severe


@dataclass(frozen=True)
class Weather:
    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float


@dataclass(frozen=True)
class Assessment:
    level: Risk
    wind: Risk
    rain: Risk
    snow: Risk
    load_adjusted: bool

    @property
    def cause(self):
        """The condition that sets the level, or None when everything is Low."""
        if self.level is Risk.LOW:
            return None
        return next(name for name in ("wind", "rain", "snow") if getattr(self, name) == self.level)


def _classify(value, limits, last_inclusive):
    moderate, high, severe, no_travel = limits
    if value > no_travel or (last_inclusive and value == no_travel):
        return Risk.NO_TRAVEL
    if value >= severe:
        return Risk.SEVERE
    if value >= high:
        return Risk.HIGH
    if value >= moderate:
        return Risk.MODERATE
    return Risk.LOW


def base_wind_risk(mph):
    return _classify(mph, WIND_LIMITS, last_inclusive=True)


def wind_risk(mph, load_lb):
    """Wind risk after the load rules."""
    base = base_wind_risk(mph)
    if base is Risk.SEVERE and load_lb > NO_TRAVEL_LOAD_LB:
        return Risk.NO_TRAVEL
    if base is Risk.HIGH and load_lb > SEVERE_LOAD_LB:
        return Risk.SEVERE
    return base


def rain_risk(in_hr):
    return _classify(in_hr, RAIN_LIMITS, last_inclusive=False)


def snow_risk(in_hr):
    return _classify(in_hr, SNOW_LIMITS, last_inclusive=False)


def assess(weather, load_lb):
    """The worst single condition decides the level."""
    wind = wind_risk(weather.wind_mph, load_lb)
    rain = rain_risk(weather.rain_in_hr)
    snow = snow_risk(weather.snow_in_hr)
    return Assessment(
        level=max(wind, rain, snow),
        wind=wind,
        rain=rain,
        snow=snow,
        load_adjusted=wind != base_wind_risk(weather.wind_mph),
    )


def _score(value, level, base, limits):
    """Level plus progress through its band: 1.5 is halfway through Moderate."""
    if base is Risk.NO_TRAVEL:
        return float(Risk.NO_TRAVEL)
    low = 0.0 if base is Risk.LOW else limits[base - 1]
    progress = (value - low) / (limits[base] - low)
    return min(level + max(progress, 0.0), level + 0.99, float(Risk.NO_TRAVEL))


def heat_scores(weather, load_lb):
    """Continuous (wind, rain, snow) scores for the heatmap; floor(score) is the level."""
    w, r, s = weather.wind_mph, weather.rain_in_hr, weather.snow_in_hr
    rain, snow = rain_risk(r), snow_risk(s)
    return (
        _score(w, wind_risk(w, load_lb), base_wind_risk(w), WIND_LIMITS),
        _score(r, rain, rain, RAIN_LIMITS),
        _score(s, snow, snow, SNOW_LIMITS),
    )

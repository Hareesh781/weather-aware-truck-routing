"""Points for the heatmap: a lattice of places near any of the routes."""
from math import cos, floor, radians

from .geometry import MILES_PER_DEGREE

LATTICE_STEPS = (0.05, 0.1, 0.15, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 3.0)
MIN_RADIUS_MI = 12.0


def corridor_radius(distance_mi):
    """Wider for longer trips, so the band stays readable when zoomed out."""
    return min(max(distance_mi * 0.05, MIN_RADIUS_MI), 60.0)


def lattice(paths, radius_mi, budget):
    """(points, step_deg): the finest lattice within `radius_mi` that fits `budget`."""
    spacing = radius_mi / 3
    samples = [
        path.at_mile(i * spacing)[0]
        for path in paths
        for i in range(int(path.distance_mi / spacing) + 1)
    ]
    for step in LATTICE_STEPS:
        points = _near(samples, step, radius_mi, stop_above=budget)
        if len(points) <= budget:
            break
    return sorted(points), step


def _near(samples, step, radius_mi, stop_above):
    points = set()
    for lat, lon in samples:
        if len(points) > stop_above:
            break  # already too many: this step will be rejected
        lat_reach = radius_mi / MILES_PER_DEGREE
        lon_scale = MILES_PER_DEGREE * cos(radians(lat))
        lon_reach = radius_mi / lon_scale
        for r in range(floor((lat - lat_reach) / step), floor((lat + lat_reach) / step) + 2):
            for c in range(floor((lon - lon_reach) / step), floor((lon + lon_reach) / step) + 2):
                dy = (r * step - lat) * MILES_PER_DEGREE
                dx = (c * step - lon) * lon_scale
                if dx * dx + dy * dy <= radius_mi * radius_mi:
                    points.add((round(r * step, 3), round(c * step, 3)))
    return points

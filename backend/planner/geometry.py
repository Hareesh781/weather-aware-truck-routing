"""Geometry helpers. Points are (lat, lon) tuples in degrees; distances are miles."""
from bisect import bisect_left
from dataclasses import dataclass
from math import asin, cos, hypot, radians, sin, sqrt

EARTH_RADIUS_MI = 3958.8
MILES_PER_DEGREE = 69.0
MIN_VERTEX_GAP_MI = 0.02  # finer detail than this is dropped when a path is built


def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(radians, (*a, *b))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    return 2 * EARTH_RADIUS_MI * asin(min(1.0, sqrt(h)))


def decode_polyline(encoded, precision=6):
    points, index, lat, lon, factor = [], 0, 0, 0, 10**precision
    while index < len(encoded):
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        points.append((lat / factor, lon / factor))
    return points


@dataclass(frozen=True)
class Path:
    """A driven line: each point carries miles and seconds since the start."""

    points: list
    miles: list
    seconds: list

    @property
    def distance_mi(self):
        return self.miles[-1]

    @property
    def duration_s(self):
        return self.seconds[-1]

    @classmethod
    def from_steps(cls, steps):
        """Join (points, miles, seconds) steps, spreading time evenly along each step."""
        points, miles, seconds = [], [], []
        for step_points, step_miles, step_seconds in steps:
            if not points:
                points, miles, seconds = [step_points[0]], [0.0], [0.0]
            start_mi, start_s = miles[-1], seconds[-1]
            lengths = [haversine(a, b) for a, b in zip(step_points, step_points[1:])]
            total = sum(lengths)
            if not total:
                seconds[-1] += step_seconds
                continue
            travelled = kept = 0.0
            for i, (point, length) in enumerate(zip(step_points[1:], lengths), start=1):
                travelled += length
                if travelled - kept < MIN_VERTEX_GAP_MI and i < len(lengths):
                    continue
                kept = travelled
                points.append(point)
                miles.append(start_mi + step_miles * travelled / total)
                seconds.append(start_s + step_seconds * travelled / total)
        return cls(points, miles, seconds)

    def at_mile(self, mile):
        """(point, seconds) at a distance along the path."""
        i = min(max(bisect_left(self.miles, mile), 1), len(self.miles) - 1)
        span = self.miles[i] - self.miles[i - 1]
        t = min(max((mile - self.miles[i - 1]) / span, 0.0), 1.0) if span else 0.0
        (lat1, lon1), (lat2, lon2) = self.points[i - 1], self.points[i]
        point = (lat1 + (lat2 - lat1) * t, lon1 + (lon2 - lon1) * t)
        return point, self.seconds[i - 1] + (self.seconds[i] - self.seconds[i - 1]) * t

    def slice(self, start_mi, end_mi):
        """(points, seconds) between two mileages, with exact end points."""
        first, first_s = self.at_mile(start_mi)
        last, last_s = self.at_mile(end_mi)
        lo = bisect_left(self.miles, start_mi)
        hi = bisect_left(self.miles, end_mi)
        inner = [i for i in range(lo, hi) if start_mi < self.miles[i] < end_mi]
        return (
            [first, *(self.points[i] for i in inner), last],
            [first_s, *(self.seconds[i] for i in inner), last_s],
        )


def simplify(points, tolerance_mi):
    """Douglas-Peucker. Returns the indexes to keep, always including both ends."""
    if len(points) < 3:
        return list(range(len(points)))
    scale = cos(radians(points[len(points) // 2][0]))
    xy = [(lon * scale * MILES_PER_DEGREE, lat * MILES_PER_DEGREE) for lat, lon in points]
    keep = {0, len(points) - 1}
    stack = [(0, len(points) - 1)]
    while stack:
        a, b = stack.pop()
        (ax, ay), (bx, by) = xy[a], xy[b]
        dx, dy = bx - ax, by - ay
        length_sq = dx * dx + dy * dy
        worst, worst_i = tolerance_mi, None
        for i in range(a + 1, b):
            px, py = xy[i][0] - ax, xy[i][1] - ay
            t = min(max((px * dx + py * dy) / length_sq, 0.0), 1.0) if length_sq else 0.0
            distance = hypot(px - t * dx, py - t * dy)
            if distance > worst:
                worst, worst_i = distance, i
        if worst_i is not None:
            keep.add(worst_i)
            stack += [(a, worst_i), (worst_i, b)]
    return sorted(keep)


def _cell(point, size):
    return int(point[0] // size), int(point[1] // size)


def shared_fraction(path, other, cell_deg=0.02):
    """Share of `path`'s miles that run within about a mile of `other`."""
    near = set()
    for mile in _steps(other.distance_mi, 0.5):
        r, c = _cell(other.at_mile(mile)[0], cell_deg)
        near.update((r + i, c + j) for i in (-1, 0, 1) for j in (-1, 0, 1))
    samples = [path.at_mile(mile)[0] for mile in _steps(path.distance_mi, 1.0)]
    return sum(_cell(p, cell_deg) in near for p in samples) / len(samples)


def _steps(total, step):
    return [i * step for i in range(int(total / step) + 1)]

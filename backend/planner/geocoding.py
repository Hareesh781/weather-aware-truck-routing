"""Place search through Photon (OpenStreetMap data, built for type-ahead use)."""
from django.conf import settings
from django.core.cache import cache

from .http import request_json

COUNTRIES = {"US", "CA", "MX"}
NORTH_AMERICA = "-168,14,-52,72"
CACHE_SECONDS = 24 * 3600


def search(query, limit=5):
    key = "geo:" + query.lower().encode("utf-8").hex()[:220]
    if (hit := cache.get(key)) is not None:
        return hit
    data = request_json(
        "GET",
        f"{settings.PHOTON_URL}/api/",
        service="place search",
        timeout=8,
        params={"q": query, "limit": 15, "lang": "en", "bbox": NORTH_AMERICA, "lat": 39, "lon": -97, "zoom": 4},
    )
    places, seen = [], set()
    for feature in data.get("features", []):
        info = feature["properties"]
        label = _label(info)
        if info.get("countrycode") not in COUNTRIES or label in seen:
            continue
        seen.add(label)
        lon, lat = feature["geometry"]["coordinates"]
        places.append({"label": label, "lat": lat, "lon": lon})
    cache.set(key, places[:limit], CACHE_SECONDS)
    return places[:limit]


def _label(info):
    street = " ".join(filter(None, (info.get("housenumber"), info.get("street"))))
    region = info.get("state")
    country = None if info.get("countrycode") == "US" else info.get("country")
    parts = [info.get("name"), street, info.get("city"), region, country]
    return ", ".join(dict.fromkeys(p for p in parts if p))

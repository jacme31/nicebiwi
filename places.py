"""Reverse geocoding helpers: Nominatim (commune / hamlet) + Overpass (pass / peak)."""
from __future__ import annotations

import math
import threading
import time
from typing import Any

import requests

import places_local

USER_AGENT = "biwipy-proto/1.0 (climb place lookup)"
NOMINATIM_URL = "https://nominatim.openstreetmap.org/reverse"
OVERPASS_URLS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)
OVERPASS_RETRY_AFTER_S = 300  # after a full failure, skip Overpass for a while to avoid slow retries
OVERPASS_RADIUS_M = 1500
OVERPASS_PEAK_RADIUS_M = 250  # peaks are rarely reachable by bike: only keep those right at the summit
TIMEOUT_S = 10
NOMINATIM_MIN_INTERVAL_S = 1.1  # Nominatim usage policy: max 1 request/second

_local_dir: str | None = None
_cache: dict[tuple[float, float], str] = {}
_lock = threading.Lock()
_last_nominatim_call = 0.0
_overpass_disabled_until = 0.0


def _distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    dx = math.radians(lon2 - lon1) * math.cos(math.radians((lat1 + lat2) / 2.0))
    dy = math.radians(lat2 - lat1)
    return 6371000.0 * math.hypot(dx, dy)


def _nominatim_place(lat: float, lon: float) -> str:
    global _last_nominatim_call
    wait = NOMINATIM_MIN_INTERVAL_S - (time.monotonic() - _last_nominatim_call)
    if wait > 0:
        time.sleep(wait)
    try:
        response = requests.get(
            NOMINATIM_URL,
            params={"format": "jsonv2", "lat": lat, "lon": lon, "zoom": 14, "addressdetails": 1},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_S,
        )
        response.raise_for_status()
        address = response.json().get("address", {})
    finally:
        _last_nominatim_call = time.monotonic()
    for key in ("hamlet", "village", "town", "city", "municipality", "suburb", "locality"):
        if address.get(key):
            return str(address[key])
    return ""


def _overpass_feature(lat: float, lon: float) -> str:
    query = (
        f"[out:json][timeout:{TIMEOUT_S}];("
        f'nwr["mountain_pass"="yes"]["name"](around:{OVERPASS_RADIUS_M},{lat},{lon});'
        f'nwr["natural"="saddle"]["name"](around:{OVERPASS_RADIUS_M},{lat},{lon});'
        f'nwr["natural"="peak"]["name"](around:{OVERPASS_PEAK_RADIUS_M},{lat},{lon});'
        ");out center tags;"
    )
    global _overpass_disabled_until
    if time.monotonic() < _overpass_disabled_until:
        return ""
    payload: dict[str, Any] | None = None
    for url in OVERPASS_URLS:
        try:
            response = requests.post(url, data={"data": query}, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_S)
            response.raise_for_status()
            payload = response.json()
            break
        except Exception:
            continue
    if payload is None:
        _overpass_disabled_until = time.monotonic() + OVERPASS_RETRY_AFTER_S
        return ""
    best: tuple[int, float, str] | None = None
    for element in payload.get("elements", []):
        tags = element.get("tags", {})
        name = tags.get("name")
        center = element.get("center") or element
        e_lat, e_lon = center.get("lat"), center.get("lon")
        if not name or e_lat is None or e_lon is None:
            continue
        # passes first, then peaks; closest wins within the same kind
        kind_rank = 0 if (tags.get("mountain_pass") == "yes" or tags.get("natural") == "saddle") else 1
        candidate = (kind_rank, _distance_m(lat, lon, float(e_lat), float(e_lon)), str(name))
        if best is None or candidate[:2] < best[:2]:
            best = candidate
    return best[2] if best else ""


def set_local_dir(path: str | None) -> None:
    """Directory of the offline places database; when it holds data, no network call is made."""
    global _local_dir
    _local_dir = path or None


def lookup_place_name(lat: float, lon: float) -> str:
    """Return e.g. 'Col de X (Commune)'; empty string when nothing is found."""
    local = places_local.get_index(_local_dir)
    if local is not None:
        return local.lookup(lat, lon)
    key = (round(lat, 4), round(lon, 4))
    with _lock:
        if key in _cache:
            return _cache[key]
        commune = ""
        feature = ""
        try:
            commune = _nominatim_place(lat, lon)
        except Exception:
            pass
        try:
            feature = _overpass_feature(lat, lon)
        except Exception:
            pass
        if feature and commune and feature != commune:
            name = f"{feature} ({commune})"
        else:
            name = feature or commune
        # Do not cache total failures, so a retry is possible
        if name:
            _cache[key] = name
        return name


def lookup_places(coords: list[tuple[float, float]]) -> list[str]:
    return [lookup_place_name(lat, lon) for lat, lon in coords]

"""Shared constants for aero-prox."""

from pathlib import Path

SEPARATOR = "-" * 40
POLL_INTERVAL_SECONDS = 3
REFRESH_SECONDS = 3
DEFAULT_MAP_PATH = Path("live_map.html")
DEFAULT_LOG_DIR = Path("flight_logs")
NM_TO_FT = 6076.12
ANGLE_THRESHOLD_DEG = 0.3
EARTH_RADIUS_M = 6_371_000

# Compass direction labels for bearing angles.
COMPASS_DIRECTIONS = (
    ("N", 0, 11.25),
    ("NNE", 11.25, 33.75),
    ("NE", 33.75, 56.25),
    ("ENE", 56.25, 78.75),
    ("E", 78.75, 101.25),
    ("ESE", 101.25, 123.75),
    ("SE", 123.75, 146.25),
    ("SSE", 146.25, 168.75),
    ("S", 168.75, 191.25),
    ("SSW", 191.25, 213.75),
    ("SW", 213.75, 236.25),
    ("WSW", 236.25, 258.75),
    ("W", 258.75, 281.25),
    ("WNW", 281.25, 303.75),
    ("NW", 303.75, 326.25),
    ("NNW", 326.25, 348.75),
    ("N", 348.75, 360.0),
)

# Maximum entries to keep in the cache, to prevent memory issue and leaks.
MAX_CACHE_ENTRIES = 1000

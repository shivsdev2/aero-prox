"""Incline angle calculation for aero-prox.

Compares altitude now vs altitude ~3 seconds ago for a flight,
and the horizontal distance covered in that time (from ground speed),
to get the climb/descent angle in degrees.
"""

import math
import time
from collections import OrderedDict

from src.constants import (
    ANGLE_THRESHOLD_DEG,
    MAX_CACHE_ENTRIES,
    NM_TO_FT,
)

# LRU cache for previous altitudes to prevent unbounded growth
_previous_altitudes: OrderedDict[str, tuple[float, float]] = OrderedDict()


def compute_incline_angle(
    flight_id: str, current_altitude_ft: float, ground_speed_kt: float
) -> tuple[float | None, str]:
    """
    Compute climb/descent angle for a flight.

    Args:
        flight_id: Unique identifier for the flight.
        current_altitude_ft: Current altitude in feet.
        ground_speed_kt: Ground speed in knots.

    Returns:
        Tuple of (angle_degrees, label) or (None, "Calculating...") if no prior sample yet.
    """
    now = time.monotonic()
    prev = _previous_altitudes.get(flight_id)

    # Update cache with new value (move to end for LRU)
    _previous_altitudes[flight_id] = (now, current_altitude_ft)
    _previous_altitudes.move_to_end(flight_id)

    # Evict oldest entries if cache exceeds max size
    while len(_previous_altitudes) > MAX_CACHE_ENTRIES:
        _previous_altitudes.popitem(last=False)

    if prev is None:
        return None, "Calculating..."

    prev_time, prev_altitude = prev
    dt = now - prev_time
    if dt <= 0:
        return None, "Calculating..."

    altitude_change_ft = current_altitude_ft - prev_altitude
    horizontal_ft = ground_speed_kt * (dt / 3600) * NM_TO_FT

    if horizontal_ft <= 0:
        return None, "Calculating..."

    angle_deg = math.degrees(math.atan2(altitude_change_ft, horizontal_ft))

    if angle_deg > ANGLE_THRESHOLD_DEG:
        label = f"Climbing at {angle_deg:.1f} deg"
    elif angle_deg < -ANGLE_THRESHOLD_DEG:
        label = f"Descending at {abs(angle_deg):.1f} deg"
    else:
        label = "Level flight"  # less than 0.3 degrees

    return angle_deg, label


def reset_calculator_state() -> None:
    """Reset the calculator cache. Useful for testing."""
    _previous_altitudes.clear()

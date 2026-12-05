"""Flight tracking module for aero-prox.

Provides functions to fetch flight data from FlightRadar24, compute incline angles,
log to CSV, generate live maps, and produce Sky Compass reports.
"""

import logging
import platform
import sys
import time
from dataclasses import dataclass
from typing import Any

from FlightRadarAPI import FlightRadar24API
from plyer import notification

# Support both direct execution and module execution
if __name__ == "__main__" and __package__ is None:
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).parent.parent))
    from calculator import compute_incline_angle
    from flight_logger import FlightLogger
    from live_map import LiveMap
    from sky_compass import generate_compass_report
else:
    from src.calculator import compute_incline_angle
    from src.flight_logger import FlightLogger
    from src.live_map import LiveMap
    from src.sky_compass import generate_compass_report

from src.constants import (
    POLL_INTERVAL_SECONDS,
    SEPARATOR,
)

# Silence a harmless "failed to decode Content-Encoding=gzip" warning.
# curl_cffi already auto-decompresses responses, so FlightRadarAPI's own
# gzip.decompress() call fails on already-decoded bytes and logs a warning.
# The data itself is unaffected.
logging.getLogger("FlightRadarAPI.request").setLevel(logging.ERROR)

logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger(__name__)

# Check the operating system once at startup.
IS_WINDOWS = platform.system() == "Windows"
if IS_WINDOWS:
    import winsound


@dataclass
class FlightDetails:
    """Container for flight details extracted from the API."""

    name: str
    departure_airport: str
    aircraft_type: str
    altitude: int | float
    ground_speed: int | float
    incline_label: str


class FlightTracker:
    """Encapsulates all tracking state and logic."""

    def __init__(self, api: FlightRadar24API | None = None):
        self._api = api or FlightRadar24API()
        self._seen_flight_ids: set[str] = set()
        self._first_loop = True

    @property
    def seen_flight_ids(self) -> set[str]:
        return self._seen_flight_ids

    @property
    def first_loop(self) -> bool:
        return self._first_loop

    def reset_state(self) -> None:
        """Reset tracker state. Useful for testing."""
        self._seen_flight_ids.clear()
        self._first_loop = True

    def send_notification(self, title: str, message: str) -> None:
        """Send a desktop notification."""
        try:
            notification.notify(title=title, message=message)
        except Exception as e:
            log.warning("Failed to send notification: %s", e)

    def play_alert(self) -> None:
        """Play a simple audio alert (system beep on Windows, terminal bell elsewhere)."""
        if IS_WINDOWS:
            try:
                winsound.MessageBeep()
            except Exception as e:
                log.warning("Failed to play Windows beep: %s", e)
        else:
            # Use sys.stdout.write for more reliable terminal bell
            sys.stdout.write("\a")
            sys.stdout.flush()

    def _get_flight_details(self, flight: Any) -> FlightDetails:
        """
        Return FlightDetails for a flight, using the detailed API lookup with a fallback
        to the basic fields already present on the flight object if that lookup fails.
        """
        try:
            details = self._api.get_flight_details(flight)
            flight.set_flight_details(details)

            name = flight.callsign or "N/A"
            departure_airport = flight.origin_airport_name or "Unknown"
            aircraft_type = flight.aircraft_model or "Unknown"
            altitude = flight.altitude
            ground_speed = flight.ground_speed
        except Exception as e:
            log.warning("Falling back to basic flight fields for %s: %s", flight.id, e)
            name = getattr(flight, "number", "N/A")
            departure_airport = getattr(flight, "origin_airport_iata", "Unknown")
            aircraft_type = getattr(flight, "aircraft_code", "Unknown")
            altitude = getattr(flight, "altitude", 0)
            ground_speed = getattr(flight, "ground_speed", 0)

        _, incline_label = compute_incline_angle(flight.id, altitude, ground_speed)
        return FlightDetails(
            name=name,
            departure_airport=departure_airport,
            aircraft_type=aircraft_type,
            altitude=altitude,
            ground_speed=ground_speed,
            incline_label=incline_label,
        )

    def _print_flight(self, details: FlightDetails) -> None:
        """Print flight details to console."""
        print(f"Flight Name: {details.name}")
        print(f"Departure Airport: {details.departure_airport}")
        print(f"Flight Type (Aircraft): {details.aircraft_type}")
        print(f"Altitude: {details.altitude} ft")
        print(f"Incline/Descent: {details.incline_label}")
        print(SEPARATOR)

    def _poll_once(
        self,
        bounds: Any,
        airport_lat: float,
        airport_lon: float,
        airport_name: str,
        radius_meters: int,
        logger: FlightLogger | None = None,
        live_map: LiveMap | None = None,
        user_lat: float | None = None,
        user_lon: float | None = None,
    ) -> None:
        """Run a single fetch-and-report cycle."""
        timestamp = time.strftime("%Y-%m-%d %H:%M:%S")
        print(f"[{timestamp}] Refreshing radar data...")
        flights = self._api.get_flights(bounds=bounds)

        if not flights:
            print(
                f"No flights currently found within {radius_meters}m radius of {airport_name}."
            )
            if live_map is not None:
                live_map.update([], timestamp)
            print(SEPARATOR)
            return

        print(f"Found {len(flights)} flight(s). Fetching details...\n")

        current_ids = set()
        new_flights: list[str] = []

        for flight in flights:
            current_ids.add(flight.id)

            is_new_flight = (
                not self._first_loop and flight.id not in self._seen_flight_ids
            )
            if is_new_flight:
                print(f"[INFO] New flight entered radius: {flight.id}")
                print(SEPARATOR)

            details = self._get_flight_details(flight)

            if is_new_flight:
                new_flights.append(details.name)

            # Attach incline label to the flight object for Sky Compass.
            flight._incline_label = details.incline_label

            self._print_flight(details)

            # Log to CSV if a logger is available
            if logger is not None:
                logger.log(
                    timestamp=timestamp,
                    flight_id=flight.id,
                    callsign=details.name,
                    departure_airport=details.departure_airport,
                    aircraft_type=details.aircraft_type,
                    altitude=details.altitude,
                    ground_speed=details.ground_speed,
                    incline_label=details.incline_label,
                )

        if new_flights:
            self.play_alert()
            sample_flights = ", ".join(new_flights[:3])
            others = (
                f" and {len(new_flights) - 3} others" if len(new_flights) > 3 else ""
            )
            self.send_notification(
                f"{len(new_flights)} new flight(s) entered radius",
                f"{sample_flights}{others}",
            )

        # Print the Sky Compass report (relative to user location if provided).
        compass_lat = user_lat if user_lat is not None else airport_lat
        compass_lon = user_lon if user_lon is not None else airport_lon
        report = generate_compass_report(
            compass_lat, compass_lon, airport_name, flights
        )
        print(report)
        print(SEPARATOR)

        if live_map is not None:
            live_map.update(flights, timestamp)

        self._seen_flight_ids.update(current_ids)
        self._first_loop = False


def run_tracking(
    airport_lat: float,
    airport_lon: float,
    airport_name: str,
    radius_meters: int,
    user_lat: float | None = None,
    user_lon: float | None = None,
    tracker: FlightTracker | None = None,
) -> None:
    """
    1) Create a box around the given airport
    2) Get flights within those bounds
    3) Get info for each flight (callsign, departure airport, aircraft type)
    4) Log every flight to a CSV file
    5) Print Sky Compass report (relative to user location if provided)
    6) Loop every few seconds
    """
    tracker = tracker or FlightTracker()
    logger = FlightLogger(airport_name)
    log.info("Flight history CSV: %s", logger.filepath)

    live_map = LiveMap(airport_lat, airport_lon, airport_name, radius_meters)
    log.info("Live map HTML: %s", live_map.filepath)

    bounds = tracker._api.get_bounds_by_point(airport_lat, airport_lon, radius_meters)

    try:
        while True:
            try:
                tracker._poll_once(
                    bounds,
                    airport_lat,
                    airport_lon,
                    airport_name,
                    radius_meters,
                    logger=logger,
                    live_map=live_map,
                    user_lat=user_lat,
                    user_lon=user_lon,
                )
            except Exception as inner_e:
                print(f"Error fetching active flight list: {inner_e}")

            time.sleep(POLL_INTERVAL_SECONDS)
    finally:
        logger.close()

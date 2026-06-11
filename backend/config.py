"""Central configuration for the anarchy routing engine."""
from pathlib import Path

CACHE_DIR = Path(__file__).parent / "cache"
CACHE_DIR.mkdir(exist_ok=True)

# --- Region -----------------------------------------------------------------
# Start with Manhattan: its avenue/street grid is the textbook "parallel roads"
# case and is small enough (~4.5k nodes) to re-solve traffic assignment live.
# Swap PLACE for a broader query (e.g. include Newark / Long Island) once the
# pipeline is proven and you've checked solve time.
PLACE = "Manhattan, New York, New York, USA"
NETWORK_TYPE = "drive"

# --- BPR congestion cost function -------------------------------------------
#   t(x) = t0 * (1 + ALPHA * (x / capacity) ** BETA)
# Standard Bureau of Public Roads coefficients.
BPR_ALPHA = 0.15
BPR_BETA = 4.0

# --- Capacity model (vehicles / hour) ---------------------------------------
# Per-lane hourly capacity, and default lane / speed imputations by road class.
PER_LANE_CAPACITY = 1900.0  # veh/hour/lane (typical signalised arterial ~ motorway)

# highway tag -> (free-flow speed kph, default lane count, capacity multiplier)
ROAD_DEFAULTS = {
    "motorway":       (100, 3, 1.0),
    "motorway_link":  (60,  1, 1.0),
    "trunk":          (80,  2, 1.0),
    "trunk_link":     (50,  1, 1.0),
    "primary":        (60,  2, 0.9),
    "primary_link":   (40,  1, 0.9),
    "secondary":      (50,  2, 0.8),
    "secondary_link": (40,  1, 0.8),
    "tertiary":       (40,  1, 0.7),
    "tertiary_link":  (30,  1, 0.7),
    "residential":    (30,  1, 0.5),
    "living_street":  (15,  1, 0.4),
    "unclassified":   (30,  1, 0.6),
    "road":           (30,  1, 0.6),
}
DEFAULT_ROAD = (30, 1, 0.6)

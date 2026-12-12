"""Conservative admission check for PV-only charging in EVCC Smart mode."""

import math
from time import time

from .const import MODE

PV = "evcc_pv_power"
GRID = "evcc_grid_power"
BATTERY = "evcc_battery_power"
LOAD = "evcc_charge_power"
SENSORS = (PV, GRID, BATTERY, LOAD)
MIN_SURPLUS = 1400
MAX_AGE = 150


def sources(options):
    """Use EVCC's standard names unless the installer provided overrides."""
    name = options.get(MODE, "").removeprefix("select.").removesuffix("_mode")
    return {
        PV: options.get(PV, "sensor.evcc_pv_power"),
        GRID: options.get(GRID, "sensor.evcc_grid_power"),
        BATTERY: options.get(BATTERY, "sensor.evcc_battery_power"),
        LOAD: options.get(LOAD, f"sensor.{name}_charge_power"),
    }


def watts(state):
    if state is None or time() - state.last_reported.timestamp() > MAX_AGE:
        return None
    scale = {"W": 1, "kW": 1000}.get(state.attributes.get("unit_of_measurement"))
    if not scale:
        return None
    try:
        value = float(state.state) * scale
    except (ValueError, TypeError):
        return None
    return value if math.isfinite(value) else None


def surplus(states, sensors, battery_required=False):
    """Grid import and battery discharge are positive in EVCC."""
    values = {key: states.get(sensor) for key, sensor in sensors.items()}
    pv = watts(values[PV])
    if pv is None or pv <= 0:
        return 0 if pv == 0 else None
    grid, charge, battery = (watts(values[key]) for key in (GRID, LOAD, BATTERY))
    if grid is None or charge is None or charge < 0:
        return None
    if battery is None and (values[BATTERY] is not None or battery_required):
        return None
    # Never combine a previous charging cycle's draw with a newer grid sample.
    if abs(values[GRID].last_reported.timestamp() - values[LOAD].last_reported.timestamp()) > 15:
        return None
    return min(pv, max(0, charge - grid - max(0, battery or 0)))

"""Constants for the Zappi evcc bridge."""

from typing import Final

DOMAIN: Final = "ha_zappi_evcc"
PLATFORMS: Final = ["switch", "number", "sensor"]
CONF_CHARGE_MODE_ENTITY: Final = "charge_mode_entity"
CONF_MAX_CURRENT_ENTITY: Final = "max_current_entity"
CONF_POWER_ENTITY: Final = "power_entity"
CONF_PLUG_STATE_ENTITY: Final = "plug_state_entity"
DEFAULT_MAX_CURRENT_ENTITY: Final = "number.zappi_charger_max_current_a"
DEFAULT_POWER_ENTITY: Final = "sensor.hub_24278485_myenergi_hub_24278485_power_charging"
PLUG_STATES: Final = {
    "EV Disconnected": "A",
    "EV Connected": "B",
    "Waiting for EV": "B",
    "Charging": "C",
}

MODE = "evcc_mode"
ALWAYS = "evcc_always_charge"
COST = "evcc_smart_cost_active"
PLAN = "evcc_plan_active"
INPUTS = {MODE: "select", ALWAYS: "select", COST: "binary_sensor", PLAN: "binary_sensor"}

"""Charging power and mapped plug-state sensors."""

from homeassistant.components.sensor import SensorEntity, SensorDeviceClass, SensorStateClass
from homeassistant.const import UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_PLUG_STATE_ENTITY, CONF_POWER_ENTITY, PLUG_STATES
from .entity import ZappiBridgeEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([
        ZappiPowerSensor(entry, entry.data[CONF_POWER_ENTITY]),
        ZappiPlugStateSensor(entry, entry.data[CONF_PLUG_STATE_ENTITY]),
    ])


class ZappiPowerSensor(ZappiBridgeEntity, SensorEntity):
    """Read charging power in watts."""

    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_device_class = SensorDeviceClass.POWER
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, entry, source_entity_id: str) -> None:
        super().__init__(entry, source_entity_id, "charging_power", "Charging power")

    @property
    def native_value(self):
        state = self.source_state
        if state is None:
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        unit = state.attributes.get("unit_of_measurement", "W")
        if unit == "kW":
            value *= 1000
        return value


class ZappiPlugStateSensor(ZappiBridgeEntity, SensorEntity):
    """Map source plug status to the evcc state letter A, B, or C."""

    def __init__(self, entry, source_entity_id: str) -> None:
        super().__init__(entry, source_entity_id, "plug_state", "Plug state")

    @property
    def native_value(self):
        state = self.source_state
        return PLUG_STATES.get(state.state, "unknown") if state else None

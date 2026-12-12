"""Maximum current number proxy."""

from homeassistant.components.number import NumberEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONF_MAX_CURRENT_ENTITY, MODE
from .entity import ZappiBridgeEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ZappiMaxCurrent(entry, entry.data[CONF_MAX_CURRENT_ENTITY])])


class ZappiMaxCurrent(ZappiBridgeEntity, NumberEntity):
    """Proxy the existing maximum current number."""

    def __init__(self, entry, source_entity_id: str) -> None:
        super().__init__(entry, source_entity_id, "max_current", "Maximum current")
        self._requested = None

    @property
    def native_value(self):
        if self._requested is not None:
            return self._requested
        state = self.source_state
        if state is None:
            return None
        try:
            return float(state.state)
        except (TypeError, ValueError):
            return None

    @property
    def native_min_value(self):
        return float(self.source_state.attributes.get("min", 0)) if self.source_state else 0

    @property
    def native_max_value(self):
        return float(self.source_state.attributes.get("max", 32)) if self.source_state else 32

    @property
    def native_step(self):
        return float(self.source_state.attributes.get("step", 1)) if self.source_state else 1

    @property
    def native_unit_of_measurement(self):
        return self.source_state.attributes.get("unit_of_measurement", "A") if self.source_state else "A"

    async def async_set_native_value(self, value: float) -> None:
        if MODE in self._entry.options:
            self._requested = value
            self.async_write_ha_state()
            return
        if self.source_state is None:
            raise ValueError(f"Source entity {self._source_entity_id} is missing")
        await self.hass.services.async_call("number", "set_value",
            {"entity_id": self._source_entity_id, "value": value}, blocking=True)

"""Charging enable switch."""

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CHARGE_OFF_OPTION, CHARGE_ON_OPTION, CONF_CHARGE_MODE_ENTITY
from .entity import ZappiBridgeEntity


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ZappiChargingSwitch(entry, entry.data[CONF_CHARGE_MODE_ENTITY])])


class ZappiChargingSwitch(ZappiBridgeEntity, SwitchEntity):
    """Set Charge Mode to Fast or Stopped."""

    def __init__(self, entry, source_entity_id: str) -> None:
        super().__init__(entry, source_entity_id, "charging_enabled", "Charging enabled")

    @property
    def is_on(self) -> bool:
        return bool(self.source_state and self.source_state.state == CHARGE_ON_OPTION)

    async def _set_mode(self, option: str) -> None:
        state = self.source_state
        if state is None:
            raise ValueError(f"Source entity {self._source_entity_id} is missing")
        options = state.attributes.get("options", [])
        if option not in options:
            raise ValueError(f"Charge mode option {option!r} is not available")
        await self.hass.services.async_call("select", "select_option",
            {"entity_id": self._source_entity_id, "option": option}, blocking=True)

    async def async_turn_on(self, **kwargs) -> None:
        await self._set_mode(CHARGE_ON_OPTION)

    async def async_turn_off(self, **kwargs) -> None:
        await self._set_mode(CHARGE_OFF_OPTION)

"""Shared entity behavior."""

from homeassistant.core import callback
from homeassistant.helpers.entity import Entity
from homeassistant.helpers.event import async_track_state_change_event

from .const import DOMAIN


class ZappiBridgeEntity(Entity):
    """Entity linked to an existing Home Assistant source entity."""

    _attr_has_entity_name = True

    def __init__(self, entry, source_entity_id: str, key: str, name: str) -> None:
        self._entry = entry
        self._source_entity_id = source_entity_id
        self._attr_unique_id = f"{entry.entry_id}_{key}"
        self._attr_name = name
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": "Zappi evcc bridge",
            "manufacturer": "myenergi / evcc bridge",
            "model": "Home Assistant entity bridge",
        }

    async def async_added_to_hass(self) -> None:
        """Subscribe to source updates."""
        self.async_on_remove(async_track_state_change_event(
            self.hass, [self._source_entity_id], self._handle_source_change))

    @callback
    def _handle_source_change(self, event) -> None:
        self.async_write_ha_state()

    @property
    def source_state(self):
        """Return source entity state, or None if unavailable."""
        return self.hass.states.get(self._source_entity_id)

    @property
    def available(self) -> bool:
        """Only report available while the configured source exists."""
        return self.source_state is not None

"""Map an evcc permission and its current reason to a myenergi charge mode."""

import asyncio

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_state_change_event

from .const import ALWAYS, COST, MODE, PLAN, CONF_CHARGE_MODE_ENTITY
from .entity import ZappiBridgeEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ZappiChargingSwitch(entry, entry.data[CONF_CHARGE_MODE_ENTITY])])


class ZappiChargingSwitch(ZappiBridgeEntity, SwitchEntity):
    """Only an explicit switch-on may open a new charging session."""

    def __init__(self, entry, source_entity_id):
        super().__init__(entry, source_entity_id, "charging_enabled", "Charging enabled")
        self._inputs = entry.options
        self._lock = asyncio.Lock()
        self._granted = False
        self._pending = None

    @property
    def available(self):
        return bool(self.source_state and self.source_state.state in
                    ("Fast", "Eco", "Eco+", "Stopped"))

    @property
    def is_on(self):
        modes = ("Fast", "Eco", "Eco+") if MODE in self._inputs else ("Fast",)
        return bool(self.source_state and self.source_state.state in modes)

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if MODE in self._inputs:
            self._granted = self.is_on
            self.async_on_remove(async_track_state_change_event(
                self.hass, list(self._inputs.values()), self._changed))
            if self._granted:
                await self._changed(None)

    def _value(self, key):
        state = self.hass.states.get(self._inputs[key])
        return state.state if state else None

    def _target(self):
        if not self._granted:
            return "Stopped"
        if MODE not in self._inputs or self._value(MODE) == "now":
            return "Fast"
        if self._value(MODE) != "smart":
            return "Stopped"
        if self._value(COST) == "on" or self._value(PLAN) == "on":
            return "Fast"
        return "Eco" if self._value(ALWAYS) in ("on", "once") else "Eco+"

    async def _apply(self):
        target = self._target()
        if target == "Stopped":
            self._granted = False
        state = self.source_state
        if not state or target not in state.attributes.get("options", []):
            raise HomeAssistantError(f"{self._source_entity_id} cannot select {target}")
        # A previous command may still be in flight when evcc withdraws permission.
        if state.state != target or (self._pending and self._pending != target):
            await self.hass.services.async_call(
                "select", "select_option",
                {"entity_id": self._source_entity_id, "option": target},
                blocking=True,
            )
            self._pending = target if not self.source_state or self.source_state.state != target else None
        else:
            self._pending = None

    async def _changed(self, event):
        async with self._lock:
            if self._granted and (self.is_on or self._pending):
                await self._apply()

    async def async_turn_on(self, **kwargs):
        async with self._lock:
            self._granted = True
            try:
                await self._apply()
            except Exception:
                self._granted = False
                raise

    async def async_turn_off(self, **kwargs):
        async with self._lock:
            self._granted = False
            await self._apply()

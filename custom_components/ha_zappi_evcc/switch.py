"""Map an evcc permission and its current reason to a myenergi charge mode."""

import asyncio
import logging
from time import time

from homeassistant.components.switch import SwitchEntity
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_call_later, async_track_state_change_event

from .const import (
    ALWAYS, COST, MODE, PLAN, CONF_CHARGE_MODE_ENTITY,
    CONF_PLUG_STATE_ENTITY, CONF_POWER_ENTITY,
)
from .entity import ZappiBridgeEntity
from .solar import BATTERY, MIN_SURPLUS, PV, sources, surplus, watts
from .feedback import PHASES, idle, phase_selector

_LOGGER = logging.getLogger(__name__)
FEEDBACK_CHECKS = (5, 15, 30)
PHASE_CHECKS = (5, 15, 30, 60, 90)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([ZappiChargingSwitch(entry, entry.data[CONF_CHARGE_MODE_ENTITY])])


class ZappiChargingSwitch(ZappiBridgeEntity, SwitchEntity):
    """Only an explicit switch-on may open a new charging session."""

    def __init__(self, entry, source_entity_id):
        super().__init__(entry, source_entity_id, "charging_enabled", "Charging enabled")
        self._inputs = entry.options
        self._solar = sources(self._inputs)
        self._battery_required = BATTERY in self._inputs
        self._solar_session = False
        self._lock = asyncio.Lock()
        self._granted = False
        self._solar_hold = False
        self._sync_fault = None
        prefix = self._inputs.get(MODE, "").removeprefix("select.").removesuffix("_mode")
        self._pv_action = f"sensor.{prefix}_pv_action"
        self._evcc_enabled = f"binary_sensor.{prefix}_enabled"
        self._pending = None
        self._phase = None
        self._cancel_timer = None
        self._generation = 0
        self._waiting = None
        self._starting = None
        self._removed = False
        self._revision = 0
        self._phase_sent = None
        self._managed = None
        self._corrected = False

    @property
    def available(self):
        return bool(self.source_state and self.source_state.state in
                    ("Fast", "Eco", "Eco+", "Stopped"))

    @property
    def _device_enabled(self):
        modes = ("Fast", "Eco", "Eco+") if MODE in self._inputs else ("Fast",)
        return bool(self.source_state and self.source_state.state in modes)

    @property
    def is_on(self):
        """EVCC reads permission here. Never use this property as device feedback."""
        if MODE in self._inputs and self.available:
            if self._granted and (self._solar_hold or self._waiting or self._starting):
                return True
            if not self._granted and self._waiting == "Stopped":
                # Only bridge the bounded confirmation interval. The real plug
                # state and power remain visible, including any charging fault.
                return False
        return self._device_enabled

    @property
    def _sync_status(self):
        if not self.available:
            return "unavailable"
        if MODE not in self._inputs:
            return "legacy"
        if self._sync_fault:
            return "mismatch"
        if self._solar_hold:
            if self._device_enabled and not self._waiting:
                return "mismatch"
            return "waiting_for_surplus"
        if self._waiting == "Stopped":
            return "stopping"
        if self._waiting:
            return "switching"
        if self._starting:
            return "starting"
        return "synced" if self._granted == self._device_enabled else "mismatch"

    async def async_added_to_hass(self):
        await super().async_added_to_hass()
        if MODE in self._inputs:
            self._battery_required |= self.hass.states.get(self._solar[BATTERY]) is not None
            self.async_on_remove(async_track_state_change_event(
                self.hass, [self._solar[PV]], self._pv_changed))
            self.async_on_remove(async_track_state_change_event(
                self.hass, [self._pv_action], self._pv_decision))
            self.async_on_remove(async_track_state_change_event(
                self.hass, [self._evcc_enabled], self._hold_revoked))
            self._phase = phase_selector(self.hass, self._source_entity_id)
            if self._phase:
                self.async_on_remove(async_track_state_change_event(
                    self.hass, [self._phase, self._source_entity_id], self._phase_changed))
            else:
                _LOGGER.warning("No unique myenergi phase selector for %s. Keeping device phase settings", self._source_entity_id)
            self._granted = self._device_enabled
            self.async_on_remove(async_track_state_change_event(
                self.hass, [self._inputs[k] for k in (MODE, ALWAYS, PLAN, COST)], self._changed))
            if self._granted:
                await self._changed(None)

    def _value(self, key):
        state = self.hass.states.get(self._inputs[key])
        return state.state if state else None

    def _surplus(self):
        return surplus(self.hass.states, self._solar, self._battery_required)

    async def _pv_changed(self, event):
        # Solar telemetry can stop a session, never grant permission.
        if self._granted and (self._solar_session or self._waiting == "Eco+"):
            if self._target() == "Stopped":
                await self._request()

    def _confirmed_permission(self):
        state = self.hass.states.get(self._evcc_enabled)
        return bool(state and state.state == "on"
                    and time() - state.last_reported.timestamp() <= 150)

    async def _hold_revoked(self, event):
        """End a paused permission when EVCC explicitly withdraws it."""
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if (self._solar_hold and not self._removed and old and old.state == "on"
                and new and new.state == "off" and not self._confirmed_permission()):
            await self.async_turn_off()

    async def _pv_decision(self, event):
        """EVCC cancelled its disable countdown while it still grants permission."""
        if not (self._solar_hold and self._granted and not self._removed):
            return
        old, new = event.data.get("old_state"), event.data.get("new_state")
        if (old and old.state == "disable" and new and new.state == "inactive"
                and self._confirmed_permission() and self._target() == "Eco+"):
            await self._request()

    def _target(self):
        if not self._granted:
            return "Stopped"
        if MODE not in self._inputs or self._value(MODE) == "now":
            return "Fast"
        if self._value(MODE) != "smart":
            return "Stopped"
        if self._value(COST) == "on" or self._value(PLAN) == "on":
            return "Fast"
        if self._value(ALWAYS) in ("on", "once"):
            return "Eco"
        # Use the threshold for entry, not as a second continuous regulator.
        # Let the charger handle clouds once it is in Eco+, except at zero PV.
        if self._solar_session and self.source_state and self.source_state.state == "Eco+":
            return "Eco+" if (watts(self.hass.states.get(self._solar[PV])) or 0) > 0 else "Stopped"
        return "Eco+" if (self._surplus() or 0) >= MIN_SURPLUS else "Stopped"

    async def _mode(self, target):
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
            return False
        return True

    @property
    def extra_state_attributes(self):
        return {"sync_status": self._sync_status, "sync_fault": self._sync_fault,
                "evcc_permission": self._granted if MODE in self._inputs else None,
                "zappi_mode": self.source_state.state if self.source_state else None,
                "phase_selector": self._phase, "pending_mode": self._waiting,
                "pending_phase": self._phase_sent,
                "solar_start_threshold_w": MIN_SURPLUS if MODE in self._inputs else None,
                "solar_sources": self._solar if MODE in self._inputs else None}

    def _cancel_checks(self):
        self._generation += 1
        self._waiting = None
        self._starting = None
        if self._cancel_timer:
            self._cancel_timer()
            self._cancel_timer = None

    async def async_will_remove_from_hass(self):
        self._removed = True
        self._revision += 1
        self._cancel_checks()
        await super().async_will_remove_from_hass()

    def _idle(self):
        return idle(*(self.hass.states.get(self._entry.data[key])
                      for key in (CONF_PLUG_STATE_ENTITY, CONF_POWER_ENTITY)))

    def _stopped(self):
        return bool(self.source_state and self.source_state.state == "Stopped"
                    and self._pending in (None, "Stopped") and self._idle())

    def _charging_confirmed(self, target):
        plug = self.hass.states.get(self._entry.data[CONF_PLUG_STATE_ENTITY])
        power = self.hass.states.get(self._entry.data[CONF_POWER_ENTITY])
        if not (self.source_state and self.source_state.state == target
                and plug and plug.state == "Charging" and power):
            return False
        try:
            return float(power.state) > 0
        except (ValueError, TypeError):
            return False

    async def _refresh(self):
        async with asyncio.timeout(10):
            # Plug, power and phase share a myenergi coordinator.
            await self.hass.services.async_call(
                "homeassistant", "update_entity",
                {"entity_id": self._entry.data[CONF_PLUG_STATE_ENTITY]}, blocking=True,
            )

    def _schedule(self, stage, target, index=0):
        """One cancellable timer. Never hold the switch lock across cloud polling."""
        if self._removed:
            return
        if stage == "start":
            self._starting = target
        else:
            self._waiting = target
        generation = self._generation
        checks = PHASE_CHECKS if stage == "phase" else FEEDBACK_CHECKS
        delay = checks[index] - (checks[index - 1] if index else 0)

        async def check(_now):
            if generation != self._generation:
                return
            self._cancel_timer = None
            refreshed = False
            try:
                await self._refresh()
                refreshed = True
            except (HomeAssistantError, TimeoutError) as err:
                _LOGGER.warning("Zappi status refresh failed: %s", err)
            async with self._lock:
                if generation != self._generation:
                    return
                if stage == "start":
                    if refreshed and await self._guard_phase():
                        return
                    if (target == self._target() and index + 1 < len(checks)
                            and not (refreshed and self._charging_confirmed(target))):
                        self._schedule(stage, target, index + 1)
                    else:
                        self._cancel_checks()
                        if not self._device_enabled:
                            self._granted = False
                            self._sync_fault = "start_unconfirmed"
                            _LOGGER.warning("Zappi start unconfirmed on %s", self._source_entity_id)
                        self.async_write_ha_state()
                    return
                # A stop verification cannot initiate a new solar charge.
                if stage != "stop" and target != self._target():
                    await self._apply()
                    return
                # Cancelling a timer cannot cancel an already sent cloud write.
                # Only a report of that exact setting releases the next write.
                if refreshed and self._phase_sent:
                    phase = self.hass.states.get(self._phase)
                    if phase and phase.state == self._phase_sent:
                        self._phase_sent = None
                if refreshed and self._stopped():
                    if stage == "stop":
                        self._cancel_checks()
                        self.async_write_ha_state()
                        return
                    if stage == "idle" or self._phase_sent is None:
                        self._cancel_checks()
                        await self._apply()
                        self.async_write_ha_state()
                        return
                if index + 1 < len(checks):
                    self._schedule(stage, target, index + 1)
                    return
                self._cancel_checks()
                self._granted = False
                self._solar_hold = False
                self._sync_fault = f"{stage}_unconfirmed"
                self.async_write_ha_state()
                _LOGGER.warning("Zappi %s: %s not confirmed after %ss. Check charge mode, plug, power and phase",
                                self._source_entity_id, stage, checks[-1])

        self._cancel_timer = async_call_later(self.hass, delay, check)
        self.async_write_ha_state()

    def _phase_ready(self, target):
        state = self.hass.states.get(self._phase)
        return bool(state and state.state == PHASES[target])

    async def _apply(self):
        try:
            await self._transition()
        except Exception:
            self._cancel_checks()
            self._sync_fault = "command_failed"
            self._granted = self._solar_hold = False
            if not self._removed:
                self.async_write_ha_state()
            raise

    async def _transition(self):
        target = self._target()
        # A solar veto inhibits the physical charger. Only keep an existing
        # grant during a valid Smart wait, never on a fault or missing data.
        self._solar_hold = bool(
            target == "Stopped" and self._granted and MODE in self._inputs
            and self._value(MODE) == "smart" and self._value(ALWAYS) == "off"
            and self._surplus() is not None
        )
        if target != "Eco+":
            self._solar_session = False
        if target == "Stopped":
            self._granted = self._solar_hold
            self._managed = None
            self._corrected = False
        if self._removed:
            return
        if self._waiting == target or self._starting == target:
            self.async_write_ha_state()
            return
        self._sync_fault = None
        interrupted = self._waiting is not None
        self._cancel_checks()
        if target == "Stopped":
            await self._mode(target)
            if MODE in self._inputs and not self._removed:
                self._schedule("stop", target)
            return

        if self._phase and (self._phase_sent or not self._phase_ready(target) or interrupted):
            self._managed = None
            if not self._stopped():
                self._solar_session = False
                # A source change can publish while the service call is awaited.
                self._waiting = target
                await self._mode("Stopped")
                self._schedule("idle", target)
                return
            if self._phase_sent:
                self._schedule("phase", target)
                return
            if not self._phase_ready(target):
                phase = self.hass.states.get(self._phase)
                desired = PHASES[target]
                if not phase or phase.state not in ("1", "3", "auto") or desired not in phase.attributes.get("options", []):
                    raise HomeAssistantError(f"{self._phase} cannot select {desired}")
                self._phase_sent = desired
                await self.hass.services.async_call(
                    "select", "select_option",
                    {"entity_id": self._phase, "option": desired}, blocking=True,
                )
                if self._removed:
                    return
                self._schedule("phase", target)
                return
            if interrupted:
                # A superseded phase write may still be propagating.
                self._schedule("phase", target)
                return
        if not self._removed:
            sent = await self._mode(target)
            self._solar_session = target == "Eco+"
            if self._solar_session and self._target() == "Stopped":
                await self._apply()
                return
            if self._phase and self._granted:
                self._managed = target
            if sent and MODE in self._inputs and self._granted:
                self._schedule("start", target)

    async def _guard_phase(self):
        """Correct late, conflicting phase feedback once per grant, only at rest."""
        target = self._managed
        if (self._removed or not target or target != self._target()
                or not self._device_enabled or self.source_state.state != target):
            return False
        phase = self.hass.states.get(self._phase)
        if not phase or phase.state not in ("1", "3", "auto") or self._phase_ready(target):
            return False
        self._managed = None
        self._cancel_checks()
        if self._corrected:
            _LOGGER.warning("Repeated phase mismatch on %s. Stopping", self._source_entity_id)
            self._granted = False
        else:
            self._corrected = True
            _LOGGER.warning("Late phase change on %s. Pausing to verify %s",
                            self._source_entity_id, PHASES[target])
        await self._apply()
        return True

    async def _phase_changed(self, event):
        async with self._lock:
            await self._guard_phase()

    async def _settle(self):
        """Let the separate evcc enable and mode messages converge."""
        await asyncio.sleep(1)

    async def _request(self, enable=False):
        if self._removed:
            return
        if enable:
            self._granted = True
        elif not self._granted:
            return
        elif (self._target() != "Stopped" and not self._device_enabled and not self._pending
              and not self._waiting and not self._starting and not self._solar_hold):
            # A queued start reads the final input values when its delay ends.
            # An off event must still invalidate it, even when already stopped.
            return
        self._revision += 1
        revision = self._revision
        target = self._target()
        # Enable can precede Always charge by a few hundred milliseconds.
        # A solar veto on a new Smart grant must not swallow that update.
        settling_smart = enable and MODE in self._inputs and self._value(MODE) == "smart"
        if ((settling_smart and target == "Stopped") or
                ((settling_smart or self._phase) and target != "Stopped"
                 and target not in (self._waiting, self._starting))):
            await self._settle()
            if revision != self._revision or self._removed:
                return
            # Re-read the current setting before a direct start. A write in
            # flight always uses the separate phase acknowledgement path.
            if self._phase and not self._phase_sent and not self._device_enabled and self._target() != "Stopped":
                await self._refresh()
        async with self._lock:
            if revision == self._revision and not self._removed:
                if (self._solar_hold and not enable and self._target() != "Stopped"
                        and not self._confirmed_permission()):
                    self._granted = False
                await self._apply()

    async def _changed(self, event):
        await self._request()

    async def async_turn_on(self, **kwargs):
        try:
            await self._request(enable=True)
        except Exception:
            self._granted = self._solar_hold = False
            raise

    async def async_turn_off(self, **kwargs):
        self._revision += 1
        self._granted = self._solar_hold = False
        async with self._lock:
            self._granted = False
            await self._apply()

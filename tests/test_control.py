"""Exercise the actual switch and number through a simulated HA service bus."""

import asyncio
from types import SimpleNamespace
from unittest.mock import Mock, AsyncMock

import pytest
from homeassistant.core import State
from homeassistant.exceptions import HomeAssistantError

from custom_components.ha_zappi_evcc.const import MODE, ALWAYS, PLAN, COST
from custom_components.ha_zappi_evcc.switch import ZappiChargingSwitch
from custom_components.ha_zappi_evcc.number import ZappiMaxCurrent
from custom_components.ha_zappi_evcc.config_flow import ModeOptions

run = asyncio.run


def setup(dynamic=True):
    ids = {MODE: "select.mode", ALWAYS: "select.always",
           COST: "binary_sensor.cost", PLAN: "binary_sensor.plan"}
    entry = SimpleNamespace(entry_id="abc", options=ids if dynamic else {})
    switch = ZappiChargingSwitch(entry, "select.zappi")
    switch.async_write_ha_state = Mock()
    number = ZappiMaxCurrent(entry, "number.current")
    number.async_write_ha_state = Mock()
    states = {}

    def put(key, value):
        name = ids.get(key, key)
        states[name] = State(name, value, {"options": ["Stopped", "Eco", "Eco+", "Fast"]})

    for key, value in [(MODE, "smart"), (ALWAYS, "off"), (PLAN, "off"),
                       (COST, "off"), ("select.zappi", "Stopped"), ("number.current", "16")]:
        put(key, value)

    async def call(domain, service, data, blocking):
        assert blocking
        put(data["entity_id"], data.get("option", str(data.get("value"))))

    switch.hass = number.hass = SimpleNamespace(
        states=SimpleNamespace(get=states.get),
        services=SimpleNamespace(async_call=AsyncMock(side_effect=call)))
    return switch, number, put


@pytest.mark.parametrize("mode,always,cost,plan,expected", [
    ("smart", "off", "off", "off", "Eco+"),
    ("smart", "on", "off", "off", "Eco"),
    ("smart", "once", "off", "off", "Eco"),
    ("smart", "unavailable", "off", "off", "Eco+"),
    ("smart", "on", "on", "off", "Fast"),
    ("smart", "off", "off", "on", "Fast"),
    ("now", "off", "off", "off", "Fast"),
    ("off", "on", "on", "on", "Stopped"),
    ("unavailable", "off", "on", "off", "Stopped"),
])
def test_modes(mode, always, cost, plan, expected):
    s, _, put = setup()
    for key, value in zip([MODE, ALWAYS, COST, PLAN], [mode, always, cost, plan]):
        put(key, value)
    run(s.async_turn_on())
    assert s.source_state.state == expected
    assert s.is_on == (expected != "Stopped")


def test_permission_and_transitions():
    s, _, put = setup()
    run(s._changed(None))
    assert not s.is_on
    run(s.async_turn_on())
    run(s._changed(None))
    assert s.hass.services.async_call.await_count == 1
    for key, value, expected in [(ALWAYS, "on", "Eco"), (COST, "on", "Fast"),
                                 (COST, "off", "Eco"), (MODE, "off", "Stopped"),
                                 (MODE, "now", "Stopped")]:
        put(key, value)
        run(s._changed(None))
        assert s.source_state.state == expected
    run(s.async_turn_on())
    run(s.async_turn_off())
    assert not s.is_on


def test_virtual_current():
    s, n, _ = setup()
    run(n.async_set_native_value(6))
    assert n.native_value == 6 and n.source_state.state == "16"
    s.hass.services.async_call.assert_not_called()


def test_legacy():
    s, n, _ = setup(False)
    run(s.async_turn_on())
    assert s.source_state.state == "Fast"
    run(n.async_set_native_value(7))
    assert n.source_state.state == "7"


def test_invalid_source():
    s, _, _ = setup()
    s.hass.states.get = lambda key: None
    with pytest.raises(HomeAssistantError):
        run(s.async_turn_on())
    assert not s._granted and not s.available


def test_options():
    s, _, _ = setup()
    flow = ModeOptions()
    flow.hass = s.hass
    result = run(flow.async_step_init(dict(s._inputs, dynamic=True)))
    assert result["data"] == s._inputs
    assert run(flow.async_step_init({"dynamic": False}))["data"] == {}


def test_delayed_feedback_cannot_swallow_stop():
    s, _, put = setup()
    service = s.hass.services.async_call = AsyncMock()
    run(s.async_turn_on())
    put(MODE, "off")
    run(s._changed(None))
    assert [c.args[2]["option"] for c in service.await_args_list] == ["Eco+", "Stopped"]


def test_smart_cost_drops_to_solar():
    s, _, put = setup()
    put(COST, "on")
    run(s.async_turn_on())
    put(COST, "unavailable")
    run(s._changed(None))
    assert s.source_state.state == "Eco+"


def phased():
    s, _, put = setup()
    s._entry.data = {"plug_state_entity": "sensor.plug", "power_entity": "sensor.power"}
    s._phase = "select.phases"
    put("sensor.plug", "EV Connected")
    put("sensor.power", "0")
    put("select.phases", "1")
    states = s.hass.states
    original = states.get

    def get(key):
        if key == "select.phases":
            return State(key, original(key).state, {"options": ["1", "3", "auto"]})
        return original(key)

    states.get = get
    writer = s.hass.services.async_call

    async def dispatch(domain, service, data, blocking):
        if domain == "homeassistant":
            assert service == "update_entity" and data["entity_id"] == "sensor.plug"
            return
        await writer(domain, service, data, blocking)

    s.hass.services.async_call = AsyncMock(side_effect=dispatch)
    return s, put


def tick(timers):
    _, callback, cancel = timers.pop(0)
    cancel.assert_not_called()
    run(callback(None))


@pytest.mark.parametrize("mode,always,initial,expected,phase", [
    ("smart", "on", "auto", "Eco", "1"),
    ("smart", "once", "3", "Eco", "1"),
    ("smart", "off", "1", "Eco+", "auto"),
    ("now", "off", "1", "Fast", "3"),
])
def test_phase_first(timers, mode, always, initial, expected, phase):
    s, put = phased()
    put(MODE, mode)
    put(ALWAYS, always)
    put("select.phases", initial)
    run(s.async_turn_on())
    assert s.source_state.state == "Stopped"
    assert s.hass.states.get(s._phase).state == phase
    run(s.async_turn_on())
    assert len(timers) == 1
    tick(timers)
    assert s.source_state.state == expected and timers[0][0] == 5
    put("sensor.plug", "Charging")
    put("sensor.power", "1420")
    tick(timers)
    assert not timers


def test_active_transition_requires_idle(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    assert s.source_state.state == "Eco" and timers[0][0] == 5
    put("sensor.plug", "Charging")
    put("sensor.power", "1357")
    tick(timers)
    assert not timers
    put(MODE, "now")
    run(s._changed(None))
    assert s.source_state.state == "Stopped"
    put("sensor.plug", "EV Connected")
    tick(timers)
    assert s.hass.states.get(s._phase).state == "1"
    put("sensor.power", "0")
    tick(timers)
    assert s.hass.states.get(s._phase).state == "3" and not s.is_on
    tick(timers)
    assert s.source_state.state == "Fast"


def test_stop_preempts_old_phase_callback(timers):
    s, put = phased()
    run(s.async_turn_on())
    _, old, cancel = timers.pop()
    run(s.async_turn_off())
    cancel.assert_called_once()
    run(old(None))
    tick(timers)
    assert not timers and not s.is_on and not s._granted


def test_evcc_off_before_callback(timers):
    s, put = phased()
    run(s.async_turn_on())
    put(MODE, "off")
    tick(timers)
    assert not s.is_on and not s._granted


def test_stop_refresh_delays_and_warning(timers, caplog):
    s, put = phased()
    put("sensor.plug", "Charging")
    run(s.async_turn_off())
    for delay in [5, 10, 15]:
        assert timers[0][0] == delay
        tick(timers)
    assert "stop not confirmed" in caplog.text
    assert not timers and s.hass.states.get("sensor.plug").state == "Charging"


def test_delayed_phase_times_out(timers, caplog):
    s, put = phased()
    run(s.async_turn_on())
    put("select.phases", "1")
    for _ in range(5):
        tick(timers)
    assert "phase not confirmed" in caplog.text and not s.is_on and not timers


def test_unknown_power_blocks_change(timers):
    s, put = phased()
    put("sensor.power", "unavailable")
    run(s.async_turn_on())
    tick(timers)
    assert s.hass.states.get(s._phase).state == "1" and not s.is_on


def test_selector_matches_unique_device(monkeypatch):
    from custom_components.ha_zappi_evcc import feedback
    registry = Mock()
    mode = SimpleNamespace(device_id="z", platform="myenergi", config_entry_id="entry")
    registry.async_get.return_value = mode
    monkeypatch.setattr(feedback.er, "async_get", lambda hass: registry)
    entries = [SimpleNamespace(platform="myenergi", config_entry_id="entry", domain="select",
                               entity_id="select.renamed", unique_id="x-phase_setting_select")]
    monkeypatch.setattr(feedback.er, "async_entries_for_device",
                        lambda reg, device: entries if device == "z" else [])
    assert feedback.phase_selector(None, "select.mode") == "select.renamed"
    entries.append(entries[0])
    assert feedback.phase_selector(None, "select.mode") is None


def test_refresh_failure_does_not_authorize_start(timers):
    s, put = phased()
    run(s.async_turn_on())
    service = s.hass.services.async_call
    s.hass.services.async_call = AsyncMock(side_effect=HomeAssistantError("offline"))
    tick(timers)
    assert not s.is_on
    s.hass.services.async_call = service
    tick(timers)
    assert s.source_state.state == "Eco+"


def test_unavailable_selector_does_not_start(timers):
    s, put = phased()
    put("select.phases", "unavailable")
    with pytest.raises(HomeAssistantError):
        run(s.async_turn_on())
    assert not s.is_on and not s._granted and not timers


def test_removal_cancels_pending_start(timers):
    s, put = phased()
    run(s.async_turn_on())
    _, old, cancel = timers.pop()
    run(s.async_will_remove_from_hass())
    cancel.assert_called_once()
    run(old(None))
    assert not s.is_on and not timers


@pytest.mark.parametrize("power", ["0", "unavailable", "unknown"])
def test_start_waits_for_real_power(timers, power):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("sensor.plug", "Charging")
    put("sensor.power", power)
    tick(timers)
    assert timers[0][0] == 10
    put("sensor.power", "1400")
    tick(timers)
    assert not timers and s._granted and s.is_on


def test_waiting_for_sun_is_not_a_failure(timers, caplog):
    s, put = phased()
    put("select.phases", "auto")
    run(s.async_turn_on())
    put("sensor.plug", "Waiting for EV")
    for delay in [5, 10, 15]:
        assert len(timers) == 1 and timers[0][0] == delay
        run(s.async_turn_on())
        tick(timers)
    assert not timers and not caplog.records
    assert s.source_state.state == "Eco+" and s._granted
    assert s.hass.states.get("sensor.power").state == "0"
    assert s.hass.services.async_call.await_count == 4


def test_stop_cancels_start_poll(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    _, old, cancel = timers.pop()
    run(s.async_turn_off())
    cancel.assert_called_once()
    run(old(None))
    assert len(timers) == 1
    tick(timers)
    assert not timers and not s.is_on and not s._granted


def test_refresh_does_not_restart_manually_stopped_zappi(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("select.zappi", "Stopped")
    for _ in range(3):
        tick(timers)
    assert not s.is_on and not timers


def test_legacy_has_no_start_timer(timers):
    s, _, _ = setup(False)
    run(s.async_turn_on())
    assert s.is_on and not timers

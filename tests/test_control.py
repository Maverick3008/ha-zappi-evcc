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

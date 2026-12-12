"""Regression cases for continuing EVCC permission after Always charge ends."""

from test_control import phased, run, selections, tick, ALWAYS, MODE, PLAN, COST
from homeassistant.core import State
import pytest


def site(s, pv=0, grid=1700, battery=0, charge=1.3):
    previous = s.hass.states.get
    readings = {
        "sensor.evcc_grid_power": State("sensor.evcc_grid_power",str(grid),{"unit_of_measurement":"W"}),
        "sensor.evcc_pv_power": State("sensor.evcc_pv_power",str(pv),{"unit_of_measurement":"W"}),
        "sensor.evcc_battery_power": State("sensor.evcc_battery_power",str(battery),{"unit_of_measurement":"W"}),
        "sensor.evcc_zappi_wallbox_charge_power": State("sensor.evcc_zappi_wallbox_charge_power",str(charge),{"unit_of_measurement":"kW"}),
    }
    s.hass.states.get = lambda key: readings[key] if key in readings else previous(key)
    return readings


def test_disable_always_at_night(timers):
    s, put = phased()
    site(s)
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("sensor.plug", "Charging")
    put("sensor.power", "1300")
    tick(timers)
    put(ALWAYS, "off")
    run(s._changed(None))
    put("sensor.plug", "EV Connected")
    put("sensor.power", "0")
    while timers:
        tick(timers)
    assert selections(s) == ["Eco", "Stopped"]
    assert s.hass.states.get(s._phase).state == "1"


@pytest.mark.parametrize("pv,grid,battery,charge,expected", [
    (0, -2000, 0, 0, False),
    (3000, 400, 0, 0, False),
    (3000, -1399, 0, 0, False),
    (3000, -1400, 0, 0, True),
    (3000, -2000, 800, 0, False),
    (3000, -1600, 200, 0, True),
    (3000, -700, -1000, 0, False),
    (3000, 100, 0, 1.5, True),
    (2500, 1000, 0, 1.5, False),
    (1300, -2000, 0, 0, False),
    ("unavailable", -1800, 0, 0, False),
    (3000, "unknown", 0, 0, False),
    (3000, -1800, "unavailable", 0, False),
    (3000, -1800, 0, "nan", False),
    (3000, "-inf", 0, 0, False),
])
def test_solar_admission(pv, grid, battery, charge, expected):
    s, put = phased()
    site(s, pv, grid, battery, charge)
    put("select.phases", "auto")
    run(s.async_turn_on())
    assert s.source_state.state == ("Eco+" if expected else "Stopped")


@pytest.mark.parametrize("key,option,mode,phase", [
    (MODE, "now", "Fast", "3"),
    (PLAN, "on", "Fast", "3"),
    (COST, "on", "Fast", "3"),
    (ALWAYS, "on", "Eco", "1"),
    (ALWAYS, "once", "Eco", "1"),
])
def test_grid_permissions_at_night(key, option, mode, phase):
    s, put = phased()
    site(s)
    put(key, option)
    put("select.phases", phase)
    run(s.async_turn_on())
    assert selections(s) == [mode]


def test_night_grant_before_always_message(timers):
    s, put = phased()
    site(s)

    async def delayed():
        put(ALWAYS, "on")
        await s._changed(None)

    s._settle = delayed
    run(s.async_turn_on())
    assert selections(s) == ["Eco"]


def test_sunset_during_phase_change(timers):
    s, put = phased()
    site(s, 3500, -1800, 0, 0)
    run(s.async_turn_on())
    assert selections(s) == ["auto"]
    site(s)
    tick(timers)
    assert selections(s) == ["auto"] and s.source_state.state == "Stopped"
    assert s.is_on and s._solar_hold


def test_consumed_surplus_and_sunset(timers):
    s, put = phased()
    site(s, 3500, -1800, 0, 0)
    put("select.phases", "auto")
    run(s.async_turn_on())
    site(s, 3500, 0, 0, 1.8)
    run(s._pv_changed(None))
    assert s.is_on
    site(s)
    run(s._pv_changed(None))
    assert selections(s) == ["Eco+", "Stopped"]
    site(s, 3500, -1800, 0, 0)
    run(s._pv_changed(None))
    assert s.source_state.state == "Stopped" and s.is_on and s._solar_hold


def test_missing_unit_blocks_start():
    s, put = phased()
    data = site(s, 3000, -2500, 0, 0)
    key = "sensor.evcc_grid_power"
    data[key] = State(key, "-2500")
    assert s._surplus() is None


def test_stale_data_blocks_start(monkeypatch):
    from custom_components.ha_zappi_evcc import solar
    s, put = phased()
    data = site(s, 3000, -2000, 0, 0)
    stamp = data["sensor.evcc_grid_power"].last_reported.timestamp()
    monkeypatch.setattr(solar, "time", lambda: stamp + 160)
    assert s._surplus() is None


def test_renamed_sensor_and_unit():
    from custom_components.ha_zappi_evcc.solar import GRID, sources
    s, put = phased()
    data = site(s, 3000, 0, 0, 0)
    key = "sensor.other_grid"
    data[key] = State(key, "-1.7", {"unit_of_measurement": "kW"})
    s._solar = sources({**s._inputs, GRID: key})
    assert s._surplus() == 1700


def test_cost_slot_ends_with_no_solar(timers):
    s, put = phased()
    site(s)
    put("select.phases", "3")
    put(COST, "on")
    run(s.async_turn_on())
    put(COST, "off")
    run(s._changed(None))
    assert selections(s) == ["Fast", "Stopped"]


def test_existing_options_accept_power_overrides():
    from custom_components.ha_zappi_evcc.config_flow import ModeOptions
    from custom_components.ha_zappi_evcc.solar import GRID
    s, put = phased()
    site(s)
    flow = ModeOptions()
    flow.hass = s.hass
    data = {**s._inputs, GRID: "sensor.evcc_grid_power"}
    assert run(flow.async_step_init(dict(data, dynamic=True)))["data"] == data


def test_repeated_evcc_permission_in_darkness(timers):
    s, put = phased()
    site(s)
    for _ in range(3):
        run(s.async_turn_on())
    assert not selections(s) and s.source_state.state == "Stopped"
    assert s.is_on and s._solar_hold
    assert len(timers) == 1
    tick(timers)
    assert not timers


def test_eco_to_eco_plus_with_solar(timers):
    s, put = phased()
    site(s, 3500, -600, 0, 1.4)
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("sensor.plug", "Charging")
    put("sensor.power", "1400")
    tick(timers)
    put(ALWAYS, "off")
    run(s._changed(None))
    assert selections(s) == ["Eco", "Stopped"]
    put("sensor.plug", "EV Connected")
    put("sensor.power", "0")
    site(s, 3500, -2000, 0, 0)
    tick(timers)
    tick(timers)
    assert selections(s) == ["Eco", "Stopped", "auto", "Eco+"]

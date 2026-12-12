"""Model EVCC 0.320.0 syncCharger for a connected car after its grace period."""

from test_control import ALWAYS, MODE, phased, run, tick, selections
from test_solar import site


def sync(expected, actual):
    # evcc adopts the state read from the HA switch after reporting a mismatch.
    warning = None if expected == actual else (expected, actual)
    return actual, warning


def test_evcc_poll_between_stop_and_new_mode(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("sensor.plug", "Charging")
    put("sensor.power", "1357")
    tick(timers)
    put(ALWAYS, "off")
    run(s._changed(None))
    assert s.source_state.state == "Stopped"
    put("sensor.plug", "EV Connected")
    put("sensor.power", "0")
    tick(timers)
    # First poll after an internal stop, just before the new mode is confirmed.
    expected, first = sync(True, s.is_on)
    tick(timers)
    assert s.source_state.state == "Eco+"
    expected, second = sync(expected, s.is_on)
    assert [first, second] == [None, None]


def test_night_permission_during_disable_delay(timers):
    s, put = phased()
    site(s)
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("sensor.plug", "Charging")
    put("sensor.power", "1357")
    tick(timers)
    put(ALWAYS, "off")
    run(s._changed(None))
    put("sensor.plug", "EV Connected")
    put("sensor.power", "0")
    tick(timers)
    assert selections(s) == ["Eco", "Stopped"]
    assert s.is_on
    run(s.async_turn_off())
    assert not s.is_on and selections(s) == ["Eco", "Stopped"]


def test_stale_mode_after_start_does_not_drop_permission(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("select.zappi", "Stopped")
    tick(timers)
    assert s.is_on and s.extra_state_attributes["zappi_mode"] == "Stopped"
    put("select.zappi", "Eco")
    put("sensor.plug", "Charging")
    put("sensor.power", "1350")
    tick(timers)
    assert s.is_on and s.extra_state_attributes["sync_status"] == "synced"


def test_failed_stop_reports_real_feedback_after_timeout(timers, caplog):
    s, put = phased()
    put("select.zappi", "Eco")
    put("sensor.plug", "Charging")
    put("sensor.power", "1360")
    run(s.async_turn_off())
    put("select.zappi", "Eco")
    assert not s.is_on
    assert s.extra_state_attributes["zappi_mode"] == "Eco"
    assert s.extra_state_attributes["sync_status"] == "stopping"
    for _ in range(3):
        tick(timers)
    assert s.is_on and not s._granted and not timers
    assert s.extra_state_attributes["sync_status"] == "mismatch"
    assert s.hass.states.get("sensor.power").state == "1360"
    assert s.hass.states.get("sensor.plug").state == "Charging"
    assert "stop not confirmed" in caplog.text


def test_manual_override_outside_transition_is_visible():
    s, put = phased()
    put("select.zappi", "Fast")
    assert s.is_on and s.extra_state_attributes["sync_status"] == "mismatch"
    put("select.zappi", "unavailable")
    assert not s.available


def test_hold_does_not_restart_when_evcc_is_off(timers):
    s, put = phased()
    site(s)
    run(s.async_turn_on())
    tick(timers)
    put(s._evcc_enabled, "off")
    put(ALWAYS, "on")
    run(s._changed(None))
    assert not s.is_on and not selections(s)


def test_evcc_always_resumes_with_verified_grant(timers):
    s, put = phased()
    site(s)
    run(s.async_turn_on())
    tick(timers)
    put(s._evcc_enabled, "on")
    put(ALWAYS, "on")
    run(s._changed(None))
    assert selections(s) == ["Eco"] and s.is_on


def test_solar_recovery_requires_evcc_decision(timers):
    from types import SimpleNamespace
    from homeassistant.core import State
    s, put = phased()
    site(s)
    put("select.phases", "auto")
    run(s.async_turn_on())
    tick(timers)
    site(s, 3500, -1800, 0, 0)
    run(s._pv_changed(None))
    assert not selections(s)
    event = SimpleNamespace(data={"old_state": State(s._pv_action, "disable"),
                                  "new_state": State(s._pv_action, "inactive")})
    run(s._pv_decision(event))
    assert not selections(s)
    put(s._evcc_enabled, "on")
    run(s._pv_decision(event))
    assert selections(s) == ["Eco+"]


def test_stop_preempts_hold_while_waiting_for_telemetry(timers):
    s, put = phased()
    site(s)
    run(s.async_turn_on())
    assert s.is_on and s._solar_hold
    run(s.async_turn_off())
    assert not s.is_on
    tick(timers)
    assert not s._solar_hold and not selections(s)


def test_missing_solar_telemetry_cannot_create_hold():
    s, put = phased()
    site(s, pv="unavailable")
    run(s.async_turn_on())
    assert not s._solar_hold and not s.is_on


def test_evcc_revokes_idle_permission(timers):
    from types import SimpleNamespace
    from homeassistant.core import State
    s, put = phased()
    site(s)
    run(s.async_turn_on())
    tick(timers)
    put(s._evcc_enabled, "off")
    event = SimpleNamespace(data={"old_state": State(s._evcc_enabled, "on"),
                                  "new_state": State(s._evcc_enabled, "off")})
    run(s._hold_revoked(event))
    assert not s.is_on and not s._granted and not selections(s)


def test_failed_start_reports_mismatch(timers):
    s, put = phased()
    put(ALWAYS, "on")
    run(s.async_turn_on())
    put("select.zappi", "Stopped")
    for _ in range(3):
        tick(timers)
    assert not s.is_on
    assert s.extra_state_attributes["sync_fault"] == "start_unconfirmed"
    assert s.extra_state_attributes["sync_status"] == "mismatch"


def test_rejected_stop_does_not_claim_success(timers):
    import pytest
    from homeassistant.exceptions import HomeAssistantError
    s, put = phased()
    put("select.zappi", "Eco")
    s.hass.services.async_call.side_effect = HomeAssistantError("offline")
    with pytest.raises(HomeAssistantError):
        run(s.async_turn_off())
    assert s.is_on and not timers
    assert s.extra_state_attributes["sync_fault"] == "command_failed"

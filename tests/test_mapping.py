"""Pure mapping behavior smoke tests."""

# Imports Home Assistant's component package in the CI/Home Assistant environment.
from custom_components.ha_zappi_evcc.const import PLUG_STATES


def test_plug_state_mapping():
    assert PLUG_STATES["EV Disconnected"] == "A"
    assert PLUG_STATES["EV Connected"] == "B"
    assert PLUG_STATES["Waiting for EV"] == "B"
    assert PLUG_STATES["Charging"] == "C"

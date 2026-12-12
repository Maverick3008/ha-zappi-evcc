"""Drive actual timer callbacks deterministically without cloud or real delays."""

from unittest.mock import Mock

import pytest

from custom_components.ha_zappi_evcc import switch


@pytest.fixture(autouse=True)
def timers(monkeypatch):
    scheduled = []

    def schedule(hass, delay, action):
        cancel = Mock()
        scheduled.append((delay, action, cancel))
        return cancel

    monkeypatch.setattr(switch, "async_call_later", schedule)
    return scheduled

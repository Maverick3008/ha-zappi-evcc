"""Resolve a myenergi phase selector and check measured stop feedback."""

from homeassistant.helpers import entity_registry as er

from .const import PLUG_STATES

PHASES = {"Eco": "1", "Eco+": "auto", "Fast": "3"}


def phase_selector(hass, mode_id):
    """Match only the same myenergi device, including renamed entities."""
    registry = er.async_get(hass)
    mode = registry.async_get(mode_id)
    if not mode or mode.platform != "myenergi" or not mode.device_id:
        return None
    candidates = [
        entity.entity_id
        for entity in er.async_entries_for_device(registry, mode.device_id)
        if entity.platform == mode.platform
        and entity.config_entry_id == mode.config_entry_id
        and entity.domain == "select"
        and entity.entity_id != mode_id
        and (entity.unique_id.endswith("-phase_setting_select")
             or entity.entity_id.endswith("_phase_setting"))
    ]
    return candidates[0] if len(candidates) == 1 else None


def idle(plug, power):
    """Unknown or contradictory telemetry must never count as a confirmed stop."""
    if not plug or PLUG_STATES.get(plug.state) not in ("A", "B") or not power:
        return False
    try:
        return float(power.state) == 0
    except (ValueError, TypeError):
        return False

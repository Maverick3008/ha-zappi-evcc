"""Config flow for the Zappi evcc bridge."""

from __future__ import annotations

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_CHARGE_MODE_ENTITY, CONF_MAX_CURRENT_ENTITY, CONF_PLUG_STATE_ENTITY,
    CONF_POWER_ENTITY, DEFAULT_MAX_CURRENT_ENTITY, DEFAULT_POWER_ENTITY, DOMAIN,
)


def _entity_selector(domain: str) -> selector.SelectSelector:
    return selector.EntitySelector(selector.EntitySelectorConfig(domain=domain))


class ZappiEvccConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Collect the four existing source entity IDs."""

    VERSION = 1

    async def async_step_user(self, user_input=None):
        """Configure source entities."""
        errors = {}
        if user_input is not None:
            for key, domain in ((CONF_CHARGE_MODE_ENTITY, "select"),
                                (CONF_MAX_CURRENT_ENTITY, "number"),
                                (CONF_POWER_ENTITY, "sensor"),
                                (CONF_PLUG_STATE_ENTITY, "sensor")):
                entity_id = user_input[key]
                if not self.hass.states.get(entity_id) or entity_id.split(".", 1)[0] != domain:
                    errors[key] = "entity_not_found"
            if not errors:
                await self.async_set_unique_id(user_input[CONF_CHARGE_MODE_ENTITY])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title="Zappi evcc bridge", data=user_input)

        schema = vol.Schema({
            vol.Required(CONF_CHARGE_MODE_ENTITY): _entity_selector("select"),
            vol.Required(CONF_MAX_CURRENT_ENTITY, default=DEFAULT_MAX_CURRENT_ENTITY): _entity_selector("number"),
            vol.Required(CONF_POWER_ENTITY, default=DEFAULT_POWER_ENTITY): _entity_selector("sensor"),
            vol.Required(CONF_PLUG_STATE_ENTITY): _entity_selector("sensor"),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """No options flow; edit by removing/re-adding for now."""
        return None

"""Installation : capteurs et téléphones. Tout le reste se règle sur la carte."""

from __future__ import annotations

import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.helpers import selector as sel

from .const import CONF_NOTIFY, CONF_TEMPERATURE, DOMAIN, FREEZER, FRIDGE

_WORDS = {FRIDGE: r"frigo|fridge|refrig", FREEZER: r"congel|freezer"}


def _guess(hass: HomeAssistant, key: str) -> str | None:
    """Capteur de température dont l'identifiant parle de l'appareil."""
    found = [
        s.entity_id for s in hass.states.async_all("sensor")
        if s.attributes.get("device_class") == "temperature" and re.search(_WORDS[key], s.entity_id)
    ]
    return min(found, key=len, default=None)


class FridgeConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            chosen = {key: {CONF_TEMPERATURE: user_input[key]} for key in _WORDS if user_input.get(key)}
            if chosen:
                return self.async_create_entry(
                    title="Frigo et congélateur", data={}, options={**chosen, CONF_NOTIFY: user_input.get(CONF_NOTIFY, [])}
                )
            errors["base"] = "no_sensor"
        phones = sorted(
            f"notify.{s}" for s in self.hass.services.async_services_for_domain("notify") if s.startswith("mobile_app_")
        )
        sensor = sel.EntitySelector(sel.EntitySelectorConfig(domain="sensor", device_class="temperature"))
        values = user_input or {
            FRIDGE: _guess(self.hass, FRIDGE), FREEZER: _guess(self.hass, FREEZER),
            CONF_NOTIFY: phones if len(phones) == 1 else [],
        }
        schema = vol.Schema({
            **{vol.Optional(k, description={"suggested_value": values.get(k)}): sensor for k in _WORDS},
            vol.Optional(CONF_NOTIFY, default=values.get(CONF_NOTIFY, [])): sel.SelectSelector(
                sel.SelectSelectorConfig(options=phones, multiple=True, custom_value=True)
            ),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

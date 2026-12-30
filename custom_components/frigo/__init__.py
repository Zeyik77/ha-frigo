"""Frigo et congélateur : température, porte, alertes et carte."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.storage import Store
from homeassistant.helpers.typing import ConfigType

from .const import (
    APPLIANCE_DEFAULTS, CONF_BACK, CONF_CRITICAL, CONF_DELAY, CONF_DOOR, CONF_DOOR_DELAY, CONF_HIGH, CONF_LOW, CONF_NOTIFY,
    CONF_POWER, CONF_REPEAT, CONF_SILENT, CONF_TEMPERATURE, DEFAULTS, DOMAIN, PLATFORMS,
)
from .frontend import async_remove_card, async_setup_card
from .manager import FridgeManager

type FridgeConfigEntry = ConfigEntry[FridgeManager]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
APPLIANCE = vol.In(list(APPLIANCE_DEFAULTS))
_DEGREES = vol.All(vol.Coerce(float), vol.Range(min=-40, max=30))


def _entity(domain: str):
    return vol.Any("", cv.entity_domain(domain))


def _minutes(low: int, high: int):
    return vol.All(vol.Coerce(int), vol.Range(min=low, max=high))


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Déclare les actions."""

    def manager() -> FridgeManager:
        entries = hass.config_entries.async_loaded_entries(DOMAIN)
        if not entries:
            raise ServiceValidationError("L'intégration Frigo et congélateur n'est pas chargée")
        return entries[0].runtime_data

    async def configure(call: ServiceCall) -> None:
        changes = dict(call.data)
        appliance = changes.pop("appliance", None)
        if wrong := [k for k in changes if (k in DEFAULTS) == bool(appliance)]:
            raise ServiceValidationError(
                f"{', '.join(wrong)} : réglage {'commun, à envoyer sans appareil' if appliance else 'propre à un appareil'}"
            )
        await manager().async_configure(appliance, changes)

    async def acknowledge(call: ServiceCall) -> None:
        manager().acknowledge(call.data.get("appliance"))

    async def test(call: ServiceCall) -> None:
        await manager().async_test()

    hass.services.async_register(DOMAIN, "configure", configure, vol.Schema({
        vol.Optional("appliance"): APPLIANCE,
        vol.Optional(CONF_TEMPERATURE): _entity("sensor"),
        vol.Optional(CONF_DOOR): _entity("binary_sensor"),
        vol.Optional(CONF_POWER): _entity("sensor"),
        vol.Optional(CONF_HIGH): _DEGREES,
        vol.Optional(CONF_LOW): _DEGREES,
        vol.Optional(CONF_DELAY): _minutes(1, 240),
        vol.Optional(CONF_DOOR_DELAY): _minutes(0, 60),
        vol.Optional(CONF_NOTIFY): vol.All(cv.ensure_list, [cv.string]),
        vol.Optional(CONF_REPEAT): _minutes(0, 1440),
        vol.Optional(CONF_CRITICAL): cv.boolean,
        vol.Optional(CONF_BACK): cv.boolean,
        vol.Optional(CONF_SILENT): cv.boolean,
    }))
    hass.services.async_register(DOMAIN, "acknowledge", acknowledge, vol.Schema({vol.Optional("appliance"): APPLIANCE}))
    hass.services.async_register(DOMAIN, "test", test, vol.Schema({}))
    return True


async def async_setup_entry(hass: HomeAssistant, entry: FridgeConfigEntry) -> bool:
    manager = FridgeManager(hass, entry)
    await manager.async_load()
    entry.runtime_data = manager
    await async_setup_card(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    manager.async_start()
    entry.async_on_unload(manager.async_stop)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: FridgeConfigEntry) -> bool:
    if unloaded := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        await entry.runtime_data.store.async_save(entry.runtime_data.data())
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: FridgeConfigEntry) -> None:
    await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
    await async_remove_card(hass)

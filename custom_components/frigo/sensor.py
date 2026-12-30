"""État général, qui porte aussi les données lues par la carte."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.const import MATCH_ALL
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FridgeConfigEntry
from .const import DEFAULTS, DOMAIN, STAGES
from .entity import FridgeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([StageSensor(entry.runtime_data, "stage", "sensor.frigo_congelateur_etat")])


class StageSensor(FridgeEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STAGES
    _unrecorded_attributes = frozenset({MATCH_ALL})

    @property
    def native_value(self) -> str | None:
        return self.manager.stage

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        m = self.manager
        return {
            "integration": DOMAIN,
            "appliances": [u.attributes() for u in m.units.values()],
            "settings": {k: m.option(k) for k in DEFAULTS},
        }

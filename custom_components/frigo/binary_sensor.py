"""Une alerte par appareil, utilisable dans les automatisations."""

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import FridgeConfigEntry
from .const import CONF_TEMPERATURE
from .entity import FridgeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: FridgeConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    m = entry.runtime_data
    async_add_entities([AlertSensor(m, f"alert_{key}", f"binary_sensor.{key}_alerte", key) for key in m.units])


class AlertSensor(FridgeEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, manager, key: str, entity_id: str, appliance: str) -> None:
        super().__init__(manager, key, entity_id)
        self._unit = manager.units[appliance]

    @property
    def available(self) -> bool:
        return bool(self._unit.option(CONF_TEMPERATURE))

    @property
    def is_on(self) -> bool:
        return self._unit.alert is not None

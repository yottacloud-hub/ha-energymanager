"""Entité de base d'Énergie Maison."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, NAME, OBJECT_PREFIX
from .manager import EnergyManager


class EnergieMaisonEntity(Entity):
    """Entité rattachée à l'appareil « Énergie Maison », avec un entity_id
    stable (ex. sensor.energie_puissance_solaire) pour les tableaux de bord."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, manager: EnergyManager, platform: str, key: str, name: str) -> None:
        self.manager = manager
        self._attr_name = name
        self._attr_unique_id = f"{manager.entry.entry_id}_{key}"
        self.entity_id = f"{platform}.{OBJECT_PREFIX}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, manager.entry.entry_id)},
            name=NAME,
            manufacturer="ha-energymanager",
            entry_type=DeviceEntryType.SERVICE,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.manager.add_listener(self.async_write_ha_state))

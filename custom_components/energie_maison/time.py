"""Horaires des heures creuses."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import EnergieMaisonConfigEntry
from .entity import EnergieMaisonEntity
from .manager import EnergyManager

TIMES = (
    ("hc_debut", "hc_start", "Début heures creuses"),
    ("hc_fin", "hc_end", "Fin heures creuses"),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieMaisonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(HcTime(entry.runtime_data, *t) for t in TIMES)


class HcTime(EnergieMaisonEntity, TimeEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-outline"

    def __init__(self, manager: EnergyManager, key: str, setting: str, name: str) -> None:
        super().__init__(manager, "time", key, name)
        self._setting = setting

    @property
    def native_value(self) -> time:
        return getattr(self.manager.engine.settings, self._setting)

    async def async_set_value(self, value: time) -> None:
        self.manager.set_setting(self._setting, value.replace(second=0, microsecond=0))

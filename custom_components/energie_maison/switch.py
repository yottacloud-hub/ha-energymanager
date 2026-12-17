"""Interrupteur : contrat Heures Pleines / Heures Creuses."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import EnergieMaisonConfigEntry
from .entity import EnergieMaisonEntity
from .manager import EnergyManager


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieMaisonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([HpHcSwitch(entry.runtime_data)])


class HpHcSwitch(EnergieMaisonEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:clock-time-four-outline"

    def __init__(self, manager: EnergyManager) -> None:
        super().__init__(manager, "switch", "hphc_actif", "Contrat Heures Pleines / Heures Creuses")

    @property
    def is_on(self) -> bool:
        return self.manager.engine.settings.hphc_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        self.manager.set_setting("hphc_enabled", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        self.manager.set_setting("hphc_enabled", False)

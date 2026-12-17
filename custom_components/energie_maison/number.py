"""Réglages numériques du contrat (prix, abonnement)."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import EnergieMaisonConfigEntry
from .entity import EnergieMaisonEntity
from .manager import EnergyManager


@dataclass(frozen=True)
class SettingNumber:
    key: str  # suffixe de l'entity_id
    setting: str  # attribut de Settings
    name: str
    icon: str
    unit: str
    max_value: float
    step: float


NUMBERS = (
    SettingNumber("prix_hp", "price_hp", "Prix kWh Heures Pleines (ou Base)", "mdi:currency-eur", "€/kWh", 2, 0.0001),
    SettingNumber("prix_hc", "price_hc", "Prix kWh Heures Creuses", "mdi:currency-eur", "€/kWh", 2, 0.0001),
    SettingNumber("prix_revente", "price_resale", "Prix de revente du surplus", "mdi:cash-plus", "€/kWh", 2, 0.0001),
    SettingNumber("abonnement_mensuel", "subscription_monthly", "Abonnement mensuel TTC", "mdi:file-document-outline", "€", 500, 0.01),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieMaisonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(SettingNumberEntity(entry.runtime_data, n) for n in NUMBERS)


class SettingNumberEntity(EnergieMaisonEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 0

    def __init__(self, manager: EnergyManager, desc: SettingNumber) -> None:
        super().__init__(manager, "number", desc.key, desc.name)
        self._desc = desc
        self._attr_icon = desc.icon
        self._attr_native_unit_of_measurement = desc.unit
        self._attr_native_max_value = desc.max_value
        self._attr_native_step = desc.step

    @property
    def native_value(self) -> float:
        return getattr(self.manager.engine.settings, self._desc.setting)

    async def async_set_native_value(self, value: float) -> None:
        self.manager.set_setting(self._desc.setting, float(value))

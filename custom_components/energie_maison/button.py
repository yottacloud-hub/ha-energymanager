"""Bouton de remise à zéro des compteurs."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    async_add_entities([ResetButton(entry.runtime_data)])


class ResetButton(EnergieMaisonEntity, ButtonEntity):
    """Remet à zéro les compteurs kWh et € (jour, mois, année, cumuls).
    Les prix et horaires du contrat ne sont pas touchés."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_icon = "mdi:restart"

    def __init__(self, manager: EnergyManager) -> None:
        super().__init__(manager, "button", "remise_a_zero_compteurs", "Remise à zéro des compteurs")

    async def async_added_to_hass(self) -> None:
        # Un bouton n'a pas d'état à rafraîchir à chaque mesure.
        pass

    async def async_press(self) -> None:
        self.manager.reset_counters()

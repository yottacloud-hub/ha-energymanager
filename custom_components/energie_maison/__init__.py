"""Énergie Maison : suivi de la production solaire, de la batterie,
de la recharge VE et de la facture d'électricité."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import PLATFORMS
from .manager import EnergyManager

type EnergieMaisonConfigEntry = ConfigEntry[EnergyManager]


async def async_setup_entry(hass: HomeAssistant, entry: EnergieMaisonConfigEntry) -> bool:
    manager = EnergyManager(hass, entry)
    await manager.async_setup()
    entry.runtime_data = manager
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: EnergieMaisonConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_unload()
    return unloaded


async def _async_reload(hass: HomeAssistant, entry: EnergieMaisonConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)

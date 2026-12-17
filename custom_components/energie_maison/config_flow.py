"""Assistant de configuration : choix des capteurs sources."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_INVERT,
    CONF_BATTERY_LEVEL,
    CONF_BATTERY_POWER,
    CONF_EV_POWER,
    CONF_GRID_INVERT,
    CONF_GRID_POWER,
    CONF_SOLAR_POWER,
    DOMAIN,
    NAME,
)

POWER = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.POWER)
)
BATTERY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class=SensorDeviceClass.BATTERY)
)


def _schema(defaults: dict[str, Any]) -> vol.Schema:
    def opt(key: str) -> vol.Optional:
        if defaults.get(key) is not None:
            return vol.Optional(key, description={"suggested_value": defaults[key]})
        return vol.Optional(key)

    return vol.Schema(
        {
            vol.Required(CONF_SOLAR_POWER, default=defaults.get(CONF_SOLAR_POWER, vol.UNDEFINED)): POWER,
            vol.Required(CONF_GRID_POWER, default=defaults.get(CONF_GRID_POWER, vol.UNDEFINED)): POWER,
            vol.Optional(CONF_GRID_INVERT, default=defaults.get(CONF_GRID_INVERT, False)): bool,
            opt(CONF_BATTERY_POWER): POWER,
            vol.Optional(CONF_BATTERY_INVERT, default=defaults.get(CONF_BATTERY_INVERT, False)): bool,
            opt(CONF_BATTERY_LEVEL): BATTERY,
            opt(CONF_EV_POWER): POWER,
        }
    )


def _suggest(hass) -> dict[str, Any]:
    """Pré-remplit avec les capteurs Enphase Envoy s'ils existent."""
    found: dict[str, Any] = {}
    for state in hass.states.async_all("sensor"):
        eid = state.entity_id
        if not eid.startswith("sensor.envoy_"):
            continue
        if eid.endswith("_current_power_production"):
            found.setdefault(CONF_SOLAR_POWER, eid)
        elif eid.endswith("_current_net_power_consumption"):
            found.setdefault(CONF_GRID_POWER, eid)
        elif eid.endswith("_current_battery_discharge"):
            found.setdefault(CONF_BATTERY_POWER, eid)
        elif eid.endswith("_battery"):
            found.setdefault(CONF_BATTERY_LEVEL, eid)
    return found


class EnergieMaisonConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title=NAME, data=user_input)
        return self.async_show_form(step_id="user", data_schema=_schema(_suggest(self.hass)))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EnergieMaisonOptionsFlow()


class EnergieMaisonOptionsFlow(OptionsFlow):
    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            # Les options remplacent entièrement les sources choisies au départ
            # (un champ vidé = capteur retiré).
            data = {k: user_input.get(k) for k in (
                CONF_SOLAR_POWER, CONF_GRID_POWER, CONF_GRID_INVERT, CONF_BATTERY_POWER,
                CONF_BATTERY_INVERT, CONF_BATTERY_LEVEL, CONF_EV_POWER,
            )}
            return self.async_create_entry(data=data)
        current = {**self.config_entry.data, **self.config_entry.options}
        return self.async_show_form(step_id="init", data_schema=_schema(current))

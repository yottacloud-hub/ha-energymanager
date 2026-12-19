"""Constantes d'Énergie Maison."""

from __future__ import annotations

DOMAIN = "energie_maison"
NAME = "Énergie Maison"

# Préfixe des entity_id : sensor.energie_puissance_solaire, etc.
OBJECT_PREFIX = "energie"

CONF_SOLAR_POWER = "solar_power"
CONF_GRID_POWER = "grid_power"
CONF_GRID_INVERT = "grid_invert"
CONF_BATTERY_POWER = "battery_power"
CONF_BATTERY_INVERT = "battery_invert"
CONF_BATTERY_LEVEL = "battery_level"
CONF_EV_POWER = "ev_power"

STORAGE_VERSION = 1
SAVE_DELAY = 60  # s
UPDATE_INTERVAL = 30  # s

PLATFORMS = ["sensor", "number", "switch", "time", "button"]

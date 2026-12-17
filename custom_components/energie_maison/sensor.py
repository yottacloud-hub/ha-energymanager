"""Capteurs d'Énergie Maison."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, UnitOfEnergy, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from . import EnergieMaisonConfigEntry
from .const import CONF_BATTERY_LEVEL, CONF_BATTERY_POWER, CONF_EV_POWER
from .engine import EnergyEngine, current_price, current_tariff
from .entity import EnergieMaisonEntity
from .manager import EnergyManager

EURO = "€"
EURO_KWH = "€/kWh"
EURO_H = "€/h"

ValueFn = Callable[[EnergyEngine, datetime], Any]


@dataclass(frozen=True, kw_only=True)
class EMSensorDescription(SensorEntityDescription):
    """Description d'un capteur : clé = suffixe de l'entity_id."""

    value_fn: ValueFn
    requires: str | None = None  # option de config nécessaire
    decimals: int | None = None


def _power(key: str, name: str, icon: str, fn: ValueFn, requires: str | None = None):
    return EMSensorDescription(
        key=key,
        name=name,
        icon=icon,
        value_fn=fn,
        requires=requires,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        native_unit_of_measurement=UnitOfPower.WATT,
        decimals=0,
    )


def _counter(key: str, name: str, icon: str, fn: ValueFn, requires: str | None = None):
    """Compteur cumulé (kWh) : utilisable dans le tableau de bord Énergie de HA."""
    return EMSensorDescription(
        key=key,
        name=name,
        icon=icon,
        value_fn=fn,
        requires=requires,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        decimals=3,
    )


def _money(key: str, name: str, icon: str, fn: ValueFn, requires: str | None = None):
    return EMSensorDescription(
        key=key,
        name=name,
        icon=icon,
        value_fn=fn,
        requires=requires,
        device_class=SensorDeviceClass.MONETARY,
        native_unit_of_measurement=EURO,
        decimals=2,
    )


def _percent(key: str, name: str, icon: str, fn: ValueFn):
    return EMSensorDescription(
        key=key,
        name=name,
        icon=icon,
        value_fn=fn,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        decimals=0,
    )


PERIOD_LABELS = {"day": ("jour", "jour"), "month": ("mois", "mois"), "year": ("annee", "année")}


def _build_descriptions() -> list[EMSensorDescription]:
    d: list[EMSensorDescription] = [
        # ---- Instantané ------------------------------------------------
        _power("puissance_solaire", "Puissance solaire", "mdi:solar-power-variant",
               lambda e, n: e.powers.solar),
        _power("puissance_reseau_nette", "Puissance réseau nette", "mdi:transmission-tower",
               lambda e, n: e.powers.grid_net),
        _power("puissance_import", "Puissance import", "mdi:transmission-tower-import",
               lambda e, n: e.powers.grid_import),
        _power("puissance_export", "Puissance export", "mdi:transmission-tower-export",
               lambda e, n: e.powers.grid_export),
        _power("puissance_maison", "Puissance maison", "mdi:home-lightning-bolt",
               lambda e, n: e.powers.home),
        _power("puissance_batterie", "Puissance batterie", "mdi:home-battery",
               lambda e, n: e.powers.battery, CONF_BATTERY_POWER),
        _power("batterie_en_charge", "Batterie en charge", "mdi:battery-arrow-up",
               lambda e, n: e.powers.battery_charge, CONF_BATTERY_POWER),
        _power("batterie_en_decharge", "Batterie en décharge", "mdi:battery-arrow-down",
               lambda e, n: e.powers.battery_discharge, CONF_BATTERY_POWER),
        _power("puissance_ve", "Puissance VE", "mdi:ev-station",
               lambda e, n: e.powers.ev, CONF_EV_POWER),
        _power("consommation_maison_hors_ve", "Consommation maison hors VE", "mdi:home",
               lambda e, n: e.powers.home_without_ev, CONF_EV_POWER),
        EMSensorDescription(
            key="batterie_niveau", name="Niveau batterie", value_fn=lambda e, n: e.powers.battery_level,
            requires=CONF_BATTERY_LEVEL, device_class=SensorDeviceClass.BATTERY,
            state_class=SensorStateClass.MEASUREMENT, native_unit_of_measurement=PERCENTAGE,
            decimals=0,
        ),
        EMSensorDescription(
            key="tarif_en_cours", name="Tarif en cours", icon="mdi:clock-outline",
            value_fn=lambda e, n: {"base": "Base", "hp": "HP", "hc": "HC"}[current_tariff(e.settings, n)],
        ),
        EMSensorDescription(
            key="prix_actuel", name="Prix actuel", icon="mdi:currency-eur",
            native_unit_of_measurement=EURO_KWH, decimals=4,
            value_fn=lambda e, n: current_price(e.settings, n),
        ),
        EMSensorDescription(
            key="cout_instantane", name="Coût instantané", icon="mdi:cash-clock",
            native_unit_of_measurement=EURO_H, state_class=SensorStateClass.MEASUREMENT, decimals=3,
            value_fn=lambda e, n: e.powers.grid_import / 1000 * current_price(e.settings, n),
        ),
        _percent("autonomie_instantanee", "Autonomie instantanée", "mdi:leaf",
                 lambda e, n: e.powers.autonomy),
        # ---- Compteurs cumulés (tableau de bord Énergie de HA) ------------
        _counter("compteur_solaire", "Compteur solaire", "mdi:solar-power",
                 lambda e, n: e.totals["solar"]),
        _counter("compteur_import", "Compteur import", "mdi:transmission-tower-import",
                 lambda e, n: e.total_import()),
        _counter("compteur_import_hp", "Compteur import HP", "mdi:transmission-tower-import",
                 lambda e, n: e.totals["import_hp"]),
        _counter("compteur_import_hc", "Compteur import HC", "mdi:transmission-tower-import",
                 lambda e, n: e.totals["import_hc"]),
        _counter("compteur_export", "Compteur export", "mdi:transmission-tower-export",
                 lambda e, n: e.totals["export"]),
        _counter("compteur_maison", "Compteur maison", "mdi:home-lightning-bolt",
                 lambda e, n: e.totals["home"]),
        _counter("compteur_ve", "Compteur VE", "mdi:ev-station",
                 lambda e, n: e.totals["ev"], CONF_EV_POWER),
        _counter("compteur_batterie_charge", "Compteur batterie charge", "mdi:battery-arrow-up",
                 lambda e, n: e.totals["battery_charge"], CONF_BATTERY_POWER),
        _counter("compteur_batterie_decharge", "Compteur batterie décharge", "mdi:battery-arrow-down",
                 lambda e, n: e.totals["battery_discharge"], CONF_BATTERY_POWER),
    ]

    # ---- Jour / mois / année ----------------------------------------------
    for period, (slug, label) in PERIOD_LABELS.items():
        def v(k: str, p: str = period) -> ValueFn:
            return lambda e, n: e.period(p)[k]

        d += [
            _counter(f"solaire_{slug}", f"Solaire {label}", "mdi:solar-power", v("solar")),
            _counter(f"maison_{slug}", f"Maison {label}", "mdi:home-lightning-bolt", v("home")),
            _counter(f"import_{slug}", f"Import {label}", "mdi:transmission-tower-import",
                     lambda e, n, p=period: e.imported(p)),
            _counter(f"import_{slug}_hp", f"Import {label} HP", "mdi:transmission-tower-import",
                     v("import_hp")),
            _counter(f"import_{slug}_hc", f"Import {label} HC", "mdi:transmission-tower-import",
                     v("import_hc")),
            _counter(f"export_{slug}", f"Export {label}", "mdi:transmission-tower-export", v("export")),
            _counter(f"ve_{slug}", f"VE {label}", "mdi:ev-station", v("ev"), CONF_EV_POWER),
            _money(f"cout_reseau_{slug}", f"Coût réseau {label}", "mdi:cash-minus", v("grid_cost")),
            _money(f"revente_{slug}", f"Revente {label}", "mdi:cash-plus", v("resale")),
            _money(f"abonnement_{slug}", f"Abonnement {label}", "mdi:file-document-outline",
                   lambda e, n, p=period: e.subscription(p, n)),
            _money(f"facture_nette_{slug}", f"Facture nette {label}", "mdi:receipt-text",
                   lambda e, n, p=period: e.net_bill(p, n)),
            _money(f"economies_solaire_{slug}", f"Économies solaire {label}", "mdi:piggy-bank",
                   v("savings")),
            _money(f"cout_ve_{slug}", f"Coût VE {label}", "mdi:car-electric",
                   lambda e, n, p=period: e.ev_cost(p), CONF_EV_POWER),
            _percent(f"autonomie_{slug}", f"Autonomie {label}", "mdi:leaf",
                     lambda e, n, p=period: e.autonomy(p)),
            _percent(f"autoconsommation_{slug}", f"Autoconsommation {label}", "mdi:solar-power",
                     lambda e, n, p=period: e.self_consumption(p)),
        ]

    d += [
        _money("projection_facture_mois", "Projection facture mois", "mdi:crystal-ball",
               lambda e, n: e.projection_month(n)),
        _money("projection_facture_annee", "Projection facture année", "mdi:crystal-ball",
               lambda e, n: e.projection_year(n)),
    ]
    return d


SENSORS: list[EMSensorDescription] = _build_descriptions()


async def async_setup_entry(
    hass: HomeAssistant,
    entry: EnergieMaisonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    manager = entry.runtime_data
    async_add_entities(
        EnergieMaisonSensor(manager, desc)
        for desc in SENSORS
        if desc.requires is None or manager.config.get(desc.requires)
    )


class EnergieMaisonSensor(EnergieMaisonEntity, SensorEntity):
    entity_description: EMSensorDescription

    def __init__(self, manager: EnergyManager, description: EMSensorDescription) -> None:
        super().__init__(manager, "sensor", description.key, str(description.name))
        self.entity_description = description
        if description.decimals is not None:
            self._attr_suggested_display_precision = description.decimals

    @property
    def native_value(self) -> Any:
        value = self.entity_description.value_fn(self.manager.engine, dt_util.now())
        if isinstance(value, float) and self.entity_description.decimals is not None:
            return round(value, max(self.entity_description.decimals, 2))
        return value

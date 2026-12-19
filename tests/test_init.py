"""Tests de l'intégration dans Home Assistant."""

from datetime import timedelta

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

from custom_components.energie_maison.const import DOMAIN

SN = "122233344455"


def _envoy(hass: HomeAssistant, solar: float, net: float, batt: float, soc: float, ev: float):
    power = {"device_class": "power", "unit_of_measurement": "kW"}
    hass.states.async_set(f"sensor.envoy_{SN}_current_power_production", solar, power)
    hass.states.async_set(f"sensor.envoy_{SN}_current_net_power_consumption", net, power)
    hass.states.async_set(f"sensor.envoy_{SN}_current_battery_discharge", batt, power)
    hass.states.async_set(f"sensor.envoy_{SN}_battery", soc,
                          {"device_class": "battery", "unit_of_measurement": "%"})
    hass.states.async_set("sensor.borne_ve_puissance", ev,
                          {"device_class": "power", "unit_of_measurement": "W"})


async def _setup(hass: HomeAssistant):
    _envoy(hass, 4.0, -0.5, -1.0, 62, 1500)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    # Les capteurs Envoy sont détectés et proposés par défaut
    defaults = {
        str(k): k.default() for k in result["data_schema"].schema
        if k.default is not None and callable(k.default)
    }
    assert defaults["solar_power"] == f"sensor.envoy_{SN}_current_power_production"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"],
        {
            "solar_power": f"sensor.envoy_{SN}_current_power_production",
            "grid_power": f"sensor.envoy_{SN}_current_net_power_consumption",
            "battery_power": f"sensor.envoy_{SN}_current_battery_discharge",
            "battery_level": f"sensor.envoy_{SN}_battery",
            "ev_power": "sensor.borne_ve_puissance",
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    return result["result"]


async def test_setup_and_states(hass: HomeAssistant) -> None:
    await _setup(hass)

    assert hass.states.get("sensor.energie_puissance_solaire").state == "4000.0"
    assert hass.states.get("sensor.energie_puissance_export").state == "500.0"
    assert hass.states.get("sensor.energie_batterie_en_charge").state == "1000.0"
    # 4000 − 500 − 1000 = 2500 W, dont 1500 W pour la voiture
    assert hass.states.get("sensor.energie_puissance_maison").state == "2500.0"
    assert hass.states.get("sensor.energie_consommation_maison_hors_ve").state == "1000.0"
    assert hass.states.get("sensor.energie_batterie_niveau").state == "62.0"
    assert hass.states.get("sensor.energie_tarif_en_cours").state == "Base"
    assert hass.states.get("number.energie_prix_hp") is not None
    assert hass.states.get("switch.energie_hphc_actif").state == "off"
    assert hass.states.get("time.energie_hc_debut").state == "22:00:00"


async def test_costs_accumulate(hass: HomeAssistant, freezer) -> None:
    await _setup(hass)
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.energie_prix_hp", "value": 0.2},
        blocking=True,
    )
    _envoy(hass, 0, 2.0, 0, 50, 0)  # la nuit : 2 kW achetés au réseau
    await hass.async_block_till_done()
    for _ in range(2):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass, dt_util.utcnow())
        await hass.async_block_till_done()
    imported = float(hass.states.get("sensor.energie_import_jour").state)
    cost = float(hass.states.get("sensor.energie_cout_reseau_jour").state)
    assert imported > 0.2
    assert cost > 0.04
    assert float(hass.states.get("sensor.energie_compteur_import").state) >= imported


async def test_single_instance_and_unload(hass: HomeAssistant) -> None:
    entry = await _setup(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.ABORT
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_reset_button(hass: HomeAssistant, freezer) -> None:
    await _setup(hass)
    freezer.tick(timedelta(minutes=5))
    async_fire_time_changed(hass, dt_util.utcnow())
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.energie_compteur_solaire").state) > 0
    await hass.services.async_call(
        "number", "set_value", {"entity_id": "number.energie_prix_hp", "value": 0.2},
        blocking=True,
    )
    await hass.services.async_call(
        "button", "press", {"entity_id": "button.energie_remise_a_zero_compteurs"},
        blocking=True,
    )
    await hass.async_block_till_done()
    assert float(hass.states.get("sensor.energie_compteur_solaire").state) == 0
    assert float(hass.states.get("sensor.energie_maison_mois").state) == 0
    assert float(hass.states.get("number.energie_prix_hp").state) == 0.2

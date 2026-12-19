"""Lien entre Home Assistant et le moteur de calcul."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime, time, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EVENT_HOMEASSISTANT_STOP,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_BATTERY_INVERT,
    CONF_BATTERY_LEVEL,
    CONF_BATTERY_POWER,
    CONF_EV_POWER,
    CONF_GRID_INVERT,
    CONF_GRID_POWER,
    CONF_SOLAR_POWER,
    DOMAIN,
    SAVE_DELAY,
    STORAGE_VERSION,
    UPDATE_INTERVAL,
)
from .engine import EnergyEngine, Powers, to_watts

_LOGGER = logging.getLogger(__name__)


class EnergyManager:
    """Lit les capteurs sources, alimente le moteur, prévient les entités."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.config: dict[str, Any] = {**entry.data, **entry.options}
        self.engine = EnergyEngine()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[Callable[[], None]] = []

    # ------------------------------------------------------------------
    async def async_setup(self) -> None:
        self.engine = EnergyEngine.from_dict(await self._store.async_load())
        self.engine.update(dt_util.now(), self.read_powers())

        sources = [
            self.config.get(key)
            for key in (
                CONF_SOLAR_POWER,
                CONF_GRID_POWER,
                CONF_BATTERY_POWER,
                CONF_BATTERY_LEVEL,
                CONF_EV_POWER,
            )
            if self.config.get(key)
        ]
        self._unsubs.append(
            async_track_state_change_event(self.hass, sources, self._on_source_change)
        )
        self._unsubs.append(
            async_track_time_interval(
                self.hass, self._on_tick, timedelta(seconds=UPDATE_INTERVAL)
            )
        )
        self._unsubs.append(
            self.hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, self._on_stop)
        )

    async def async_unload(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()
        self.engine.update(dt_util.now())
        await self._store.async_save(self.engine.as_dict())

    # ------------------------------------------------------------------
    def _read_watts(self, key: str, invert: bool = False) -> float:
        entity_id = self.config.get(key)
        if not entity_id:
            return 0.0
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            return 0.0
        try:
            value = float(state.state)
        except ValueError:
            return 0.0
        value = to_watts(value, state.attributes.get("unit_of_measurement"))
        return -value if invert else value

    def _read_level(self) -> float | None:
        entity_id = self.config.get(CONF_BATTERY_LEVEL)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        try:
            return float(state.state)
        except ValueError:
            return None

    def read_powers(self) -> Powers:
        return Powers(
            solar=max(self._read_watts(CONF_SOLAR_POWER), 0.0),
            grid_net=self._read_watts(
                CONF_GRID_POWER, self.config.get(CONF_GRID_INVERT, False)
            ),
            battery=self._read_watts(
                CONF_BATTERY_POWER, self.config.get(CONF_BATTERY_INVERT, False)
            ),
            ev=max(self._read_watts(CONF_EV_POWER), 0.0),
            battery_level=self._read_level(),
        )

    # ------------------------------------------------------------------
    @callback
    def _refresh(self, now: datetime | None = None) -> None:
        self.engine.update(now or dt_util.now(), self.read_powers())
        self._store.async_delay_save(self.engine.as_dict, SAVE_DELAY)
        for listener in list(self._listeners):
            listener()

    @callback
    def _on_source_change(self, event: Event) -> None:
        self._refresh()

    @callback
    def _on_tick(self, now: datetime) -> None:
        self._refresh()

    async def _on_stop(self, event: Event) -> None:
        self.engine.update(dt_util.now())
        await self._store.async_save(self.engine.as_dict())

    # ------------------------------------------------------------------
    @callback
    def add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return remove

    @callback
    def set_setting(self, name: str, value: float | bool | time) -> None:
        """Modifie un réglage du contrat. L'énergie déjà consommée garde
        le prix d'avant : seul ce qui suit est compté au nouveau prix."""
        now = dt_util.now()
        self.engine.update(now)  # clôture l'intervalle au prix précédent
        setattr(self.engine.settings, name, value)
        self._refresh(now)

    @callback
    def reset_counters(self) -> None:
        """Repart de zéro (ex. après correction d'un capteur source)."""
        now = dt_util.now()
        self.engine.reset_counters(now)
        _LOGGER.warning("Énergie Maison : compteurs remis à zéro")
        self._refresh(now)

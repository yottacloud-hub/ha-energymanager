"""Moteur de calcul d'Énergie Maison.

Ce module ne dépend pas de Home Assistant : il reçoit des puissances
instantanées (W), les intègre en énergie (kWh) et cumule les coûts
au prix en vigueur au moment de la consommation.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass, field
from datetime import datetime, time
from typing import Any

# Au-delà de cet écart entre deux mesures (ex. redémarrage de HA),
# on n'intègre pas : on ne sait pas ce qui s'est passé entre-temps.
MAX_GAP_SECONDS = 600

# Seuil sous lequel une puissance est considérée comme nulle (bruit de mesure).
NOISE_W = 0.0

TARIFF_BASE = "base"
TARIFF_HP = "hp"
TARIFF_HC = "hc"

PERIODS = ("day", "month", "year")

# Énergies (kWh) cumulées par période et au total
ENERGY_KEYS = (
    "solar",
    "import_hp",
    "import_hc",
    "export",
    "home",
    "ev",
    "battery_charge",
    "battery_discharge",
    "self_consumed",
)
# Montants (€) cumulés par période, au prix du moment
MONEY_KEYS = ("grid_cost", "resale", "savings")


@dataclass
class Settings:
    """Contrat d'électricité saisi par l'utilisateur."""

    price_hp: float = 0.0  # €/kWh (ou prix Base si HP/HC désactivé)
    price_hc: float = 0.0  # €/kWh
    price_resale: float = 0.0  # €/kWh
    subscription_monthly: float = 0.0  # € TTC / mois
    hphc_enabled: bool = False
    hc_start: time = time(22, 0)
    hc_end: time = time(6, 0)

    def as_dict(self) -> dict[str, Any]:
        return {
            "price_hp": self.price_hp,
            "price_hc": self.price_hc,
            "price_resale": self.price_resale,
            "subscription_monthly": self.subscription_monthly,
            "hphc_enabled": self.hphc_enabled,
            "hc_start": self.hc_start.strftime("%H:%M:%S"),
            "hc_end": self.hc_end.strftime("%H:%M:%S"),
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> Settings:
        s = cls()
        if not data:
            return s
        for key in ("price_hp", "price_hc", "price_resale", "subscription_monthly"):
            if key in data:
                setattr(s, key, float(data[key]))
        s.hphc_enabled = bool(data.get("hphc_enabled", s.hphc_enabled))
        for key in ("hc_start", "hc_end"):
            if data.get(key):
                setattr(s, key, time.fromisoformat(data[key]))
        return s


@dataclass
class Powers:
    """Puissances instantanées, en W, après normalisation."""

    solar: float = 0.0
    grid_net: float = 0.0  # + achat au réseau / − injection
    battery: float = 0.0  # + décharge (alimente la maison) / − charge
    ev: float = 0.0
    battery_level: float | None = None

    @property
    def grid_import(self) -> float:
        return max(self.grid_net, 0.0)

    @property
    def grid_export(self) -> float:
        return max(-self.grid_net, 0.0)

    @property
    def battery_charge(self) -> float:
        return max(-self.battery, 0.0)

    @property
    def battery_discharge(self) -> float:
        return max(self.battery, 0.0)

    @property
    def home(self) -> float:
        """Conso réelle = solaire + réseau net + batterie (VE inclus)."""
        return max(self.solar + self.grid_net + self.battery, 0.0)

    @property
    def home_without_ev(self) -> float:
        return max(self.home - self.ev, 0.0)

    @property
    def autonomy(self) -> float:
        """Part de la conso maison qui ne vient pas du réseau (%)."""
        home = self.home
        if home <= 0:
            return 100.0
        return max(0.0, min(100.0, (1 - self.grid_import / home) * 100))


def to_watts(value: float, unit: str | None) -> float:
    """Convertit une puissance en W selon son unité."""
    if unit is None:
        return value
    u = unit.strip()
    if u == "kW":
        return value * 1000
    if u == "MW":
        return value * 1_000_000
    return value


def current_tariff(settings: Settings, now: datetime) -> str:
    """Retourne base, hp ou hc selon l'heure locale."""
    if not settings.hphc_enabled:
        return TARIFF_BASE
    t = now.time().replace(tzinfo=None)
    start, end = settings.hc_start, settings.hc_end
    if start == end:
        return TARIFF_HP
    if start < end:
        in_hc = start <= t < end
    else:  # plage qui passe minuit (ex. 22:00 → 06:00)
        in_hc = t >= start or t < end
    return TARIFF_HC if in_hc else TARIFF_HP


def current_price(settings: Settings, now: datetime) -> float:
    if current_tariff(settings, now) == TARIFF_HC:
        return settings.price_hc
    return settings.price_hp


def days_in_month(now: datetime) -> int:
    return calendar.monthrange(now.year, now.month)[1]


def days_in_year(now: datetime) -> int:
    return 366 if calendar.isleap(now.year) else 365


def _period_key(period: str, now: datetime) -> str:
    if period == "day":
        return now.strftime("%Y-%m-%d")
    if period == "month":
        return now.strftime("%Y-%m")
    return now.strftime("%Y")


def _empty_bucket() -> dict[str, float]:
    return {k: 0.0 for k in (*ENERGY_KEYS, *MONEY_KEYS)}


@dataclass
class EnergyEngine:
    """Intègre les puissances et tient les compteurs jour / mois / année."""

    settings: Settings = field(default_factory=Settings)
    powers: Powers = field(default_factory=Powers)
    totals: dict[str, float] = field(
        default_factory=lambda: {k: 0.0 for k in ENERGY_KEYS}
    )
    periods: dict[str, dict[str, Any]] = field(default_factory=dict)
    last_update: datetime | None = None

    # ------------------------------------------------------------------
    # Persistance
    # ------------------------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        return {
            "settings": self.settings.as_dict(),
            "totals": dict(self.totals),
            "periods": {
                p: {"key": b["key"], "values": dict(b["values"])}
                for p, b in self.periods.items()
            },
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> EnergyEngine:
        engine = cls()
        if not data:
            return engine
        engine.settings = Settings.from_dict(data.get("settings"))
        for k, v in (data.get("totals") or {}).items():
            if k in engine.totals:
                engine.totals[k] = float(v)
        for p, b in (data.get("periods") or {}).items():
            if p not in PERIODS:
                continue
            bucket = _empty_bucket()
            for k, v in (b.get("values") or {}).items():
                if k in bucket:
                    bucket[k] = float(v)
            engine.periods[p] = {"key": b.get("key"), "values": bucket}
        return engine

    def reset_counters(self, now: datetime) -> None:
        """Remet tous les compteurs (kWh et €) à zéro. Les réglages du
        contrat sont conservés."""
        self.totals = {k: 0.0 for k in ENERGY_KEYS}
        self.periods = {}
        self.roll_periods(now)
        self.last_update = now

    # ------------------------------------------------------------------
    # Périodes
    # ------------------------------------------------------------------
    def roll_periods(self, now: datetime) -> None:
        """Remet à zéro les périodes terminées (minuit, 1er du mois, 1er janvier)."""
        for p in PERIODS:
            key = _period_key(p, now)
            bucket = self.periods.get(p)
            if bucket is None or bucket["key"] != key:
                self.periods[p] = {"key": key, "values": _empty_bucket()}

    def period(self, period: str) -> dict[str, float]:
        bucket = self.periods.get(period)
        return bucket["values"] if bucket else _empty_bucket()

    # ------------------------------------------------------------------
    # Intégration
    # ------------------------------------------------------------------
    def update(self, now: datetime, powers: Powers | None = None) -> None:
        """Intègre l'énergie depuis la dernière mesure, puis enregistre les
        nouvelles puissances (méthode « à gauche » : la puissance précédente
        est considérée constante jusqu'à maintenant)."""
        self.roll_periods(now)
        if self.last_update is not None:
            dt = (now - self.last_update).total_seconds()
            if 0 < dt <= MAX_GAP_SECONDS:
                self._integrate(dt / 3600, now)
        self.last_update = now
        if powers is not None:
            self.powers = powers

    def _integrate(self, hours: float, now: datetime) -> None:
        p = self.powers
        kwh = {
            "solar": p.solar * hours / 1000,
            "export": p.grid_export * hours / 1000,
            "home": p.home * hours / 1000,
            "ev": p.ev * hours / 1000,
            "battery_charge": p.battery_charge * hours / 1000,
            "battery_discharge": p.battery_discharge * hours / 1000,
        }
        imported = p.grid_import * hours / 1000
        tariff = current_tariff(self.settings, now)
        kwh["import_hc" if tariff == TARIFF_HC else "import_hp"] = imported
        kwh["self_consumed"] = max(kwh["home"] - imported, 0.0)

        price = current_price(self.settings, now)
        money = {
            "grid_cost": imported * price,
            "resale": kwh["export"] * self.settings.price_resale,
            # Ce qu'on aurait payé au réseau pour l'énergie non achetée,
            # plus ce que rapporte la revente.
            "savings": kwh["self_consumed"] * price
            + kwh["export"] * self.settings.price_resale,
        }

        for k, v in kwh.items():
            self.totals[k] += v
        for bucket in self.periods.values():
            values = bucket["values"]
            for k, v in kwh.items():
                values[k] += v
            for k, v in money.items():
                values[k] += v

    # ------------------------------------------------------------------
    # Valeurs dérivées
    # ------------------------------------------------------------------
    def total_import(self) -> float:
        return self.totals["import_hp"] + self.totals["import_hc"]

    def imported(self, period: str) -> float:
        v = self.period(period)
        return v["import_hp"] + v["import_hc"]

    def subscription(self, period: str, now: datetime) -> float:
        monthly = self.settings.subscription_monthly
        if period == "day":
            return monthly * 12 / days_in_year(now)
        if period == "month":
            return monthly
        return monthly * now.month  # depuis le 1er janvier

    def net_bill(self, period: str, now: datetime) -> float:
        v = self.period(period)
        return v["grid_cost"] + self.subscription(period, now) - v["resale"]

    def autonomy(self, period: str) -> float | None:
        home = self.period(period)["home"]
        if home <= 0:
            return None
        return max(0.0, min(100.0, (1 - self.imported(period) / home) * 100))

    def self_consumption(self, period: str) -> float | None:
        v = self.period(period)
        if v["solar"] <= 0:
            return None
        return max(0.0, min(100.0, (1 - v["export"] / v["solar"]) * 100))

    def ev_cost(self, period: str) -> float:
        """Part de l'achat réseau imputable à la voiture, au prorata."""
        v = self.period(period)
        if v["home"] <= 0:
            return 0.0
        return v["ev"] * v["grid_cost"] / v["home"]

    def projection_month(self, now: datetime) -> float | None:
        elapsed = now.day - 1 + (now.hour * 60 + now.minute) / 1440
        if elapsed < 0.25:
            return None
        v = self.period("month")
        variable = v["grid_cost"] - v["resale"]
        return variable / elapsed * days_in_month(now) + self.settings.subscription_monthly

    def projection_year(self, now: datetime) -> float | None:
        day = now.timetuple().tm_yday
        elapsed = day - 1 + (now.hour * 60 + now.minute) / 1440
        if elapsed < 1:
            return None
        v = self.period("year")
        variable = v["grid_cost"] - v["resale"]
        return variable / elapsed * days_in_year(now) + self.settings.subscription_monthly * 12

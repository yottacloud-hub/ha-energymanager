"""Tests du moteur de calcul (sans Home Assistant)."""

from datetime import datetime, time, timedelta

import pytest

from custom_components.energie_maison.engine import (
    EnergyEngine,
    Powers,
    Settings,
    current_tariff,
    to_watts,
)

T0 = datetime(2026, 3, 10, 12, 0)


def hphc(**kw) -> Settings:
    return Settings(price_hp=0.25, price_hc=0.18, price_resale=0.10, subscription_monthly=15,
                    hphc_enabled=True, hc_start=time(22, 0), hc_end=time(6, 0), **kw)


def run(e: EnergyEngine, start: datetime, minutes: int) -> datetime:
    """Avance le temps par pas de 5 min (comme les mises à jour de HA)."""
    t = start
    for _ in range(minutes // 5):
        t += timedelta(minutes=5)
        e.update(t)
    return t


def test_units():
    assert to_watts(1.5, "kW") == 1500
    assert to_watts(800, "W") == 800
    assert to_watts(800, None) == 800


def test_derived_powers():
    p = Powers(solar=3000, grid_net=-500, battery=-1000, ev=0)
    assert p.home == 1500  # 3000 produit − 500 revendus − 1000 en batterie
    assert p.grid_export == 500 and p.grid_import == 0
    assert p.battery_charge == 1000 and p.battery_discharge == 0
    assert p.autonomy == 100
    p = Powers(solar=0, grid_net=2000, battery=500, ev=1800)
    assert p.home == 2500
    assert p.home_without_ev == 700
    assert p.autonomy == pytest.approx(20)


@pytest.mark.parametrize(
    ("hour", "expected"),
    [(23, "hc"), (3, "hc"), (6, "hp"), (12, "hp"), (22, "hc"), (21, "hp")],
)
def test_tariff_overnight(hour, expected):
    assert current_tariff(hphc(), T0.replace(hour=hour)) == expected


def test_tariff_daytime_and_base():
    s = hphc()
    s.hc_start, s.hc_end = time(12, 30), time(14, 0)
    assert current_tariff(s, T0.replace(hour=13)) == "hc"
    assert current_tariff(s, T0.replace(hour=15)) == "hp"
    s.hphc_enabled = False
    assert current_tariff(s, T0.replace(hour=13)) == "base"


def test_integration_and_costs():
    e = EnergyEngine(settings=hphc())
    e.update(T0, Powers(solar=0, grid_net=2000))
    e.update(T0 + timedelta(minutes=5))  # 2 kW × 5 min
    e.update(T0 + timedelta(minutes=10))
    day = e.period("day")
    assert day["import_hp"] == pytest.approx(2 * 10 / 60)
    assert day["grid_cost"] == pytest.approx(2 * 10 / 60 * 0.25)
    assert e.totals["home"] == pytest.approx(2 * 10 / 60)


def test_price_change_keeps_history():
    """Un changement de prix ne recalcule pas ce qui a déjà été consommé."""
    e = EnergyEngine(settings=hphc())
    e.update(T0, Powers(grid_net=1000))
    t = run(e, T0, 60)
    e.settings.price_hp = 0.50
    run(e, t, 60)
    assert e.period("day")["grid_cost"] == pytest.approx(0.25 + 0.50)


def test_hc_import_split():
    e = EnergyEngine(settings=hphc())
    start = T0.replace(hour=23)
    e.update(start, Powers(grid_net=1000))
    run(e, start, 30)
    assert e.period("day")["import_hc"] == pytest.approx(0.5)
    assert e.period("day")["import_hp"] == 0
    assert e.period("day")["grid_cost"] == pytest.approx(0.5 * 0.18)


def test_savings_and_resale():
    e = EnergyEngine(settings=hphc())
    e.update(T0, Powers(solar=3000, grid_net=-1000))  # maison 2 kW, revente 1 kW
    run(e, T0, 60)
    m = e.period("month")
    assert m["resale"] == pytest.approx(0.10)
    assert m["savings"] == pytest.approx(2 * 0.25 + 0.10)
    assert e.self_consumption("month") == pytest.approx(100 * 2 / 3)
    assert e.autonomy("month") == 100


def test_gap_is_not_integrated():
    e = EnergyEngine()
    e.update(T0, Powers(solar=5000))
    e.update(T0 + timedelta(hours=3))  # HA arrêté 3 h
    assert e.totals["solar"] == 0


def test_period_rollover():
    e = EnergyEngine(settings=hphc())
    e.update(datetime(2026, 1, 31, 23, 55), Powers(grid_net=1200))
    e.update(datetime(2026, 1, 31, 23, 59))
    assert e.period("day")["home"] > 0
    e.update(datetime(2026, 2, 1, 0, 1))
    assert e.period("month")["home"] == pytest.approx(1.2 * 2 / 60)
    assert e.period("year")["home"] == pytest.approx(1.2 * 6 / 60)
    assert e.totals["home"] == pytest.approx(1.2 * 6 / 60)


def test_bill_and_projection():
    e = EnergyEngine(settings=hphc())
    now = datetime(2026, 4, 11, 0, 0)  # 10 jours écoulés sur 30
    e.roll_periods(now)
    e.period("month")["grid_cost"] = 20.0
    e.period("month")["resale"] = 5.0
    assert e.net_bill("month", now) == pytest.approx(30)
    assert e.projection_month(now) == pytest.approx(15 / 10 * 30 + 15)
    assert e.subscription("year", now) == 60


def test_persistence_roundtrip():
    e = EnergyEngine(settings=hphc())
    e.update(T0, Powers(solar=1000, grid_net=500, ev=300))
    e.update(T0 + timedelta(minutes=5))
    clone = EnergyEngine.from_dict(e.as_dict())
    assert clone.totals == e.totals
    assert clone.period("day") == e.period("day")
    assert clone.settings == e.settings


def test_reset_counters_keeps_settings():
    e = EnergyEngine(settings=hphc())
    e.update(T0, Powers(solar=2000, grid_net=500))
    run(e, T0, 30)
    assert e.totals["solar"] > 0
    e.reset_counters(T0 + timedelta(minutes=30))
    assert all(v == 0 for v in e.totals.values())
    assert all(v == 0 for v in e.period("month").values())
    assert e.settings.price_hp == 0.25
    run(e, T0 + timedelta(minutes=30), 5)
    assert e.totals["solar"] == pytest.approx(2 * 5 / 60)

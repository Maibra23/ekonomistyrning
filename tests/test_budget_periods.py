"""Monthly resultatbudget, accruals, prepayments and period grouping."""
from __future__ import annotations

import pandas as pd
import pytest

from utils.budget import (
    MONTHS,
    PERIODISERING_POSTS,
    SEASON_PROFILES,
    aggregate_periods,
    build_balansbudget,
    build_likviditetsbudget,
    build_manadsbudget,
    build_manadsresultat,
    build_periodisering,
    build_resultatbudget,
    opening_key_ratios,
)

_COSTS = dict(personal=2_400_000.0, lokal=600_000.0, ovriga=360_000.0, finansiella=120_000.0)


def _frames(season=SEASON_PROFILES["Julhandel"], **cash_kw):
    res = build_manadsresultat(
        forsaljning=12_000_000.0, rorliga=4_800_000.0, avskrivningar=480_000.0,
        skatt=300_000.0, season=season, **_COSTS,
    )
    kassa = build_manadsbudget(
        forsaljning=12_000_000.0, inkop=4_800_000.0, skatt=300_000.0, season=season,
        kundfordringar_dagar=45, leverantorsskulder_dagar=30,
        ib_kundfordringar=900_000.0, ib_leverantorsskulder=300_000.0,
        opening_cash=500_000.0, investering=400_000.0, investering_manad=5,
        finansiering=200_000.0, finansiering_manad=2, **_COSTS, **cash_kw,
    )
    return res, kassa


def test_monthly_result_follows_the_season_and_sums_to_the_year():
    res, _ = _frames()
    annual = build_resultatbudget(
        {"Försäljning": 12_000_000.0},
        {"Rörliga kostnader": 4_800_000.0, "Personalkostnader": 2_400_000.0,
         "Lokalkostnader": 600_000.0, "Avskrivningar": 480_000.0,
         "Övriga kostnader": 360_000.0, "Finansiella kostnader": 120_000.0},
    )
    before_tax = float(annual.loc[annual["Post"] == "Resultat före skatt", "Belopp"].iloc[0])
    assert res.loc["Resultat", "Totalt"] == pytest.approx(before_tax - 300_000.0)
    # December carries 18 % of the Julhandel sales, January 6 %.
    assert res.loc["Försäljning", "Dec"] == pytest.approx(12_000_000 * 0.18)
    assert res.loc["Resultat", "Dec"] > res.loc["Resultat", "Jan"]


@pytest.mark.parametrize("cash_kw", [{}, {"lokal_forskott": True, "forutbetalt": 120_000.0}])
def test_bridge_adds_up_every_month(cash_kw):
    res, kassa = _frames(**cash_kw)
    bridge = build_periodisering(res, kassa)
    assert tuple(bridge.index) == PERIODISERING_POSTS
    effects = bridge.loc[list(PERIODISERING_POSTS[:-1])].sum()
    for col in [*MONTHS, "Totalt"]:
        assert effects[col] == pytest.approx(bridge.loc["Kassaflöde från rörelsen", col])
    # Depreciation is a cost without a payment: +40 000 every month.
    assert bridge.loc["Avskrivningar: kostnad utan utbetalning", "Mar"] == pytest.approx(40_000.0)


def test_prepayments_move_cash_not_the_year_total():
    _, plain = _frames()
    _, prepaid = _frames(lokal_forskott=True, forutbetalt=120_000.0)
    # Premises 600 000 a year: a quarter (150 000) in Jan, Apr, Jul and Okt.
    assert prepaid.loc["Lokalkostnader", "Jan"] == pytest.approx(-150_000.0)
    assert prepaid.loc["Lokalkostnader", "Feb"] == pytest.approx(0.0)
    assert prepaid.loc["Lokalkostnader", "Okt"] == pytest.approx(-150_000.0)
    # 120 000 of the other costs paid in January, the remaining 240 000 evenly.
    assert prepaid.loc["Övriga kostnader", "Jan"] == pytest.approx(-120_000.0 - 20_000.0)
    assert prepaid.loc["Övriga kostnader", "Feb"] == pytest.approx(-20_000.0)
    assert prepaid.loc["Likvida medel UB", "Dec"] == pytest.approx(plain.loc["Likvida medel UB", "Dec"])
    res, _ = _frames()
    bridge = build_periodisering(res, prepaid)
    assert bridge.loc["Förutbetalda kostnader", "Jan"] < 0
    assert bridge.loc["Förutbetalda kostnader", "Totalt"] == pytest.approx(0.0)


def test_prepaid_is_capped_at_the_other_costs():
    _, capped = _frames(forutbetalt=10_000_000.0)
    assert capped.loc["Övriga kostnader", "Jan"] == pytest.approx(-360_000.0)
    assert capped.loc["Övriga kostnader", "Feb"] == pytest.approx(0.0)


def test_quarters_sum_flows_and_keep_balances():
    _, kassa = _frames()
    q = aggregate_periods(kassa, "Kvartal")
    assert list(q.columns) == ["Kv 1", "Kv 2", "Kv 3", "Kv 4"]
    assert q.loc["Nettoflöde"].sum() == pytest.approx(kassa.loc["Nettoflöde", "Totalt"])
    assert q.loc["Likvida medel IB", "Kv 2"] == pytest.approx(kassa.loc["Likvida medel IB", "Apr"])
    assert q.loc["Likvida medel UB", "Kv 2"] == pytest.approx(kassa.loc["Likvida medel UB", "Jun"])
    year = aggregate_periods(kassa, "Helår")
    assert year.loc["Likvida medel UB", "Helår"] == pytest.approx(kassa.loc["Likvida medel UB", "Dec"])
    assert year.loc["Likvida medel IB", "Helår"] == pytest.approx(500_000.0)
    assert list(aggregate_periods(kassa, "Månad").columns) == list(MONTHS)
    with pytest.raises(ValueError):
        aggregate_periods(kassa, "Vecka")


def test_opening_key_ratios_use_the_opening_balance():
    resultat = build_resultatbudget({"Försäljning": 1_000_000.0}, {"Rörliga kostnader": 400_000.0})
    likviditet = build_likviditetsbudget(resultat, 100_000.0, 30, 30, 30, 0, 0, 0, 0)
    opening = {
        "Anläggningstillgångar": 600_000.0, "Lager": 100_000.0, "Kundfordringar": 200_000.0,
        "Likvida medel": 100_000.0, "Eget kapital": 500_000.0,
        "Långsiktiga skulder": 300_000.0, "Leverantörsskulder": 200_000.0,
    }
    balans = build_balansbudget(opening, resultat, likviditet, {})
    ratios = opening_key_ratios(balans)
    assert ratios["soliditet"] == pytest.approx(0.5)
    assert ratios["balanslikviditet"] == pytest.approx(2.0)
    assert ratios["kassalikviditet"] == pytest.approx(1.5)
    assert isinstance(balans, pd.DataFrame)

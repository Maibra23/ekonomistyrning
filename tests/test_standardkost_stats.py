"""OLS cost split, high-low and control charts (utils.standardkost)."""
from __future__ import annotations

import numpy as np
import pytest

from utils.standardkost import (
    control_signals,
    ewma_chart,
    high_low_split,
    individuals_chart,
    ols_cost_split,
)


def test_ols_recovers_fixed_and_variable_parts():
    hours = [100, 120, 140, 160, 180, 200]
    cost = [50_000 + 80 * h for h in hours]
    fit = ols_cost_split(hours, cost)
    assert fit["a"] == pytest.approx(50_000)
    assert fit["b"][0] == pytest.approx(80)
    assert fit["r2"] == pytest.approx(1.0)
    assert fit["n"] == 6


def test_ols_with_noise_reports_fit_and_significance():
    rng = np.random.default_rng(1)
    hours = np.linspace(400, 900, 24)
    cost = 120_000 + 95 * hours + rng.normal(0, 4_000, hours.size)
    fit = ols_cost_split(hours, cost)
    assert 0.8 < fit["r2"] < 1.0
    assert fit["p_b"][0] < 0.001
    assert sum(fit["residuals"]) == pytest.approx(0.0, abs=1e-6)


def test_ols_multiple_drivers():
    hours = [100, 150, 120, 200, 170, 130, 190, 110]
    setups = [5, 4, 8, 6, 9, 3, 7, 6]
    cost = [20_000 + 50 * h + 1_000 * s for h, s in zip(hours, setups, strict=True)]
    fit = ols_cost_split(list(zip(hours, setups, strict=True)), cost)
    assert fit["a"] == pytest.approx(20_000)
    assert fit["b"] == pytest.approx([50, 1_000])


def test_ols_rejects_too_few_or_constant_data():
    with pytest.raises(ValueError):
        ols_cost_split([1, 2], [3, 4])
    with pytest.raises(ValueError):
        ols_cost_split([5, 5, 5, 5], [1, 2, 3, 4])


def test_high_low_uses_the_extreme_activity_points():
    hours = [150, 100, 200, 180]
    cost = [64_000, 60_000, 72_000, 70_000]
    hl = high_low_split(hours, cost)
    assert hl["low"] == 1 and hl["high"] == 2
    assert hl["b"] == pytest.approx(120)
    assert hl["a"] == pytest.approx(48_000)


def test_individuals_chart_sigma_from_moving_range():
    values = [0, 10, 0, 10, 0, 10]
    chart = individuals_chart(values, baseline=6, k=3)
    assert chart["sigma"] == pytest.approx(10 / 1.128)
    assert chart["ucl"][0] == pytest.approx(3 * 10 / 1.128)
    assert chart["lcl"][0] == pytest.approx(-3 * 10 / 1.128)


def test_point_outside_limits_is_flagged():
    values = [1, -1, 2, -2, 1, -1, 2, -2, 40]
    chart = individuals_chart(values, baseline=8, k=3)
    signals = control_signals(chart)
    assert signals == [{"index": 8, "rule": "utanför", "side": "ofördelaktig"}]


def test_seven_unfavourable_in_a_row_is_flagged():
    values = [3, -2, 1, -3, 2, -1, 1, 2, 1, 3, 2, 1, 2]
    chart = individuals_chart(values, baseline=6, k=3)
    signals = control_signals(chart)
    # The run of positives starts at index 6; the 7th positive is index 12.
    assert [s["index"] for s in signals] == [12]
    assert signals[0]["rule"] == "serie" and signals[0]["side"] == "ofördelaktig"


def test_ewma_catches_a_small_lasting_shift_the_x_chart_misses():
    rng = np.random.default_rng(7)
    noise = rng.normal(0, 1_000, 30)
    values = list(noise[:15]) + list(noise[15:] + 1_200)
    x_chart = individuals_chart(values, baseline=15, k=3)
    ewma = ewma_chart(values, baseline=15, k=3, lam=0.2)
    out_x = [s for s in control_signals(x_chart, run=99) if s["rule"] == "utanför"]
    out_ewma = [s for s in control_signals(ewma, run=99) if s["rule"] == "utanför"]
    assert len(out_ewma) > len(out_x)
    # EWMA limits widen from the first period towards the steady state.
    assert ewma["ucl"][0] < ewma["ucl"][-1]


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

from pathlib import Path  # noqa: E402

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

_PAGE = str(Path(__file__).resolve().parent.parent / "pages/4_Standardkostnadsanalys.py")


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)


def _page(**state) -> AppTest:
    at = AppTest.from_file(_PAGE, default_timeout=120)
    for key, value in state.items():
        at.session_state[key] = value
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


@pytest.mark.usefixtures("offline")
def test_default_page_flags_the_creeping_shift():
    at = _page()
    tabs = [tab.label for tab in at.tabs]
    assert "Fast eller rörlig? (regression)" in tabs
    assert "Utreda eller inte? (styrdiagram)" in tabs
    # The default series ends with seven unfavourable variances in a row.
    assert any("Utred perioderna" in w.value for w in at.warning)


@pytest.mark.usefixtures("offline")
@pytest.mark.parametrize(
    "state",
    [
        {"sk_chart_total": "Ring", "sk_chart_items": "Standard mot verkligt",
         "sk_chart_ols": "Residualer", "sk_spc_kind": "EWMA", "sk_spc_sigma": "±2σ"},
        {"sk_ols_use_x2": True, "sk_chart_ols": "Spridningsdiagram"},
    ],
)
def test_every_chart_alternative_renders(state):
    _page(**state)


@pytest.mark.usefixtures("offline")
def test_regression_feeds_the_fixed_overhead_budget_and_rate():
    at = _page()
    at.button(key="sk_ols_to_fast").click().run()
    assert not at.exception, [e.message for e in at.exception]
    assert 150_000 < at.session_state["fast_budget"] < 210_000
    at.button(key="sk_ols_to_rate").click().run()
    items = at.session_state["sk_items_df"]
    rate = float(items.loc[items["Kostnadsslag"] == "Rörliga omkostnader", "Standardpris (kr/enhet)"].iloc[0])
    # One driver: set-ups move with machine hours, so their cost lands in b
    # (about 141 kr per hour against 90 with both drivers).
    assert 120 < rate < 160

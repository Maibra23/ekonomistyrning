"""Flow diagrams and formula chains (utils.flows) for any company state."""
from __future__ import annotations

import pytest

from utils.flows import (
    abc_chain,
    abc_flow,
    chain_html,
    contribution_chain,
    contribution_flow,
    selfcost_chain,
    selfcost_flow,
)


def _sankey(fig):
    trace = fig.data[0]
    labels = [label.split("<br>")[0] for label in trace.node.label]
    links = list(zip(trace.link.source, trace.link.target, trace.link.value, strict=True))
    return labels, links


def _balance(labels, links):
    """In- and outflow per node, by label."""
    inflow = dict.fromkeys(labels, 0.0)
    outflow = dict.fromkeys(labels, 0.0)
    for s, d, v in links:
        outflow[labels[s]] += v
        inflow[labels[d]] += v
    return inflow, outflow


# ---------------------------------------------------------------------------
# Självkostnad
# ---------------------------------------------------------------------------


def test_selfcost_flow_builds_up_to_price():
    # README example: DM 850, DL 320, MO 25 %, TO 80 %, AO 12 %, FO 8 %, 15 %.
    dm, dl = 850.0, 320.0
    mo, to = dm * 0.25, dl * 0.80
    tvk = dm + mo + dl + to
    ao, fo = tvk * 0.12, tvk * 0.08
    sk = tvk + ao + fo
    fig = selfcost_flow(dm, mo, dl, to, ao, fo, sk * 0.15)
    labels, links = _sankey(fig)
    inflow, outflow = _balance(labels, links)
    assert inflow["Tillverkningskostnad"] == pytest.approx(tvk)
    assert inflow["Självkostnad"] == pytest.approx(sk) == pytest.approx(1966.20, abs=0.01)
    assert inflow["Pris"] == pytest.approx(2261.13, abs=0.01)


def test_selfcost_flow_leaves_out_zero_parts():
    fig = selfcost_flow(500.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
    labels, _ = _sankey(fig)
    assert "Direkt lön" not in labels and "Vinst" not in labels
    assert "Direkt material" in labels


def test_selfcost_flow_with_nothing_to_draw_is_none():
    assert selfcost_flow(0, 0, 0, 0, 0, 0, 0) is None


# ---------------------------------------------------------------------------
# Bidrag
# ---------------------------------------------------------------------------


def test_contribution_flow_profit():
    labels, links = _sankey(contribution_flow(1_000_000, 600_000, 300_000))
    inflow, outflow = _balance(labels, links)
    assert outflow["Intäkter"] == pytest.approx(1_000_000)
    assert inflow["Vinst"] == pytest.approx(100_000)
    assert "Förlust" not in labels


def test_contribution_flow_loss_shows_red_source_for_uncovered_fixed_costs():
    labels, links = _sankey(contribution_flow(1_000_000, 800_000, 300_000))
    inflow, outflow = _balance(labels, links)
    assert outflow["Förlust"] == pytest.approx(100_000)
    assert inflow["Fasta kostnader"] == pytest.approx(300_000)
    assert "Vinst" not in labels


def test_contribution_flow_negative_margin():
    labels, links = _sankey(contribution_flow(500_000, 700_000, 200_000))
    inflow, outflow = _balance(labels, links)
    assert outflow["Negativt täckningsbidrag"] == pytest.approx(200_000)
    assert inflow["Rörliga kostnader"] == pytest.approx(700_000)
    assert outflow["Förlust"] == pytest.approx(200_000)
    assert "Täckningsbidrag" not in labels


def test_contribution_flow_break_even_has_neither_profit_nor_loss():
    labels, _ = _sankey(contribution_flow(1_000_000, 600_000, 400_000))
    assert "Vinst" not in labels and "Förlust" not in labels


# ---------------------------------------------------------------------------
# ABC
# ---------------------------------------------------------------------------


def test_abc_flow_routes_resources_through_activities_to_products():
    activities = [
        {"name": "Ordrar", "total_cost": 100_000.0},
        {"name": "Ställ", "total_cost": 50_000.0},
    ]
    allocation = {"A": {"Ordrar": 60_000.0, "Ställ": 20_000.0}, "B": {"Ordrar": 40_000.0, "Ställ": 20_000.0}}
    labels, links = _sankey(abc_flow(activities, allocation, {"A": 10_000.0, "B": 5_000.0}))
    inflow, outflow = _balance(labels, links)
    assert outflow["Resurser (omkostnader)"] == pytest.approx(150_000)
    assert inflow["A"] == pytest.approx(90_000)
    assert inflow["B"] == pytest.approx(65_000)
    # Ställ allocates 40 000 of its 50 000.
    assert inflow["Ej fördelat"] == pytest.approx(10_000)


# ---------------------------------------------------------------------------
# Formula chains
# ---------------------------------------------------------------------------


def test_selfcost_chain_shows_every_step_with_numbers():
    out = selfcost_chain(850, 320, 25, 80, 12, 8, 15)
    for text in ("Tillverkningskostnad", "Självkostnad", "Pris", "1 966,20 kr", "2 261,13 kr"):
        assert text in out


def test_contribution_chain_loss_and_no_break_even():
    out = contribution_chain(100, 120, 50_000, 1_000)
    assert "eks-tape-negative" in out
    assert "Nollpunktsvolym" not in out
    assert "ingen nollpunkt" in out
    profit = contribution_chain(500, 280, 3_500_000, 25_000)
    assert "Nollpunktsvolym" in profit and "15 909 st" in profit


def test_abc_chain_lists_rates_and_products():
    acts = [{"name": "Ordrar", "total_cost": 100_000.0, "cost_driver": "order", "total_driver_volume": 200.0}]
    prods = [{"name": "A", "direct_cost": 10_000.0, "driver_consumption": {"Ordrar": 50.0}, "units": 10.0}]
    out = abc_chain(acts, prods)
    assert "500,00 kr" in out  # rate per order
    assert "35 000 kr" in out  # 10 000 + 50 × 500
    assert "3 500,00 kr" in out  # per unit


def test_chain_html_escapes_text():
    out = chain_html([
        ("första", [("box", "a", "1 kr", "input")]),
        ("<b>x</b>", [("box", "<i>", "1 kr", "input")]),
    ])
    assert "<b>x</b>" not in out and "&lt;b&gt;" in out and "&lt;i&gt;" in out

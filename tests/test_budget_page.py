"""Budget page presentation: status stepper, statements and ratio status."""
from __future__ import annotations

from pathlib import Path

import pytest

from utils.ui import status_stepper

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _offline(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)


def _run() -> AppTest:
    at = AppTest.from_file(str(_ROOT / "pages/3_Budget.py"), default_timeout=120)
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    return at


def _html(at: AppTest) -> str:
    return " ".join(getattr(el.proto, "body", "") for el in at.get("html"))


def test_status_stepper_escapes_and_labels_each_step():
    out = status_stepper([
        {"title": "Resultat<b>", "status": "OK & klart", "tone": "positive"},
        {"title": "Kassa", "status": "UB −5 kr", "tone": "negative"},
        {"title": "X", "status": "y", "tone": "bogus"},
    ])
    assert out.startswith('<ol class="eks-stepper"')
    assert out.count("<li ") == 3
    assert "<b>" not in out and "Resultat&lt;b&gt;" in out
    assert 'aria-label="Steg 1: Resultat&lt;b&gt;, OK &amp; klart"' in out
    assert "tone-positive" in out and "tone-negative" in out
    # Unknown tones fall back to neutral; the glyph is never the only signal.
    assert "tone-neutral" in out and "✓" in out and "✕" in out
    assert "<button" not in out and "<a " not in out


def test_budget_page_shows_stepper_statements_and_tables():
    at = _run()
    body = _html(at)
    # The stepper is five real controls; their labels carry the status.
    steps = [at.button(key=f"eks_stepper_{i}").label for i in range(1, 6)]
    assert "Årets resultat 1" in steps[0]
    assert "Ingen månad negativ" in steps[4]
    assert "I balans" in body
    # Resultat and likviditet statements plus the two sides of the T account.
    assert body.count('<table class="eks-statement">') == 4
    labels = [e.label for e in at.expander]
    assert labels.count("Visa som tabell") == 3
    # Inputs apply on change: no step has an "Uppdatera värden" button.
    assert not any("Uppdatera värden" in b.label for b in at.button)


def test_budget_ratio_cards_show_status_and_benchmark():
    body = _html(_run())
    for text in ("riktvärde ≥ 20 %", "riktvärde ≥ 2 ggr", "riktvärde ≥ 1 ggr", "riktvärde > 0 %"):
        assert text in body
    # Defaults: soliditet well above 20 %, positive margin.
    assert "Stark" in body and "Positiv" in body


def test_negative_cash_turns_the_stepper_negative():
    at = _run()
    at.number_input(key="inp_investeringar").set_value(20_000_000.0).run()
    assert not at.exception
    assert any("Likvida medel UB är negativa" in e.value for e in at.error)
    assert "✕" in at.button(key="eks_stepper_2").label


@pytest.mark.parametrize(
    "choices",
    [
        {"bud_chart_resultat": "Stapel", "bud_chart_likviditet": "Vattenfall",
         "bud_chart_balans": "Tabell med staplar", "bud_period": "Kvartal",
         "bud_chart_manad": "Resultat mot kassaflöde"},
        {"bud_period": "Helår", "bud_chart_manad": "Kassaflöde och saldo"},
    ],
)
def test_every_chart_alternative_and_period_renders(choices):
    at = AppTest.from_file(str(_ROOT / "pages/3_Budget.py"), default_timeout=120)
    for key, value in choices.items():
        at.session_state[key] = value
    at.session_state["bud_lokal_forskott"] = True
    at.session_state["bud_forutbetalt"] = 100_000.0
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    body = _html(at)
    if choices.get("bud_chart_balans") == "Tabell med staplar":
        assert 'class="eks-statement eks-bartable"' in body
    markdown = " ".join(m.value for m in at.markdown)
    assert "Periodiseringseffekter" in markdown


def test_ratio_cards_show_change_against_opening_balance():
    body = _html(_run())
    assert "mot IB" in body and "procentenheter" in body

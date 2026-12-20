"""Huvudboken components: rules, labels and table semantics."""
from __future__ import annotations

from utils.formatting import MINUS, NBSP
from utils.ui import (
    amount_caption,
    calc_tape,
    callout,
    ledger_table,
    stamp,
    t_account,
    variance_chip,
)


def test_amount_caption_uses_swedish_grouping():
    assert amount_caption(1_000_000) == f"= 1{NBSP}000{NBSP}000{NBSP}kr"
    assert amount_caption(12_500.5) == f"= 12{NBSP}500,50{NBSP}kr"


def test_calc_tape_rules_operators_and_stamp():
    out = calc_tape(
        [("", "Direkt material", "850,00", "item"),
         ("+", "MO", "212,50", "item"),
         ("=", "Tillverkningskostnad", "1 062,50", "subtotal"),
         ("=", "Självkostnad", "1 062,50", "total")],
        stamp="Avstämt",
    )
    assert out.count('class="eks-tape-subtotal"') == 1
    assert out.count('class="eks-tape-total"') == 1
    assert '<span class="eks-tape-op" aria-hidden="true">+</span>' in out
    assert 'aria-label="Avstämt"' in out and "AVSTÄMT" in out


def test_ledger_table_scopes_and_total_in_tfoot():
    out = ledger_table(
        ["Post", "Belopp"],
        [["Försäljning", "100"], ["<b>Kostnad</b>", "−40"], ["Brutto", "60"]],
        subtotal_rows=(2,),
        total_row=["Resultat", "60"],
        caption="Resultat",
    )
    assert '<th scope="col">Post</th>' in out and '<th scope="col" class="eks-num">Belopp</th>' in out
    assert '<th scope="row">Försäljning</th>' in out
    assert '<tr class="eks-statement-subtotal"><th scope="row">Brutto' in out
    assert "<tfoot><tr><th scope=\"row\">Resultat</th>" in out
    assert "&lt;b&gt;Kostnad" in out


def test_t_account_aligns_totals_and_marks_difference():
    out = t_account(
        "Tillgångar", [["Kassa", "10", "20"]],
        "Skulder och eget kapital", [["Eget kapital", "5", "15"], ["Skuld", "5", "5"]],
        ["Post", "IB", "UB"],
        ["Summa", "10", "20"], ["Summa", "10", "20"],
        difference=0.0, difference_text="0 kr", left_marked=[(0, 1)],
        stamp_html=stamp("I balans"),
    )
    assert out.count("<tfoot>") == 2
    assert out.count('<caption class="eks-sr-only">') == 2
    # The shorter side is padded so both tables have the same row count.
    assert out.count("<tr>") + out.count("<tr ") >= 6
    assert "eks-marker" in out and "✓" in out and "I BALANS" in out


def test_stamp_tones():
    assert 'class="eks-stamp"' in stamp("Avstämt")
    assert 'class="eks-stamp eks-stamp--diff"' in stamp("Differens 1 200 kr", "diff")


def test_variance_chip_always_has_amount_glyph_and_word():
    unfav = variance_chip(23_400)
    assert "eks-pill--negative" in unfav and "▲" in unfav and "Ofördelaktig" in unfav
    fav = variance_chip(-4_840)
    assert "eks-pill--positive" in fav and "▼" in fav and f"{MINUS}4{NBSP}840" in fav
    none = variance_chip(0)
    assert "Ingen avvikelse" in none and "▲" not in none and "▼" not in none


def test_callout_is_tinted_with_dark_text_and_escaped():
    out = callout("negative", "Rekommenderas inte.", "<i>skäl</i>")
    assert 'class="eks-callout eks-callout--negative"' in out
    assert "eks-callout-title" in out and "&lt;i&gt;" in out

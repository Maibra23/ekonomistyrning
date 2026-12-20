"""Landing page for Ekonomistyrning.

Default page of the st.navigation router in streamlit_app.py. Hero with a
calculation tape, a proof strip, the management accounting cycle as four
cards, the knowledge test and the project card.
"""
from __future__ import annotations

import html

import streamlit as st

from utils.flows import selfcost_chain
from utils.i18n import t
from utils.llm import is_llm_available
from utils.ui import (
    APP_UPDATED,
    APP_VERSION,
    REPO_URL,
    footer_note,
    inject_css,
    render_sidebar,
)

st.set_page_config(
    page_title="Ekonomistyrning, övningsmiljö med dina egna siffror",
    layout="wide",
    initial_sidebar_state="auto",
)
inject_css()
render_sidebar("hem")

# The calculation methods the app implements (one entry per calculator), so
# the proof strip states a real number.
CALCULATION_METHODS: tuple[str, ...] = (
    "Självkostnadskalkyl med påläggsmetoden",
    "Bidragskalkyl med nollpunktsanalys",
    "ABC-kalkyl",
    "Nuvärdesmetoden",
    "Internräntemetoden",
    "Återbetalningsmetoden",
    "Annuitetsmetoden",
    "Känslighetsanalys",
    "Inflations- och skattejustering",
    "Monte Carlo-simulering",
    "Resultatbudget",
    "Likviditetsbudget",
    "Balansbudget",
    "Avvikelseanalys för rörliga kostnader",
    "Avvikelseanalys för fasta omkostnader",
    "Regressionsanalys av fasta och rörliga kostnader",
    "Styrdiagram",
)
# Automated tests in tests/ at release (pytest, v1.0.0). Updated by hand at
# each release; the suite is not run on the server.
TEST_COUNT = 3391


def _fmt_int(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _card(role: str, title: str, desc: str, *, ink: bool = False) -> str:
    cls = "eks-card eks-card--ink" if ink else "eks-card"
    return (
        f'<div class="{cls}">'
        f'<span class="eks-card-role">{html.escape(role)}</span>'
        f'<span class="eks-card-title">{html.escape(title)}</span>'
        f'<p class="eks-card-desc">{html.escape(desc)}</p></div>'
    )


def render_landing() -> None:
    hero_text, hero_tape = st.columns([11, 9], gap="large", vertical_alignment="center")
    with hero_text:
        st.html(
            '<div class="eks-hero">'
            f'<div class="eks-eyebrow">{html.escape(t("INTERAKTIV ÖVNINGSMILJÖ"))}</div>'
            f"<h1>{html.escape(t('Från kalkyl till uppföljning, med dina egna siffror.'))}</h1>"
            '<p class="eks-lead">'
            + html.escape(t(
                "Fem moduler följer ekonomistyrningens kretslopp. Ändra ett tal och se hur "
                "självkostnad, nuvärde, budget och avvikelser räknas om, med varje steg redovisat."
            ))
            + "</p></div>"
        )
        cta = st.container(horizontal=True, gap="small", key="eks_hero_cta")
        with cta:
            st.page_link("pages/1_Kalkyl.py", label=t("Börja med kalkylering") + " →")
            st.page_link("pages/5_Kunskapstest.py", label=t("Gör ett kunskapstest"))
    with hero_tape:
        # The same tape as on Kalkylering, with its default figures.
        st.html(selfcost_chain(850, 320, 25, 80, 12, 8, 15, check_total=1966.20).replace(
            f">{html.escape(t('Kalkylremsa'))}<", f">{html.escape(t('Självkostnad per styck'))}<", 1
        ))

    st.html(
        f'<section class="eks-proof" aria-label="{html.escape(t("Nyckeltal om appen"), quote=True)}">'
        f"<div><b>{len(CALCULATION_METHODS)}</b><span>{html.escape(t('beräkningsmetoder'))}</span></div>"
        f"<div><b>5</b><span>{html.escape(t('moduler med Excelexport'))}</span></div>"
        f"<div><b>{_fmt_int(TEST_COUNT)}</b><span>{html.escape(t('automatiska tester av formlerna'))}</span></div>"
        f"<div><b>SV / EN</b><span>{html.escape(t('svenskt och engelskt gränssnitt'))}</span></div>"
        "</section>"
    )

    if not is_llm_available():
        st.html(
            '<div class="eks-callout eks-callout--info" role="status">'
            + html.escape(t(
                "Förklaringstjänsten är inte aktiv just nu. Alla beräkningar, diagram "
                "och exporter fungerar ändå: förklaringarna visas som uträkningar med "
                "dina egna siffror, och kunskapstestet använder frågor vars svar räknas "
                "fram av appens kalkylatorer."
            ))
            + "</div>"
        )

    st.html(
        '<div class="eks-section-heading" style="display:flex;justify-content:space-between;'
        'align-items:baseline;flex-wrap:wrap;gap:12px">'
        f"<h2>{html.escape(t('Ekonomistyrningens kretslopp'))}</h2>"
        f'<span class="eks-table-meta">{html.escape(t("Varje modul lämnar underlag till nästa"))}</span>'
        "</div>"
    )
    modules = [
        (t("01 · BERÄKNA"), t("Kalkylering"), "pages/1_Kalkyl.py",
         t("Självkostnad, bidragskalkyl med nollpunkt och ABC jämfört med traditionell fördelning.")),
        (t("02 · BEDÖM"), t("Investering"), "pages/2_Investering.py",
         t("NPV, IRR, återbetalning och annuitet med känslighet och Monte Carlo.")),
        (t("03 · PLANERA"), t("Budget"), "pages/3_Budget.py",
         t("Resultat, likviditet och balans som alltid går ihop, plus månadsbudget.")),
        (t("04 · FÖLJ UPP"), t("Avvikelseanalys"), "pages/4_Standardkostnadsanalys.py",
         t("Volym, pris och effektivitet per kostnadsslag, och fasta omkostnader.")),
    ]
    card_row = st.container(horizontal=True, gap="medium", key="eks_module_cards")
    for i, (role, title, path, desc) in enumerate(modules, start=1):
        with card_row.container(key=f"eks_mc_{i}"):
            st.html(_card(role, title, desc))
            st.page_link(path, label=t("Öppna →"))
    st.html(
        f'<p class="eks-return">{html.escape(t("Avvikelserna blir underlag för nästa års kalkyler och budget."))}</p>'
    )

    quiz_col, about_col = st.columns([2, 1], gap="medium")
    with quiz_col, st.container(key="eks_mc_quiz"):
        st.html(_card(
            t("05 · PRÖVA"),
            t("Kunskapstest med uträknade svar"),
            t("Obegränsat med frågor där facit räknas fram av appens egna kalkylatorer. "
              "Lösningen visas steg för steg."),
            ink=True,
        ))
        st.page_link("pages/5_Kunskapstest.py", label=t("Starta testet") + " →")
    with about_col, st.container(key="eks_mc_about"):
        st.html(_card(
            t("OM PROJEKTET"),
            t("Öppen källkod"),
            t("Byggt i Python med Streamlit, Plotly och NumPy. Alla formler finns "
              "beskrivna i metoddokumentet och testas vid varje ändring."),
        ))
        st.link_button(t("Källkod och metod på GitHub"), REPO_URL, icon=":material/open_in_new:")

    st.html(footer_note(version=APP_VERSION, updated=APP_UPDATED))


render_landing()

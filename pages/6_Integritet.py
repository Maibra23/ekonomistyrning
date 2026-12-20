"""Integritet: what the app does with the student's numbers."""
from __future__ import annotations

import html

import streamlit as st

from utils.i18n import t
from utils.ui import APP_UPDATED, footer_note, inject_css, page_header, render_sidebar

st.set_page_config(
    page_title="Integritet, Ekonomistyrning",
    layout="wide",
    initial_sidebar_state="auto",
)
inject_css()
render_sidebar("integritet")

page_header(t("INTEGRITET"), t("Vad händer med dina siffror?"))

# (heading, body) in Swedish source text; English via utils/i18n_en.py.
_SECTIONS: tuple[tuple[str, str], ...] = (
    (
        "Inga konton och inga sparade personuppgifter",
        "Appen har inga konton och sparar inga personuppgifter. Det du matar in "
        "finns bara i din webbläsarsession och försvinner när du stänger fliken.",
    ),
    (
        "Handledaren",
        "När du ber handledaren om en förklaring eller ställer en fråga skickas "
        "dina siffror och din fråga till Hugging Face Inference Providers och "
        "behandlas av DeepInfra eller NextBit. Skriv därför inga personuppgifter "
        "i frågorna. Beräkningar, diagram och export fungerar utan handledaren.",
    ),
    (
        "Delningslänkar",
        "En delningslänk lägger dina inmatade siffror i adressen. Den som får "
        "länken ser samma siffror, och adressen kan sparas i webbläsarens historik.",
    ),
    (
        "Excelfiler",
        "Excelfiler skapas i din session när du klickar på Exportera och sparas "
        "inte på servern.",
    ),
    (
        "Fiktiva exempelföretag",
        "Alla exempelföretag, namn och siffror i appen är påhittade för övning "
        "och beskriver inga verkliga företag.",
    ),
    (
        "Kontakt",
        "Frågor om integritet eller fel i appen tas emot som ett ärende på GitHub.",
    ),
)

for heading, body in _SECTIONS:
    st.html(
        f'<section style="max-width:720px;margin:16px 0 0">'
        f"<h2>{html.escape(t(heading))}</h2>"
        f"<p>{html.escape(t(body))}</p></section>"
    )
st.link_button(
    t("Öppna ett ärende på GitHub"),
    "https://github.com/Maibra23/ekonomistyrning/issues",
    icon=":material/open_in_new:",
)

st.html(footer_note(updated=APP_UPDATED))

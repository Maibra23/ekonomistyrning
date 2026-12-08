"""Cross-module company continuity.

A company generated in one module is the app-wide current company
(``utils.scenarios.set_current_scenario``). Every other module follows it
automatically: the first time a module renders after a new company was
published, it builds its own numbers for that company. The module then
keeps those numbers, including the student's own edits, until a new
company is generated somewhere.

Each scenario row (``prefix``) remembers the ``uid`` of the company it
last loaded in ``<prefix>_company_uid``; a different current ``uid`` means
there is a new company to follow.
"""
from __future__ import annotations

import streamlit as st

from utils.scenarios import get_current_scenario


def company_uid_key(prefix: str) -> str:
    """Session key holding the uid of the company a scenario row loaded."""
    return f"{prefix}_company_uid"


def pending_company(prefix: str) -> dict | None:
    """The current company when this scenario row has not loaded it yet.

    Returns a dict with ``foretag_namn``, ``beskrivning``, ``profil``,
    ``difficulty`` and ``uid``, otherwise None (no current company, or
    this row already shows it).
    """
    current = get_current_scenario()
    if not current or not current.get("uid"):
        return None
    if st.session_state.get(company_uid_key(prefix)) == current["uid"]:
        return None
    name = str(current.get("foretag_namn", "")).strip()
    if not name:
        return None
    return {
        "foretag_namn": name,
        "beskrivning": str(current.get("beskrivning", "")).strip(),
        "profil": current.get("profil"),
        "difficulty": str(current.get("difficulty", "medel")) or "medel",
        "uid": current["uid"],
    }

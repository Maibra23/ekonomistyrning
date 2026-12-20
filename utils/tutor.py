"""On-demand LLM tutor helpers.

Centralizes the pattern used by every page: the tutor explanation and the
optional step-by-step guide must only run when the user explicitly asks
for them, never on rerun. Generated text is cached in ``st.session_state``
together with a hash of the inputs+outputs that produced it, so the text
keeps rendering on subsequent reruns until those inputs change.

When inputs change, the cached text is treated as stale: a small caption
informs the user and the button label flips to "Uppdatera förklaringen"
so they decide whether to spend another LLM call.

The helpers swallow nothing: ``LLMSessionCapError`` routes to the standard
session-cap card, ``LLMUnavailableError`` to the offline fallback template.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable, Iterator
from contextlib import contextmanager

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from utils.humanizer import humanize
from utils.i18n import get_lang, t
from utils.llm import (
    LLMSessionCapError,
    LLMUnavailableError,
    cached_chat,
    is_llm_available,
    verify_grounding,
)
from utils.ui import render_session_cap_card


def _hash_payload(*parts: object) -> str:
    """Stable hash over JSON-serializable parts. Falls back to repr() for
    values that json cannot encode (numpy scalars, custom objects)."""
    payload = json.dumps(parts, default=repr, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def _store_key(state_key: str) -> str:
    return f"{state_key}__store"


def get_cached_tutor_text(state_key: str) -> str | None:
    """Return previously generated text for ``state_key`` regardless of hash.

    Useful for Excel export sites that want to include whatever the user
    last saw, even after inputs changed.
    """
    store = st.session_state.get(_store_key(state_key))
    if isinstance(store, dict):
        return store.get("text")
    return None


@contextmanager
def tutor_panel(heading: str | None = "Förklaring") -> Iterator[DeltaGenerator]:
    """Bordered "Förklaring och stöd" panel at the end of a results area.

    ``heading`` is the Swedish source text of the panel's ``h3``
    ("Förklaring", "Tolkning", "Sammanfattande analys"); it is translated
    here. Wrap the section's tutor calls in it and pass ``heading=None``
    to :func:`render_tutor_explanation` so the heading is not repeated::

        with tutor_panel("Tolkning"):
            render_tutor_explanation(..., heading=None)
            render_step_guide(...)
            render_qa_chat(...)
    """
    panel = st.container(border=True)
    with panel:
        if heading:
            st.markdown(f"### {t(heading)}")
        yield panel


def render_tutor_explanation(
    state_key: str,
    inputs: dict,
    outputs: dict,
    build_prompt: Callable[[], tuple[str, str]],
    *,
    fallback_text: Callable[[], str] | None = None,
    required_sections: list[str] | None = None,
    expected_numbers: dict | None = None,
    button_label: str = "Visa förklaring",
    update_label: str = "Uppdatera förklaringen",
    spinner_label: str = "Genererar förklaring...",
    heading: str | None = "### Förklaring",
    help_text: str | None = None,
) -> None:
    """Render the on-demand tutor block for one section.

    The function never calls the LLM unless the user pressed the button
    in this run. Cached text from a previous press is replayed for free
    on every rerun until the inputs change.
    """
    if heading:
        st.markdown(t(heading))
    if get_lang() == "en" and is_llm_available():
        st.caption(
            "Explanations from the explanation service are written in Swedish, "
            "the language of the course literature."
        )

    current_hash = _hash_payload(inputs, outputs)
    store = st.session_state.get(_store_key(state_key))
    cached_text: str | None = None
    cached_hash: str | None = None
    cached_grounding: dict | None = None
    cached_offline = False
    if isinstance(store, dict):
        cached_text = store.get("text")
        cached_hash = store.get("hash")
        cached_grounding = store.get("grounding")
        cached_offline = bool(store.get("offline"))

    is_fresh = cached_text is not None and cached_hash == current_hash
    is_stale = cached_text is not None and cached_hash != current_hash

    # --- Render cached text first if we have a fresh one ---
    if is_fresh and cached_text:
        if cached_offline and is_llm_available():
            # The service is configured but the call failed: say so and
            # offer a retry (the button below is labelled "Försök igen").
            from utils.ui import callout

            st.html(callout(
                "caution",
                t("Handledaren svarade inte."),
                t("Förklaringstjänsten kunde inte nås just nu, så här visas "
                  "grundförklaringen med dina egna siffror. Försök igen om en stund."),
            ))
        elif cached_offline:
            # Drawn here, not where the fallback was made: that run ends in
            # st.rerun(), which would wipe the badge before anyone saw it.
            st.html(
                '<div class="eks-offline-badge">'
                + t("Visar grundförklaring (offline-läge)")
                + "</div>"
            )
        st.markdown(cached_text)
        # One warning only: the box also covers the "wrong" case that
        # grounding_ui.show_grounding_warning reported.
        if cached_grounding and (
            cached_grounding.get("missing") or cached_grounding.get("wrong")
        ):
            st.html(
                '<div class="eks-grounding-warn">'
                + t("OBS: Förklaringen kan ha refererat fel siffra, verifiera mot beräkningen ovan.")
                + "</div>"
            )

    # --- Stale: warn + offer regenerate ---
    if is_stale and cached_text:
        st.caption(
            t("Indata har ändrats sedan förklaringen genererades. "
            "Visat innehåll kan vara inaktuellt.")
        )
        with st.expander(t("Visa tidigare förklaring (kan vara inaktuell)")):
            st.markdown(cached_text)

    # --- The button ---
    label = update_label if cached_text is not None else button_label
    if is_fresh and cached_offline and is_llm_available():
        label = "Försök igen"
    btn_col, info_col = st.columns([1, 3])
    with btn_col:
        clicked = st.button(
            t(label),
            key=f"{state_key}__btn",
            # Secondary always: the section's primary action is its compute
            # or submit button, never the explanation.
            type="secondary",
            width="stretch",
        )
    with info_col:
        if help_text and not is_fresh:
            st.caption(t(help_text))

    if not clicked:
        return

    # --- The actual LLM call (only on click) ---
    try:
        if not is_llm_available():
            raise LLMUnavailableError("Ingen token")
        sys_p, usr_p = build_prompt()
        with st.spinner(t(spinner_label)):
            raw = cached_chat(sys_p, usr_p)
        result = humanize(raw, required_sections=required_sections)

        grounding: dict | None = None
        if expected_numbers:
            grounding = verify_grounding(result.text, expected_numbers)

        st.session_state[_store_key(state_key)] = {
            "text": result.text,
            "hash": current_hash,
            "grounding": grounding,
        }
        st.rerun()

    except LLMSessionCapError:
        render_session_cap_card()
        return
    except LLMUnavailableError:
        text = fallback_text() if fallback_text else t("Förklaring ej tillgänglig.")
        st.session_state[_store_key(state_key)] = {
            "text": text,
            "hash": current_hash,
            "grounding": None,
            "offline": True,
        }
        st.rerun()


def render_step_guide(
    state_key: str,
    inputs: dict,
    outputs: dict,
    build_prompt: Callable[[], tuple[str, str]],
    *,
    button_label: str = "Visa steg för steg guide",
    update_label: str = "Uppdatera guiden",
    clear_label: str = "Ta bort guiden",
    expander_title: str = "Steg för steg guide",
    spinner_label: str = "Genererar steg-för-steg guide...",
    fallback_text: Callable[[], str] | None = None,
) -> None:
    """Render the on-demand step-by-step guide for a section.

    Generated text is stored in session state and re-rendered on every
    rerun until the input hash changes or the user dismisses the guide.
    All "is there a cached guide" decisions use a truthy check so an
    empty LLM response or a whitespace-only humanized result is treated
    as no cache instead of leaving the user with a relabeled button and
    an invisible (empty) expander.

    ``fallback_text`` builds a deterministic guide from the user's own
    numbers. It is used offline and whenever the service fails, so the
    button always leads somewhere. Without it the button is hidden
    offline.
    """
    offline = not is_llm_available()
    if offline and fallback_text is None:
        st.caption(
            t("Steg för steg-guiden kräver förklaringstjänsten, som inte är "
            "aktiv just nu.")
        )
        return
    if offline:
        button_label = "Visa uträkningen steg för steg"
        update_label = "Uppdatera uträkningen"
        expander_title = "Uträkningen steg för steg"

    current_hash = _hash_payload(inputs, outputs)
    store = st.session_state.get(_store_key(state_key))
    cached_text: str = ""
    cached_hash: str | None = None
    if isinstance(store, dict):
        cached_text = (store.get("text") or "").strip()
        cached_hash = store.get("hash")

    has_cache = bool(cached_text)
    has_fresh = has_cache and cached_hash == current_hash

    btn_label = update_label if has_cache else button_label
    cols = st.columns([1, 1, 2]) if has_cache else st.columns([1, 3])
    clicked = cols[0].button(
        t(btn_label),
        key=f"{state_key}__btn",
        width="stretch",
    )
    cleared = False
    if has_cache:
        cleared = cols[1].button(
            t(clear_label),
            key=f"{state_key}__clear",
            width="stretch",
        )

    if cleared:
        st.session_state.pop(_store_key(state_key), None)
        st.rerun()

    if clicked and offline and fallback_text is not None:
        st.session_state[_store_key(state_key)] = {
            "text": fallback_text(),
            "hash": current_hash,
        }
        st.rerun()
    elif clicked:
        try:
            if not is_llm_available():
                raise LLMUnavailableError("Ingen token")
            sys_p, usr_p = build_prompt()
            with st.spinner(t(spinner_label)):
                raw = cached_chat(sys_p, usr_p)
            text = humanize(raw).text.strip()
            if not text:
                # Humanize occasionally strips a very short or
                # boilerplate-only response down to nothing. Fall back to
                # the raw LLM text so the user gets something to read,
                # and if even the raw text is empty surface a clear error
                # instead of leaving them with an invisible expander.
                text = (raw or "").strip()
            if not text:
                st.warning(
                    t("Tomt svar. Försök igen, eller kontrollera att din "
                    "input innehåller meningsfulla värden.")
                )
            else:
                st.session_state[_store_key(state_key)] = {
                    "text": text,
                    "hash": current_hash,
                }
                st.rerun()
        except LLMSessionCapError:
            render_session_cap_card()
        except LLMUnavailableError:
            if fallback_text is not None:
                st.session_state[_store_key(state_key)] = {
                    "text": fallback_text(),
                    "hash": current_hash,
                }
                st.rerun()
            st.info(
                t("Steg för steg-guiden är inte tillgänglig just nu. "
                "Försök igen senare.")
            )
        except Exception as exc:  # pragma: no cover - defensive surface
            # Without this catch any unexpected LLM/parse error silently
            # ate the click and left the user staring at an unchanged
            # button. Show the message so they know what happened.
            st.error(t("Kunde inte generera steg-för-steg guide: {0}", exc))

    if has_cache and not has_fresh:
        st.caption(
            t("Indata har ändrats sedan guiden genererades. "
            "Tryck \"Uppdatera guiden\" för en ny.")
        )

    if has_cache:
        with st.expander(t(expander_title), expanded=True):
            st.markdown(cached_text)

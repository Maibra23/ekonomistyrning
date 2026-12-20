"""Kalkylmodul - Självkostnadskalkyl, Bidragskalkyl, ABC-kalkyl.

All UI strings in Swedish.
"""
from __future__ import annotations

import html
from collections.abc import Callable

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.charts import (
    COLORS,
    PALETTE,
    accent_color,
    apply_layout,
    show_chart,
)
from utils.explain import (
    interpret_abc,
    interpret_bidrag,
    interpret_sjalvkostnad,
    steps_abc,
    steps_bidrag,
    steps_sjalvkostnad,
)
from utils.export import table_range
from utils.flows import (
    abc_chain,
    abc_flow,
    contribution_chain,
    selfcost_chain,
)
from utils.formatting import display_minus, format_number, format_percent, format_sek
from utils.i18n import t
from utils.kalkyl import (
    abc_calc,
    abc_unallocated,
    abc_vs_traditional,
    contribution_calc,
    contribution_sensitivity,
    price_from_markup,
    self_cost_palagg,
)
from utils.page_blocks import (
    cached_excel,
    finish_scenario,
    render_qa_chat,
    render_scenario_controls,
    render_scenario_info,
    render_share_link,
    results_toolbar,
    scenario_header_lines,
    toolbar_download,
    toolbar_reset,
)
from utils.prompts import (
    FALLBACK_TEMPLATES,
    TUTOR_REQUIRED_SECTIONS,
    build_kalkyl_explanation_prompt,
    build_kalkyl_step_guide_prompt,
)
from utils.state_save import (
    clear_state,
    link_records,
    load_state,
    restore_number,
    save_state,
)
from utils.tables import fin_dataframe
from utils.tutor import (
    get_cached_tutor_text,
    render_step_guide,
    render_tutor_explanation,
    tutor_panel,
)
from utils.ui import (
    APP_UPDATED,
    CHART_ACCENT,
    CHART_ACCENT_DARK,
    CHART_CATEGORICAL,
    CHART_CATEGORICAL_DARK,
    callout,
    change_since_last,
    changed_note,
    footer_note,
    get_theme,
    inject_css,
    kpi_card,
    ledger_table,
    module_footer,
    page_header,
    render_kpi_row,
    render_sidebar,
    show_amount_caption,
    stacked_bar,
    underlag_head,
)

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _fieldset_label(text: str) -> None:
    """Small uppercase label that groups the inputs below it in a form."""
    st.html(f'<div class="eks-eyebrow">{html.escape(text)}</div>')


# ---------------------------------------------------------------------------
# Explanation block - shared across all 3 tabs
# ---------------------------------------------------------------------------


def _render_llm_section(
    calc_type: str,
    inputs: dict,
    outputs: dict,
    tab_key: str,
    scenario_name: str | None = None,
    *,
    steps_text: Callable[[], str],
    interpretation: str,
) -> None:
    """Render the explanation, step-by-step guide and Q&A chat for a tab.


    The explanation and the guide only run when the student presses a
    button. Offline, the explanation uses the four-section template with
    a rule-based interpretation, and the guide shows a worked example
    built from the student's own numbers (``steps_text``).
    """
    expected_numbers = {
        k: v for k, v in outputs.items() if isinstance(v, (int, float))
    }

    with tutor_panel("Förklaring"):
        render_tutor_explanation(
            state_key=f"{tab_key}_llm",
            inputs=inputs,
            outputs=outputs,
            build_prompt=lambda: build_kalkyl_explanation_prompt(
                calc_type, inputs, outputs, scenario_name
            ),
            fallback_text=lambda: FALLBACK_TEMPLATES["kalkyl"](
                calc_type, inputs, outputs, interpretation=interpretation
            ),
            required_sections=TUTOR_REQUIRED_SECTIONS,
            expected_numbers=expected_numbers or None,
            heading=None,
        )

        # Kept under a plain key so the Excel export can include the text.
        _cached = get_cached_tutor_text(f"{tab_key}_llm")
        if _cached is not None:
            st.session_state[f"{tab_key}_llm_text"] = _cached

        render_step_guide(
            state_key=f"{tab_key}_step_guide",
            inputs=inputs,
            outputs=outputs,
            build_prompt=lambda: build_kalkyl_step_guide_prompt(
                calc_type, inputs, outputs
            ),
            fallback_text=steps_text,
        )

        render_qa_chat(
            chat_key=f"{tab_key}_chat_history",
            input_key=f"{tab_key}_chat_input",
            placeholder=t("Fråga om denna kalkyl"),
            context=f"kalkyl ({calc_type})",
            inputs=inputs,
            outputs=outputs,
        )


# ---------------------------------------------------------------------------
# Page config (must be very first Streamlit call on every page)
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Kalkylering, Ekonomistyrning",
    layout="wide",
    initial_sidebar_state="auto",
)
inject_css()
render_sidebar("kalkyl")

# ---------------------------------------------------------------------------
# ABC helpers: convert scenario dicts to DataFrames for data_editor
# ---------------------------------------------------------------------------

def _activities_to_df(activities: list[dict]) -> pd.DataFrame:
    return pd.DataFrame([
        {
            "Aktivitet": a["name"],
            "Total kostnad (kr)": float(a["total_cost"]),
            "Kostnadsdrivare": a["cost_driver"],
            "Total drivvolym": float(a["total_driver_volume"]),
        }
        for a in activities
    ])


def _align_products(prod_df: pd.DataFrame, act_names: list[str]) -> pd.DataFrame:
    """Give the product table exactly one consumption column per activity.

    A new row in the activity table gets a matching column (filled with
    0) and a removed activity loses its column, so no activity is left
    without a place to enter how much each product uses it.
    """
    base_cols = ["Produkt", "Direkt kostnad (kr)", "Enheter"]
    out = prod_df.copy()
    for name in act_names:
        if name not in out.columns:
            out[name] = 0.0
    keep = [c for c in out.columns if c in base_cols or c in act_names]
    return out[keep]


def _products_to_df(products: list[dict], activities: list[dict]) -> pd.DataFrame:
    act_names = [a["name"] for a in activities]
    rows = []
    for p in products:
        row: dict = {
            "Produkt": p["name"],
            "Direkt kostnad (kr)": float(p["direct_cost"]),
            "Enheter": float(p.get("units", 1)),
        }
        consumption = p.get("driver_consumption", {})
        for act_name in act_names:
            row[act_name] = float(consumption.get(act_name, 0.0))
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------

_SJ_INIT = {
    "sj_dm": 850.0, "sj_dl": 320.0, "sj_mo": 25.0,
    "sj_to": 80.0, "sj_ao": 12.0, "sj_fo": 8.0, "sj_units": 5000.0,
    "sj_markup": 15.0,
}
_BID_INIT = {
    "bid_pris": 599.0, "bid_rorlig": 325.0,
    "bid_fasta": 4_200_000.0, "bid_units": 35_000.0,
}

for _k, _v in {**_SJ_INIT, **_BID_INIT}.items():
    if _k not in st.session_state:
        st.session_state[_k] = _v

# Pending reset flags: when set, restore defaults BEFORE the matching widgets
# instantiate this run. Streamlit forbids writing to a widget's session key
# after the widget renders, so the actual reset has to land here.
if st.session_state.pop("_reset_sj", False):
    for _k, _v in _SJ_INIT.items():
        st.session_state[_k] = _v
    st.session_state.pop("sj_scenario_info", None)

if st.session_state.pop("_reset_bid", False):
    for _k, _v in _BID_INIT.items():
        st.session_state[_k] = _v
    st.session_state.pop("bid_scenario_info", None)

_ABC_DEFAULT_ACT = [
    {"name": "Planering", "total_cost": 2_400_000, "cost_driver": "timmar", "total_driver_volume": 800},
    {"name": "Fältarbete", "total_cost": 3_500_000, "cost_driver": "dagar", "total_driver_volume": 350},
    {"name": "Rapportering", "total_cost": 1_200_000, "cost_driver": "sidor", "total_driver_volume": 2_000},
]
_ABC_DEFAULT_PROD = [
    {
        "name": "Standardrevision", "direct_cost": 1_800_000, "units": 15,
        "driver_consumption": {"Planering": 300, "Fältarbete": 120, "Rapportering": 750},
    },
    {
        "name": "Komplex revision", "direct_cost": 2_000_000, "units": 5,
        "driver_consumption": {"Planering": 500, "Fältarbete": 230, "Rapportering": 1_250},
    },
]

# The ABC tables keep a fixed *base* DataFrame in session state and let
# each data_editor hold the student's edits on top of it. Feeding the
# edited frame back in as the next base would apply added rows twice.
# The base only changes on generate/reset/restore, and then the editor
# state is cleared.
_ABC_EDITOR_KEYS = ("abc_act_de", "abc_prod_de")


def _set_abc_base(act_df: pd.DataFrame, prod_df: pd.DataFrame) -> None:
    st.session_state.abc_act_df = act_df
    st.session_state.abc_prod_df = prod_df
    for _key in _ABC_EDITOR_KEYS:
        st.session_state.pop(_key, None)


if "abc_act_df" not in st.session_state:
    st.session_state.abc_act_df = _activities_to_df(_ABC_DEFAULT_ACT)
if "abc_prod_df" not in st.session_state:
    st.session_state.abc_prod_df = _products_to_df(_ABC_DEFAULT_PROD, _ABC_DEFAULT_ACT)

# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

# The right-hand slot gets the share popover at the end of the script.
header_actions = page_header(
    eyebrow=t("01 · KALKYLERING"),
    title=t("Vad kostar produkten, och vad ska den kosta?"),
)

tab_sj, tab_bid, tab_abc = st.tabs(
    [t("Självkostnadskalkyl"), t("Bidragskalkyl"), t("ABC-kalkyl")]
)

# ===========================================================================
# TAB 1 — SJÄLVKOSTNADSKALKYL
# ===========================================================================

with tab_sj:
    # Autosave: restore saved input values into session_state before widgets render
    _sj_saved = load_state("kalkyl_sjalvkostnad")
    if _sj_saved is not None:
        # Bounds are the widgets' own min_value and max_value.
        _SJ_BOUNDS = {
            "sj_dm": (0.0, None), "sj_dl": (0.0, None), "sj_mo": (0.0, 500.0),
            "sj_to": (0.0, 500.0), "sj_ao": (0.0, 200.0), "sj_fo": (0.0, 200.0),
            "sj_units": (1.0, None), "sj_markup": (0.0, 500.0),
        }
        for _k, (_lo, _hi) in _SJ_BOUNDS.items():
            restore_number(_sj_saved, _k, lo=_lo, hi=_hi)

    # Generated values go straight into the widget keys before the widgets
    # render, so the autosave below records them on the same run.
    _sj_scenario, _sj_code, _ = render_scenario_controls("sj", "kalkyl_sjalvkostnad")
    if _sj_scenario is not None:
        st.session_state.sj_dm = float(_sj_scenario.get("direkt_material", 0))
        st.session_state.sj_dl = float(_sj_scenario.get("direkt_lon", 0))
        st.session_state.sj_mo = float(_sj_scenario.get("mo_pct", 0))
        st.session_state.sj_to = float(_sj_scenario.get("to_pct", 0))
        st.session_state.sj_ao = float(_sj_scenario.get("ao_pct", 0))
        st.session_state.sj_fo = float(_sj_scenario.get("fo_pct", 0))
        st.session_state.sj_units = float(_sj_scenario.get("volym", 1))
        finish_scenario("sj", "kalkyl_sjalvkostnad", _sj_scenario, _sj_code)
    render_scenario_info("sj")

    sj_col_in, sj_col_res = st.columns([4, 8], gap="large")

    with sj_col_in, st.container(key="underlag_sj"):
        sj_reset_slot = underlag_head()
        _fieldset_label(t("Direkta kostnader per styck"))
        dm = st.number_input(
            t("Direkt material (kr/styck)"),
            min_value=0.0, step=10.0, format="%g", key="sj_dm",
            help=t("Direkt materialkostnad per tillverkad enhet"),
        )
        changed_note(t("Direkt material (kr/styck)"), "sj_dm", dm)
        dl = st.number_input(
            t("Direkt lön (kr/styck)"),
            min_value=0.0, step=10.0, format="%g", key="sj_dl",
            help=t("Direkt lönekostnad per tillverkad enhet"),
        )
        changed_note(t("Direkt lön (kr/styck)"), "sj_dl", dl)
        units_sj = st.number_input(
            t("Antal enheter"),
            min_value=1.0, step=100.0, format="%.0f", key="sj_units",
            help=t("Produktionsvolym per period"),
        )
        show_amount_caption(units_sj, "st")
        _fieldset_label(t("Pålägg"))
        mo_pct = st.number_input(
            t("MO (Materialomkostnad) (%)"),
            min_value=0.0, max_value=500.0, step=1.0, format="%g", key="sj_mo",
            help=t("Pålägg på direkt material för indirekta materialkostnader"),
        )
        to_pct = st.number_input(
            t("TO (Tillverkningsomkostnad) (%)"),
            min_value=0.0, max_value=500.0, step=1.0, format="%g", key="sj_to",
            help=t("Pålägg på direkt lön för tillverkningsomkostnader"),
        )
        ao_pct = st.number_input(
            t("AO (Administrationsomkostnad) (%)"),
            min_value=0.0, max_value=200.0, step=1.0, format="%g", key="sj_ao",
            help=t("Pålägg på tillverkningskostnad för administrationskostnader"),
        )
        fo_pct = st.number_input(
            t("FO (Försäljningsomkostnad) (%)"),
            min_value=0.0, max_value=200.0, step=1.0, format="%g", key="sj_fo",
            help=t("Pålägg på tillverkningskostnad för försäljningskostnader"),
        )
        markup_pct = st.number_input(
            t("Vinstpålägg (%)"),
            min_value=0.0, max_value=500.0, step=1.0, format="%g", key="sj_markup",
            help=t("Pålägg på självkostnaden för att få fram ett pris (prissättning med självkostnad + vinst)"),
        )

    # Autosave current input values on every rerun (Streamlit rerun = keystroke commit)
    save_state(
        "kalkyl_sjalvkostnad",
        {
            "sj_dm": dm,
            "sj_dl": dl,
            "sj_mo": mo_pct,
            "sj_to": to_pct,
            "sj_ao": ao_pct,
            "sj_fo": fo_pct,
            "sj_units": units_sj,
            "sj_markup": markup_pct,
        },
    )

    sj = self_cost_palagg(dm, dl, mo_pct, to_pct, ao_pct, fo_pct, int(units_sj))
    pricing = price_from_markup(sj["sjalvkostnad_per_styck"], markup_pct)

    # Per-unit waterfall: DM -> +MO -> +DL -> +TO -> Tillv.kost. -> +AO -> +FO -> Självkost.
    tvk_u = dm + dm * (mo_pct / 100) + dl + dl * (to_pct / 100)
    ao_u = tvk_u * (ao_pct / 100)
    fo_u = tvk_u * (fo_pct / 100)
    mo_u = dm * mo_pct / 100
    to_u = dl * to_pct / 100

    with sj_col_res:
        sj_export_slot, _ = results_toolbar()
        render_kpi_row([
            kpi_card(
                t("Självkostnad / styck"),
                format_sek(sj["sjalvkostnad_per_styck"], decimals=2),
                delta=change_since_last("sj_sk", sj["sjalvkostnad_per_styck"]),
                size="hero",
            ),
            kpi_card(
                t("Föreslaget pris / styck"),
                format_sek(pricing["pris"], decimals=2),
                delta=t("självkostnad + {0} %", format_number(markup_pct, 0)),
                delta_direction="flat",
                size="hero",
            ),
            kpi_card(
                t("Vinstmarginal"),
                format_percent(pricing["vinstmarginal"]),
                delta=t("räknad på priset"),
                size="hero",
            ),
        ])

        sj_tape_col, sj_read_col = st.columns(2, gap="medium")
        with sj_tape_col:
            st.html(selfcost_chain(
                dm, dl, mo_pct, to_pct, ao_pct, fo_pct, markup_pct,
                check_total=sj["sjalvkostnad_per_styck"],
            ))
        with sj_read_col:
            _price = pricing["pris"]
            _dark = get_theme() == "dark"
            _pal = CHART_CATEGORICAL_DARK if _dark else CHART_CATEGORICAL
            _split = [
                (t("Direkt material"), dm, _pal[0]),
                (t("MO"), mo_u, _pal[1]),
                (t("Direkt lön"), dl, _pal[2]),
                (t("TO"), to_u, _pal[4]),
                (t("AO"), ao_u, _pal[3]),
                (t("FO"), fo_u, "#B9A1BC"),
                (t("Vinst"), pricing["vinst_per_styck"], CHART_ACCENT_DARK if _dark else CHART_ACCENT),
            ]
            st.html(
                f'<div class="eks-chart-title">{html.escape(t("Så fördelas priset"))}</div>'
                + stacked_bar(
                    _split,
                    label=t(
                        "Priset {0} fördelat på kostnadsposterna och vinsten",
                        format_sek(_price),
                    ),
                )
                + '<div class="eks-interpret">'
                f'<div class="eks-interpret-title">{html.escape(t("Tolkning"))}</div>'
                f"{html.escape(interpret_sjalvkostnad(dm, dl, mo_pct, to_pct, ao_pct, fo_pct))}"
                "</div>"
            )
        sj_wf_slot = st.container()
        st.caption(t("Metod: Självkostnadskalkylering med påläggsmetoden"))

    fig_wf = go.Figure(go.Waterfall(
        x=[t("DM"), t("+MO"), t("+DL"), t("+TO"), t("Tillv.kost."), t("+AO"), t("+FO"), t("Självkost.")],
        y=[
            dm,
            dm * (mo_pct / 100),
            dl,
            dl * (to_pct / 100),
            tvk_u,
            ao_u,
            fo_u,
            sj["sjalvkostnad_per_styck"],
        ],
        measure=["relative", "relative", "relative", "relative", "total", "relative", "relative", "total"],
        connector={"line": {"color": COLORS["neutral_light"]}},
        increasing={"marker": {"color": COLORS["primary"]}},
        totals={"marker": {"color": accent_color()}},
        texttemplate="%{y:,.0f} kr",
        textposition="outside",
    ))
    apply_layout(fig_wf, title=t("Kostnadsuppbyggnad per styck (kr)"), height=380)

    sj_df = pd.DataFrame({
        "Kostnadspost": [
            "Direkt material", "Materialomkostnad (MO)",
            "Direkt lön", "Tillverkningsomkostnad (TO)",
            "Tillverkningskostnad",
            "Administrationsomkostnad (AO)", "Försäljningsomkostnad (FO)",
            "Självkostnad totalt", "Självkostnad per styck",
            "Vinst per styck", "Föreslaget pris per styck",
        ],
        "Belopp (kr)": [
            sj["direkt_material"], sj["materialomkostnad"],
            sj["direkt_lon"], sj["tillverkningsomkostnad"],
            sj["tillverkningskostnad"],
            sj["administrationsomkostnad"], sj["forsaljningsomkostnad"],
            sj["sjalvkostnad_totalt"], sj["sjalvkostnad_per_styck"],
            pricing["vinst_per_styck"], pricing["pris"],
        ],
    })

    with sj_col_res:
        with sj_wf_slot:
            show_chart(
                fig_wf,
                summary=t(
                    "Diagram: kostnadsuppbyggnad per styck, från direkt material {0} till självkostnad {1}",
                    format_sek(dm, 2), format_sek(sj["sjalvkostnad_per_styck"], 2),
                ),
            )
        # The cost summary as a ledger: Tillverkningskostnad is a subtotal,
        # Självkostnad the total.
        _u = int(units_sj)

        def _row(label: str, per_unit: float) -> list[str]:
            share = format_percent(per_unit / _price) if _price else "-"
            return [label, format_number(per_unit, 2), format_number(per_unit * _u, 0), share]

        st.html(ledger_table(
            [t("Post"), t("Per styck"), t("Totalt"), t("Andel av pris")],
            [
                _row(t("Direkt material"), dm),
                _row(t("Materialomkostnad, MO"), mo_u),
                _row(t("Direkt lön"), dl),
                _row(t("Tillverkningsomkostnad, TO"), to_u),
                _row(t("Tillverkningskostnad"), tvk_u),
                _row(t("Administrationsomkostnad, AO"), ao_u),
                _row(t("Försäljningsomkostnad, FO"), fo_u),
            ],
            subtotal_rows=(4,),
            total_row=_row(t("Självkostnad"), sj["sjalvkostnad_per_styck"]),
            caption=t("Kostnadssammanställning"),
            meta=t("Belopp i kronor, {0} st", format_number(_u, 0)),
        ))

    # Build inputs/outputs dicts for the explanation
    sj_inputs = {
        "direkt_material_per_styck": dm,
        "direkt_lon_per_styck": dl,
        "MO_procent": mo_pct,
        "TO_procent": to_pct,
        "AO_procent": ao_pct,
        "FO_procent": fo_pct,
        "antal_enheter": int(units_sj),
    }
    # Every intermediate per-unit figure goes to the model, so it narrates
    # the calculator's numbers instead of rebuilding them with its own rules.
    sj_outputs = {
        "MO_per_styck": dm * mo_pct / 100,
        "TO_per_styck": dl * to_pct / 100,
        "tillverkningskostnad_per_styck": tvk_u,
        "AO_per_styck": ao_u,
        "FO_per_styck": fo_u,
        "sjalvkostnad_per_styck": sj["sjalvkostnad_per_styck"],
        "tillverkningskostnad": sj["tillverkningskostnad"],
        "sjalvkostnad_totalt": sj["sjalvkostnad_totalt"],
    }
    _sj_info_for_llm = st.session_state.get("sj_scenario_info")
    _render_llm_section(
        "sjalvkostnad",
        sj_inputs,
        sj_outputs,
        "sj",
        scenario_name=_sj_info_for_llm["foretag_namn"] if _sj_info_for_llm else None,
        steps_text=lambda: steps_sjalvkostnad(dm, dl, mo_pct, to_pct, ao_pct, fo_pct, units_sj),
        interpretation=interpret_sjalvkostnad(dm, dl, mo_pct, to_pct, ao_pct, fo_pct),
    )

    # Build export sheets
    sj_export_sheets = {"Sjalvkostnad": sj_df}
    if "sj_llm_text" in st.session_state:
        llm_df = pd.DataFrame({"Förklaring": [st.session_state["sj_llm_text"]]})
        sj_export_sheets["Förklaring"] = llm_df
    sj_header_lines = scenario_header_lines(st.session_state.get("sj_scenario_info"))
    # Column chart of the four primary cost components (the first four
    # data rows: DM, MO, DL, TO).
    sj_charts = {
        "Sjalvkostnad": [
            {
                "type": "column",
                "title": "Kostnadskomponenter",
                "categories": table_range("A", 4, sj_header_lines),
                "values": table_range("B", 4, sj_header_lines),
                "position": f"D{len(sj_header_lines) + 2}",
                "x_axis_title": "Kostnadspost",
                "y_axis_title": "Belopp (kr)",
            }
        ]
    }
    xlsx_sj = cached_excel(
        sj_export_sheets,
        header_lines={"Sjalvkostnad": sj_header_lines} if sj_header_lines else None,
        charts=sj_charts,
    )
    toolbar_download(
        sj_export_slot,
        t("Exportera till Excel"),
        data=xlsx_sj,
        file_name="sjalvkostnadskalkyl.xlsx",
        mime=_XLSX_MIME,
        key="sj_export",
    )

    if toolbar_reset(sj_reset_slot, t("Återställ"), key="sj_reset_autosave"):
        clear_state("kalkyl_sjalvkostnad")
        st.session_state["_reset_sj"] = True
        st.rerun()

# ===========================================================================
# TAB 2 — BIDRAGSKALKYL
# ===========================================================================

with tab_bid:
    # Autosave: restore saved input values into session_state before widgets render
    _bid_saved = load_state("kalkyl_bidrag")
    if _bid_saved is not None:
        for _k in ("bid_pris", "bid_rorlig", "bid_fasta"):
            restore_number(_bid_saved, _k)
        restore_number(_bid_saved, "bid_units", lo=1.0)

    _bid_scenario, _bid_code, _ = render_scenario_controls("bid", "kalkyl_bidrag")
    if _bid_scenario is not None:
        st.session_state.bid_pris = float(_bid_scenario.get("pris_per_styck", 0))
        st.session_state.bid_rorlig = float(_bid_scenario.get("rorlig_kostnad_per_styck", 0))
        st.session_state.bid_fasta = float(_bid_scenario.get("fasta_kostnader", 0))
        st.session_state.bid_units = float(_bid_scenario.get("volym", 1))
        finish_scenario("bid", "kalkyl_bidrag", _bid_scenario, _bid_code)
    render_scenario_info("bid")

    bid_col_in, bid_col_res = st.columns([4, 8], gap="large")

    with bid_col_in, st.container(key="underlag_bid"):
        bid_reset_slot = underlag_head()
        _fieldset_label(t("Per styck"))
        pris = st.number_input(
            t("Försäljningspris (kr/styck)"),
            min_value=0.0, step=10.0, format="%g", key="bid_pris",
            help=t("Pris per såld enhet"),
        )
        changed_note(t("Försäljningspris (kr/styck)"), "bid_pris", pris)
        rorlig = st.number_input(
            t("Rörlig kostnad (kr/styck)"),
            min_value=0.0, step=10.0, format="%g", key="bid_rorlig",
            help=t("Total rörlig kostnad per enhet, inklusive inköp och distribution"),
        )
        changed_note(t("Rörlig kostnad (kr/styck)"), "bid_rorlig", rorlig)
        _fieldset_label(t("Per period"))
        fasta = st.number_input(
            t("Fasta kostnader (kr/period)"),
            min_value=0.0, step=50_000.0, format="%.0f", key="bid_fasta",
            help=t("Totala fasta kostnader som inte varierar med volymen"),
        )
        show_amount_caption(fasta)
        units_bid = st.number_input(
            t("Volym (antal enheter)"),
            min_value=1.0, step=500.0, format="%.0f", key="bid_units",
            help=t("Antal sålda/producerade enheter per period"),
        )
        show_amount_caption(units_bid, "st")

    # Autosave current input values on every rerun
    save_state(
        "kalkyl_bidrag",
        {
            "bid_pris": pris,
            "bid_rorlig": rorlig,
            "bid_fasta": fasta,
            "bid_units": units_bid,
        },
    )

    bid = contribution_calc(pris, rorlig, fasta, int(units_bid))
    tb = bid["tackningsbidrag_per_styck"]

    _bid_profit = bid["resultat"] >= 0
    with bid_col_res:
        bid_export_slot, _ = results_toolbar()
        _be_text = (
            t("{0} st", format_number(bid["breakeven_units"], 0))
            if bid["breakeven_units"] is not None else "-"
        )
        render_kpi_row([
            kpi_card(
                t("Resultat"),
                format_sek(bid["resultat"]),
                variant="success" if _bid_profit else "danger",
                status=t("Vinst") if _bid_profit else t("Förlust"),
                status_tone="positive" if _bid_profit else "negative",
                status_glyph="▲" if _bid_profit else "▼",
                size="hero",
            ),
            kpi_card(
                t("Täckningsbidrag / styck"),
                format_sek(tb, decimals=2),
                delta=t("TG {0}", format_percent(tb / pris)) if pris else None,
                size="hero",
            ),
            kpi_card(
                t("Nollpunktsvolym"),
                _be_text,
                delta=(
                    t("säkerhetsmarginal {0}", format_percent(bid["sakerhetsmarginal_pct"]))
                    if bid["sakerhetsmarginal_pct"] is not None else None
                ),
                size="hero",
            ),
        ])
        if tb <= 0:
            st.html(callout(
                "negative",
                t("Negativt täckningsbidrag."),
                t(
                    "Täckningsbidrag per styck är {0}, så varje såld enhet ökar förlusten och nollpunktsanalys är inte tillämplig.",
                    format_sek(tb, decimals=2),
                ),
            ))
        bid_tape_col, bid_read_col = st.columns(2, gap="medium")
        with bid_tape_col:
            st.html(contribution_chain(pris, rorlig, fasta, units_bid))
        with bid_read_col:
            st.html(
                '<div class="eks-interpret" style="margin-top:0">'
                f'<div class="eks-interpret-title">{html.escape(t("Tolkning"))}</div>'
                f"{html.escape(interpret_bidrag(pris, rorlig, fasta, units_bid))}</div>"
            )
            st.html(ledger_table(
                [t("Nyckeltal"), t("Belopp")],
                [
                    [t("Total intäkt"), format_sek(bid["total_intakt"])],
                    [t("Rörliga kostnader"), display_minus(format_sek(-bid["total_rorlig_kostnad"]))],
                    [t("Total täckningsbidrag"), format_sek(bid["total_tackningsbidrag"])],
                    [t("Fasta kostnader"), display_minus(format_sek(-fasta))],
                ],
                subtotal_rows=(2,),
                total_row=[t("Resultat"), display_minus(format_sek(bid["resultat"]))],
                caption=t("Resultat vid aktuell volym"),
            ))
        bid_charts_slot = st.container()
        bid_sens_slot = st.container()
        st.caption(t("Metod: Bidragskalkyl och nollpunktsanalys"))

    # Breakeven line chart
    if tb > 0 and bid["breakeven_units"] is not None:
        x_max = max(float(units_bid) * 1.3, bid["breakeven_units"] * 1.5)
        vol_range = np.linspace(0, x_max, 120)
        fig_be = go.Figure()
        fig_be.add_trace(go.Scatter(
            x=vol_range, y=vol_range * pris,
            name=t("Intäkt"), line={"color": COLORS["primary"], "width": 2},
        ))
        fig_be.add_trace(go.Scatter(
            x=vol_range, y=fasta + vol_range * rorlig,
            name=t("Total kostnad"), line={"color": COLORS["secondary"], "width": 2},
        ))
        fig_be.add_vline(
            x=bid["breakeven_units"],
            line_dash="dash", line_color=accent_color(),
            annotation_text=t("Nollpunkt: {0} st", format_number(bid['breakeven_units'], 0)),
            annotation_position="top right",
        )
        # Circular marker at the intersection of the revenue and cost lines.
        fig_be.add_trace(go.Scatter(
            x=[bid["breakeven_units"]], y=[bid["breakeven_revenue"]],
            mode="markers", name=t("Nollpunkt"),
            marker={
                "size": 13,
                "color": accent_color(),
                "line": {"width": 2, "color": "#FFFFFF"},
                "symbol": "circle",
            },
            hovertemplate="Nollpunkt<br>%{x:,.0f} st<br>%{y:,.0f} kr<extra></extra>",
        ))
        # In a break-even chart both lines rise to the right, so the
        # upper-left corner is empty; the legend sits inside it.
        apply_layout(
            fig_be,
            title=t("Nollpunktsdiagram (kr vs antal enheter)"),
            height=380,
            legend="inside",
        )
        # Label both axes and let Plotly expand the margins so the tick labels
        # and titles are never clipped.
        fig_be.update_xaxes(title_text=t("Antal enheter (st)"), automargin=True)
        fig_be.update_yaxes(title_text=t("Kronor (kr)"), automargin=True)
        with bid_charts_slot:
            show_chart(fig_be, summary=t(
                "Diagram: intäkt och total kostnad möts vid nollpunkten {0} st",
                format_number(bid["breakeven_units"], 0),
            ))

    # What-if: one factor at a time, ±10 %, no new inputs needed.
    sens_df = contribution_sensitivity(pris, rorlig, fasta, units_bid, step=0.10)
    _swing = (sens_df.iloc[:, 2] - sens_df.iloc[:, 0]).abs()
    with bid_sens_slot:
        st.html(ledger_table(
            [t("Faktor"), *[t(str(c)) for c in sens_df.columns]],
            [
                [t(str(idx)), *[display_minus(format_sek(v)) for v in row]]
                for idx, row in zip(sens_df.index, sens_df.to_numpy(), strict=True)
            ],
            caption=t("Känslighet: resultat vid ±10 %"),
        ))
        st.caption(
            t(
                "Varje rad ändrar en faktor i taget, allt annat lika. Resultatet är mest känsligt för {0}: ±10 % flyttar resultatet {1} åt vardera hållet.",
                t(_swing.idxmax()).lower(),
                format_sek(_swing.max() / 2),
            )
        )

    # Build inputs/outputs dicts for the explanation
    bid_inputs = {
        "pris_per_styck": pris,
        "rorlig_kostnad_per_styck": rorlig,
        "fasta_kostnader": fasta,
        "volym": int(units_bid),
    }
    bid_outputs = {
        "tackningsbidrag_per_styck": bid["tackningsbidrag_per_styck"],
        "resultat": bid["resultat"],
        "breakeven_units": bid["breakeven_units"],
        "sakerhetsmarginal_pct": bid["sakerhetsmarginal_pct"],
    }
    _render_llm_section(
        "bidrag",
        bid_inputs,
        bid_outputs,
        "bid",
        scenario_name=(st.session_state.get("bid_scenario_info") or {}).get("foretag_namn"),
        steps_text=lambda: steps_bidrag(pris, rorlig, fasta, units_bid),
        interpretation=interpret_bidrag(pris, rorlig, fasta, units_bid),
    )

    bid_df = pd.DataFrame({
        "Nyckeltal": [
            "Pris per styck (kr)", "Rörlig kostnad per styck (kr)",
            "Täckningsbidrag per styck (kr)",
            "Total intäkt (kr)", "Total rörlig kostnad (kr)",
            "Total täckningsbidrag (kr)", "Fasta kostnader (kr)", "Resultat (kr)",
            "Nollpunktsvolym (st)", "Nollpunktsintäkt (kr)",
            "Säkerhetsmarginal (st)", "Säkerhetsmarginal (%)",
        ],
        "Värde": [
            format_sek(bid["pris"], 2),
            format_sek(bid["rorlig_kostnad_per_styck"], 2),
            format_sek(bid["tackningsbidrag_per_styck"], 2),
            format_sek(bid["total_intakt"]),
            format_sek(bid["total_rorlig_kostnad"]),
            format_sek(bid["total_tackningsbidrag"]),
            format_sek(bid["fasta_kostnader"]),
            format_sek(bid["resultat"]),
            f"{int(bid['breakeven_units'])}" if bid["breakeven_units"] else "-",
            format_sek(bid["breakeven_revenue"]) if bid["breakeven_revenue"] else "-",
            f"{int(bid['sakerhetsmarginal_units'])}" if bid["sakerhetsmarginal_units"] else "-",
            format_percent(bid["sakerhetsmarginal_pct"]) if bid["sakerhetsmarginal_pct"] else "-",
        ],
    })
    # The key-figure sheet holds formatted text, so the chart reads from a
    # numeric overview sheet instead.
    bid_overview = pd.DataFrame({
        "Post": ["Total intäkt", "Rörliga kostnader", "Fasta kostnader", "Resultat"],
        "Belopp (kr)": [
            bid["total_intakt"], bid["total_rorlig_kostnad"], fasta, bid["resultat"],
        ],
    })
    bid_sens_export = sens_df.reset_index().rename(columns={"index": "Faktor"})
    bid_header_lines = scenario_header_lines(st.session_state.get("bid_scenario_info"))
    bid_charts = {
        "Resultatoversikt": [{
            "type": "column",
            "title": "Intäkter, kostnader och resultat",
            "categories": table_range("A", len(bid_overview), bid_header_lines),
            "values": table_range("B", len(bid_overview), bid_header_lines),
            "position": "D2",
            "y_axis_title": "Belopp (kr)",
        }],
    }
    xlsx_bid = cached_excel(
        {
            "Bidragskalkyl": bid_df,
            "Resultatoversikt": bid_overview,
            "Kanslighet": bid_sens_export,
        },
        header_lines=bid_header_lines or None,
        charts=bid_charts,
    )
    toolbar_download(
        bid_export_slot,
        t("Exportera till Excel"),
        data=xlsx_bid,
        file_name="bidragskalkyl.xlsx",
        mime=_XLSX_MIME,
        key="bid_export",
    )

    if toolbar_reset(bid_reset_slot, t("Återställ"), key="bid_reset_autosave"):
        clear_state("kalkyl_bidrag")
        st.session_state["_reset_bid"] = True
        st.rerun()

# ===========================================================================
# TAB 3 — ABC-KALKYL
# ===========================================================================

with tab_abc:
    # Autosave: restore saved ABC tables before widgets render
    _abc_saved = load_state("kalkyl_abc")
    if _abc_saved is not None:
        _abc_act_rows = link_records(
            _abc_saved, "abc_act_records",
            ("Aktivitet", "Total kostnad (kr)", "Kostnadsdrivare", "Total drivvolym"),
            ("Aktivitet", "Kostnadsdrivare"),
        )
        _abc_prod_rows = link_records(
            _abc_saved, "abc_prod_records",
            ("Produkt", "Direkt kostnad (kr)", "Enheter"), ("Produkt",),
        )
        try:
            _set_abc_base(
                pd.DataFrame(_abc_act_rows)
                if _abc_act_rows is not None else st.session_state.abc_act_df,
                pd.DataFrame(_abc_prod_rows)
                if _abc_prod_rows is not None else st.session_state.abc_prod_df,
            )
        except (ValueError, TypeError):
            pass

    _abc_scenario, _abc_code, _ = render_scenario_controls("abc", "kalkyl_abc")
    if _abc_scenario is not None:
        try:
            _gen_acts = _abc_scenario.get("activities", [])
            _set_abc_base(
                _activities_to_df(_gen_acts),
                _products_to_df(_abc_scenario.get("products", []), _gen_acts),
            )
        except (KeyError, TypeError, ValueError):
            # Surfaced after the rerun so the student knows why the tables
            # did not change.
            st.session_state["abc_scenario_warning"] = True
        finish_scenario("abc", "kalkyl_abc", _abc_scenario, _abc_code)

    if st.session_state.pop("abc_scenario_warning", False):
        st.warning(
            t("Det genererade företaget hade ett oväntat format för "
            "aktiviteter/produkter, så tabellerna behåller sina tidigare "
            "värden. Generera gärna ett nytt exempelföretag.")
        )
    render_scenario_info("abc")

    col_a, col_b = st.columns(2)

    with col_a:
        st.subheader(t("Aktiviteter"))
        act_df: pd.DataFrame = st.data_editor(
            st.session_state.abc_act_df,
            num_rows="dynamic",
            width="stretch",
            key="abc_act_de",
            column_config={
                "Aktivitet": st.column_config.TextColumn(t("Aktivitet"), required=True),
                "Total kostnad (kr)": st.column_config.NumberColumn(t("Total kostnad (kr)"), min_value=0.0),
                "Kostnadsdrivare": st.column_config.TextColumn(t("Kostnadsdrivare")),
                "Total drivvolym": st.column_config.NumberColumn(t("Total drivvolym"), min_value=0.01),
            },
        )

    act_names_now = [
        str(n) for n in act_df["Aktivitet"].tolist() if isinstance(n, str) and n.strip()
    ] if "Aktivitet" in act_df.columns else []

    with col_b:
        st.subheader(t("Produkter / tjänster"))
        prod_df: pd.DataFrame = st.data_editor(
            _align_products(st.session_state.abc_prod_df, act_names_now),
            num_rows="dynamic",
            width="stretch",
            key="abc_prod_de",
            column_config={
                "Produkt": st.column_config.TextColumn(t("Produkt"), required=True),
                "Direkt kostnad (kr)": st.column_config.NumberColumn(t("Direkt kostnad (kr)"), min_value=0.0),
                "Enheter": st.column_config.NumberColumn(t("Enheter"), min_value=0.01),
            },
        )
        st.caption(
            t("Varje aktivitet får automatiskt en kolumn här. Fyll i hur mycket "
            "av kostnadsdrivaren varje produkt förbrukar.")
        )

    # Autosave ABC tables as JSON serializable record lists
    save_state(
        "kalkyl_abc",
        {
            "abc_act_records": act_df.to_dict(orient="records"),
            "abc_prod_records": prod_df.to_dict(orient="records"),
        },
    )

    abc_export_slot, abc_reset_slot = results_toolbar()

    def _num(value: object, default: float) -> float:
        try:
            out = float(value)  # type: ignore[arg-type]
        except (TypeError, ValueError):
            return default
        return default if pd.isna(out) else out

    activities = [
        {
            "name": str(row["Aktivitet"]),
            "total_cost": _num(row.get("Total kostnad (kr)"), 0.0),
            "cost_driver": str(row.get("Kostnadsdrivare") or ""),
            "total_driver_volume": _num(row.get("Total drivvolym"), 1.0) or 1.0,
        }
        for _, row in act_df.iterrows()
        if isinstance(row.get("Aktivitet"), str) and row.get("Aktivitet").strip()
    ]
    act_names = [a["name"] for a in activities]

    products_list = []
    for _, row in prod_df.iterrows():
        if not isinstance(row.get("Produkt"), str) or not row.get("Produkt").strip():
            continue
        consumption = {
            name: _num(row[name], 0.0) if name in prod_df.columns else 0.0
            for name in act_names
        }
        products_list.append({
            "name": str(row["Produkt"]),
            "direct_cost": _num(row.get("Direkt kostnad (kr)"), 0.0),
            "driver_consumption": consumption,
            "units": _num(row.get("Enheter"), 1.0) or 1.0,
        })

    if not activities:
        st.warning(t("Lägg till minst en aktivitet i tabellen ovan."))
    elif not products_list:
        st.warning(t("Lägg till minst en produkt/tjänst i tabellen ovan."))
    else:
        try:
            abc_result = abc_calc(activities, products_list)
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            # No str(exc): raw technical detail must not leak into the
            # Swedish UI.
            abc_result = None
            st.html(callout(
                "negative",
                t("Beräkningen kunde inte genomföras."),
                t("Kontrollera att alla aktiviteter har drivvolymer större än noll "
                  "och att produkttabellens kolumner matchar aktivitetsnamnen."),
            ))

        if abc_result is not None:
            # Cost the products do not consume is never allocated, and the
            # totals would just come out lower without a word.
            gaps = abc_unallocated(activities, products_list)
            if gaps:
                _gap_total = sum(g["unallocated"] for g in gaps)
                _gap_lines = "\n".join(
                    t(
                        "- **{0}**: {1} i kostnad, {2} fördelat, {3} {4}",
                        g["name"],
                        format_sek(g["total_cost"]),
                        format_sek(g["allocated"]),
                        format_sek(g["unallocated"]),
                        t("ofördelat") if g["unallocated"] > 0 else t("överfördelat"),
                    )
                    for g in gaps
                )
                st.warning(
                    t(
                        "Produkterna förbrukar inte hela drivvolymen, så {0} av aktivitetskostnaden {1}:\n\n{2}\n\nKontrollera att produkternas förbrukning summerar till aktivitetens totala drivvolym.",
                        format_sek(abs(_gap_total)),
                        t('fördelas inte') if _gap_total > 0 else t('fördelas för mycket'),
                        _gap_lines,
                    )
                )

            st.subheader(t("Kostnadsfördelning per produkt"))
            # Display copy only: readable headers, Swedish number format and
            # a Summa row. The export below keeps the raw frame.
            abc_display = abc_result.rename(columns={
                **{a: f"{a} (kr)" for a in act_names if a in abc_result.columns},
                "direkt_kostnad": "Direkt kostnad (kr)",
                "indirekt_kostnad_totalt": "Indirekt kostnad totalt (kr)",
                "total_kostnad": "Total kostnad (kr)",
                "kostnad_per_styck": "Kostnad per styck (kr)",
            })
            abc_display = abc_display.rename_axis("Produkt").reset_index()
            abc_display["Produkt"] = abc_display["Produkt"].astype(str)
            fin_dataframe(
                abc_display,
                money=[c for c in abc_display.columns if c != "Produkt"],
                money_decimals={"Kostnad per styck (kr)": 2},
                text=("Produkt",),
                total_row="Summa",
                total_skip=("Kostnad per styck (kr)",),
            )

            fig_abc = go.Figure()
            product_names = abc_result.index.tolist()

            fig_abc.add_trace(go.Bar(
                name=t("Direkt kostnad"),
                x=product_names,
                y=abc_result["direkt_kostnad"].tolist(),
                marker_color=COLORS["primary"],
            ))
            for i, act in enumerate(activities):
                aname = act["name"]
                if aname in abc_result.columns:
                    fig_abc.add_trace(go.Bar(
                        name=aname,
                        x=product_names,
                        y=abc_result[aname].tolist(),
                        marker_color=PALETTE[(i + 1) % len(PALETTE)],
                    ))
            fig_abc.update_layout(barmode="stack")
            apply_layout(fig_abc, title=t("Kostnadsfördelning per produkt/tjänst (kr)"), height=380)
            show_chart(fig_abc)
            st.html(abc_chain(activities, products_list))

            fig_abc_flow = abc_flow(
                activities,
                {
                    name: {
                        a["name"]: float(abc_result.loc[name, a["name"]])
                        for a in activities if a["name"] in abc_result.columns
                    }
                    for name in product_names
                },
                {name: float(abc_result.loc[name, "direkt_kostnad"]) for name in product_names},
            )
            if fig_abc_flow is not None:
                show_chart(fig_abc_flow)

            # ABC against a traditional single overhead rate: the point of
            # ABC is to reveal which products the traditional method
            # cross-subsidises.
            st.subheader(t("ABC jämfört med traditionell fördelning"))
            cmp = abc_vs_traditional(abc_result)
            # ABC above traditional means the single rate under-costs the
            # product (it is cross-subsidised), and the other way round.
            _cmp_verdict = [
                "Traditionell överkalkylerar" if s < -0.005
                else "Traditionell underkalkylerar" if s > 0.005
                else "Ingen skillnad"
                for s in cmp["skillnad"]
            ]
            cmp_display = pd.DataFrame({
                "Produkt": [str(n) for n in cmp.index],
                "Omkostnader ABC": cmp["abc_overhead"].to_numpy(),
                "Omkostnader traditionell": cmp["traditional_overhead"].to_numpy(),
                "Skillnad (ABC − trad.)": cmp["skillnad"].to_numpy(),
                "Bedömning": _cmp_verdict,
                "Per styck ABC": cmp["abc_per_styck"].to_numpy(),
                "Per styck traditionell": cmp["traditionell_per_styck"].to_numpy(),
            })
            _cmp_per_unit = ("Per styck ABC", "Per styck traditionell")
            fin_dataframe(
                cmp_display,
                money=[
                    "Omkostnader ABC", "Omkostnader traditionell",
                    "Skillnad (ABC − trad.)", *_cmp_per_unit,
                ],
                money_decimals=dict.fromkeys(_cmp_per_unit, 2),
                text=("Produkt", "Bedömning"),
                total_row="Summa",
                total_skip=_cmp_per_unit,
            )
            fig_cmp = go.Figure([
                go.Bar(
                    name=t("ABC"), x=product_names, y=cmp["abc_per_styck"].tolist(),
                    marker_color=COLORS["primary"],
                ),
                go.Bar(
                    name=t("Traditionell"), x=product_names,
                    y=cmp["traditionell_per_styck"].tolist(),
                    marker_color=COLORS["secondary"],
                ),
            ])
            fig_cmp.update_layout(barmode="group")
            apply_layout(fig_cmp, title=t("Kostnad per styck: ABC vs traditionell (kr)"), height=340)
            show_chart(fig_cmp)
            _cmp_rows = [
                {
                    "name": name,
                    "abc_overhead": float(cmp.loc[name, "abc_overhead"]),
                    "traditional_overhead": float(cmp.loc[name, "traditional_overhead"]),
                    "kostnad_per_styck": float(abc_result.loc[name, "kostnad_per_styck"]),
                }
                for name in product_names
            ]
            abc_interpretation = interpret_abc(_cmp_rows)
            st.html(callout("info", t("Tolkning."), abc_interpretation))
            st.caption(
                t("Traditionell fördelning: samma totala omkostnader fördelas i "
                "proportion till produkternas direkta kostnad (ett enda påläggstal).")
            )

            # Build inputs/outputs dicts for the explanation
            abc_inputs_llm = {
                "aktiviteter": str([a["name"] for a in activities]),
                "produkter": str([p["name"] for p in products_list]),
            }
            abc_outputs_llm = {}
            for _, row in abc_result.iterrows():
                abc_outputs_llm[f"{row.name}_total_kostnad"] = float(
                    row["total_kostnad"]
                )
                if "kostnad_per_styck" in abc_result.columns:
                    abc_outputs_llm[f"{row.name}_kostnad_per_styck"] = float(
                        row["kostnad_per_styck"]
                    )
            _render_llm_section(
                "abc",
                abc_inputs_llm,
                abc_outputs_llm,
                "abc",
                scenario_name=(st.session_state.get("abc_scenario_info") or {}).get("foretag_namn"),
                steps_text=lambda: steps_abc(activities, products_list),
                interpretation=abc_interpretation,
            )

            abc_export_df = abc_result.reset_index().rename(columns={"index": "Produkt"})
            abc_cmp_export = cmp.reset_index().rename(columns={
                "index": "Produkt",
                "abc_overhead": "Omkostnader ABC",
                "traditional_overhead": "Omkostnader traditionell",
                "skillnad": "Skillnad",
                "abc_per_styck": "Per styck ABC",
                "traditionell_per_styck": "Per styck traditionell",
            })
            abc_header_lines = scenario_header_lines(st.session_state.get("abc_scenario_info"))
            _abc_total_col_idx = list(abc_export_df.columns).index("total_kostnad")
            _abc_total_col_letter = chr(ord("A") + _abc_total_col_idx)
            abc_charts = {
                "ABC-kalkyl": [
                    {
                        "type": "column",
                        "title": "Total kostnad per produkt",
                        "categories": table_range("A", len(abc_export_df), abc_header_lines),
                        "values": table_range(_abc_total_col_letter, len(abc_export_df), abc_header_lines),
                        "position": f"A{len(abc_header_lines) + len(abc_export_df) + 4}",
                        "y_axis_title": "Belopp (kr)",
                    }
                ],
                "ABC vs traditionell": [
                    {
                        "type": "column",
                        "title": "Skillnad i omkostnader (ABC − traditionell)",
                        "categories": table_range("A", len(abc_cmp_export), abc_header_lines),
                        "values": table_range("D", len(abc_cmp_export), abc_header_lines),
                        "position": f"A{len(abc_header_lines) + len(abc_cmp_export) + 4}",
                        "y_axis_title": "Belopp (kr)",
                    }
                ],
            }
            xlsx_abc = cached_excel(
                {"ABC-kalkyl": abc_export_df, "ABC vs traditionell": abc_cmp_export},
                header_lines=abc_header_lines or None,
                charts=abc_charts,
            )
            toolbar_download(
                abc_export_slot,
                t("Exportera till Excel"),
                data=xlsx_abc,
                file_name="abc_kalkyl.xlsx",
                mime=_XLSX_MIME,
                key="abc_export",
            )

    st.caption(t("Metod: Aktivitetsbaserad kalkylering (ABC)"))

    if toolbar_reset(abc_reset_slot, t("Återställ till standardvärden"), key="abc_reset_autosave"):
        clear_state("kalkyl_abc")
        _set_abc_base(
            _activities_to_df(_ABC_DEFAULT_ACT),
            _products_to_df(_ABC_DEFAULT_PROD, _ABC_DEFAULT_ACT),
        )
        st.rerun()

# One share link for the whole page: the URL holds the inputs of every tab.
# Rendered last (after every save_state) into the header's action slot.
render_share_link(header_actions)

module_footer("kalkyl")
st.html(footer_note(updated=APP_UPDATED))

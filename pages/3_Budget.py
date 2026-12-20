"""Budget och budgetering - three linked budgets plus a monthly cash budget.

All UI strings in Swedish.

Steg 1-3 build resultat-, likviditets- and balansbudget for the year.
Inputs that mean the same thing in two steps (investments, depreciation,
opening cash) are entered once and shown read-only in the later step, so
the balance sheet always balances when the opening balance does.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.budget import (
    MONTHS,
    PERIODISERING_POSTS,
    PERIODS,
    SEASON_PROFILES,
    aggregate_periods,
    balance_opening_equity,
    build_balansbudget,
    build_likviditetsbudget,
    build_manadsbudget,
    build_manadsresultat,
    build_periodisering,
    build_resultatbudget,
    compute_key_ratios,
    opening_balance_totals,
    opening_key_ratios,
    validate_budget_balance,
)
from utils.charts import COLORS, PALETTE, apply_layout, color_by_sign, show_chart
from utils.explain import interpret_budget
from utils.export import table_range
from utils.formatting import (
    display_minus,
    format_number,
    format_percent,
    format_sek,
    format_signed_sek,
)
from utils.i18n import t, t_frame
from utils.page_blocks import (
    cached_excel,
    chart_switch,
    finish_scenario,
    render_qa_chat,
    render_scenario_controls,
    render_scenario_info,
    render_share_link,
    results_toolbar,
    scenario_header_lines,
    toolbar_download,
)
from utils.prompts import (
    FALLBACK_TEMPLATES,
    TUTOR_REQUIRED_SECTIONS,
    build_budget_consistency_prompt,
)
from utils.state_save import (
    clear_state,
    load_state,
    restore_number,
    save_state,
)
from utils.tables import (
    bar_table_html,
    fin_dataframe,
    likviditet_rows,
    resultat_rows,
    statement_table,
)
from utils.tutor import render_tutor_explanation, tutor_panel
from utils.ui import (
    APP_UPDATED,
    BUDGET_VS_RAKNING_HELP,
    TOKENS,
    callout,
    carried_values_html,
    footer_note,
    info_tooltip,
    inject_css,
    kpi_card,
    module_footer,
    page_header,
    render_kpi_grid,
    render_kpi_row,
    render_sidebar,
    show_amount_caption,
    stamp,
    stepper_controls,
    t_account,
)

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Budget och budgetering, Ekonomistyrning",
    layout="wide",
    initial_sidebar_state="auto",
)
inject_css()
render_sidebar("budget")

# ---------------------------------------------------------------------------
# Constants — default budget scenario (generic Swedish small company)
# ---------------------------------------------------------------------------

_DEFAULT_REVENUES = {"Försäljning": 12_000_000.0}
_DEFAULT_COSTS = {
    "Rörliga kostnader": 4_800_000.0,
    "Personalkostnader": 3_200_000.0,
    "Lokalkostnader": 800_000.0,
    "Avskrivningar": 600_000.0,
    "Övriga kostnader": 400_000.0,
    "Finansiella kostnader": 200_000.0,
}
_DEFAULT_OPENING_BALANCE = {
    "Anläggningstillgångar": 3_000_000.0,
    "Lager": 500_000.0,
    "Kundfordringar": 800_000.0,
    "Likvida medel": 500_000.0,
    "Eget kapital": 3_200_000.0,
    "Långsiktiga skulder": 1_200_000.0,
    "Leverantörsskulder": 400_000.0,
}
_DEFAULT_SKATTESATS = 20.6
_DEFAULT_OPENING_CASH = 500_000.0
_DEFAULT_KUNDFORDRINGAR_DAGAR = 30.0
_DEFAULT_LEVERANTORSSKULDER_DAGAR = 30.0
_DEFAULT_LAGER_DAGAR = 45.0
_DEFAULT_INVESTERINGAR = 500_000.0
_DEFAULT_FINANSIERING = 300_000.0
_DEFAULT_SEASON = "Jämn"
_DEFAULT_INV_MANAD = 3
_DEFAULT_FIN_MANAD = 3
_DEFAULT_FORUTBETALT = 0.0
_DEFAULT_LOKAL_FORSKOTT = False

def _load_defaults() -> None:
    """Load deterministic exempelföretag defaults into session state."""
    st.session_state["bud_forsaljning"] = _DEFAULT_REVENUES["Försäljning"]
    st.session_state["bud_rorliga"] = _DEFAULT_COSTS["Rörliga kostnader"]
    st.session_state["bud_personal"] = _DEFAULT_COSTS["Personalkostnader"]
    st.session_state["bud_lokal"] = _DEFAULT_COSTS["Lokalkostnader"]
    st.session_state["bud_avskrivningar"] = _DEFAULT_COSTS["Avskrivningar"]
    st.session_state["bud_ovriga"] = _DEFAULT_COSTS["Övriga kostnader"]
    st.session_state["bud_finansiella"] = _DEFAULT_COSTS["Finansiella kostnader"]
    st.session_state["bud_skattesats"] = _DEFAULT_SKATTESATS
    st.session_state["bud_opening_cash"] = _DEFAULT_OPENING_CASH
    st.session_state["bud_kf_dagar"] = _DEFAULT_KUNDFORDRINGAR_DAGAR
    st.session_state["bud_ls_dagar"] = _DEFAULT_LEVERANTORSSKULDER_DAGAR
    st.session_state["bud_lager_dagar"] = _DEFAULT_LAGER_DAGAR
    st.session_state["bud_investeringar"] = _DEFAULT_INVESTERINGAR
    st.session_state["bud_finansiering"] = _DEFAULT_FINANSIERING
    st.session_state["bud_ob_anlaggning"] = _DEFAULT_OPENING_BALANCE["Anläggningstillgångar"]
    st.session_state["bud_ob_lager"] = _DEFAULT_OPENING_BALANCE["Lager"]
    st.session_state["bud_ob_kundfordringar"] = _DEFAULT_OPENING_BALANCE["Kundfordringar"]
    st.session_state["bud_ob_likvida"] = _DEFAULT_OPENING_BALANCE["Likvida medel"]
    st.session_state["bud_ob_eget_kapital"] = _DEFAULT_OPENING_BALANCE["Eget kapital"]
    st.session_state["bud_ob_langsiktiga"] = _DEFAULT_OPENING_BALANCE["Långsiktiga skulder"]
    st.session_state["bud_ob_leverantorsskulder"] = _DEFAULT_OPENING_BALANCE["Leverantörsskulder"]
    st.session_state["bud_season_profile"] = _DEFAULT_SEASON
    st.session_state["bud_season_weights"] = list(SEASON_PROFILES[_DEFAULT_SEASON])
    st.session_state["bud_inv_manad"] = _DEFAULT_INV_MANAD
    st.session_state["bud_fin_manad"] = _DEFAULT_FIN_MANAD
    st.session_state["bud_forutbetalt"] = _DEFAULT_FORUTBETALT
    st.session_state["bud_lokal_forskott"] = _DEFAULT_LOKAL_FORSKOTT


# ---------------------------------------------------------------------------
# Session state initialization
# ---------------------------------------------------------------------------

if "bud_forsaljning" not in st.session_state:
    _load_defaults()

# Numeric budget inputs, used by autosave.
_BUD_STATE_KEYS: tuple[str, ...] = (
    "bud_forsaljning", "bud_rorliga", "bud_personal", "bud_lokal",
    "bud_avskrivningar", "bud_ovriga", "bud_finansiella", "bud_skattesats",
    "bud_opening_cash", "bud_kf_dagar", "bud_ls_dagar", "bud_lager_dagar",
    "bud_investeringar", "bud_finansiering", "bud_ob_anlaggning",
    "bud_ob_lager", "bud_ob_kundfordringar", "bud_ob_likvida",
    "bud_ob_eget_kapital", "bud_ob_langsiktiga", "bud_ob_leverantorsskulder",
    "bud_forutbetalt",
)

# Monthly-budget inputs (not plain floats) live next to them.
st.session_state.setdefault("bud_season_profile", _DEFAULT_SEASON)
st.session_state.setdefault("bud_season_weights", list(SEASON_PROFILES[_DEFAULT_SEASON]))
st.session_state.setdefault("bud_inv_manad", _DEFAULT_INV_MANAD)
st.session_state.setdefault("bud_fin_manad", _DEFAULT_FIN_MANAD)
st.session_state.setdefault("bud_forutbetalt", _DEFAULT_FORUTBETALT)
st.session_state.setdefault("bud_lokal_forskott", _DEFAULT_LOKAL_FORSKOTT)

# Autosave: restore saved values once per session, before widgets render.
_bud_saved = load_state("budget")
if _bud_saved is not None:
    # Bounds are the min_value and max_value of the matching inp_ widgets.
    for _k in _BUD_STATE_KEYS:
        if _k in ("bud_finansiering", "bud_ob_likvida"):
            restore_number(_bud_saved, _k, lo=None)
        elif _k == "bud_skattesats":
            restore_number(_bud_saved, _k, hi=100.0)
        elif _k.endswith("_dagar"):
            restore_number(_bud_saved, _k, hi=365.0)
        else:
            restore_number(_bud_saved, _k)
    _profile = str(_bud_saved.get("bud_season_profile", ""))
    if _profile in SEASON_PROFILES or _profile == "Egen":
        st.session_state["bud_season_profile"] = _profile
    _weights = _bud_saved.get("bud_season_weights")
    if isinstance(_weights, list) and len(_weights) == 12:
        st.session_state["bud_season_weights"] = [
            float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) else 0.0
            for x in _weights
        ]
    for _k in ("bud_inv_manad", "bud_fin_manad"):
        restore_number(_bud_saved, _k, lo=1, hi=12, integer=True)
    if isinstance(_bud_saved.get("bud_lokal_forskott"), bool):
        st.session_state["bud_lokal_forskott"] = _bud_saved["bud_lokal_forskott"]

# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

# The right-hand slot gets the share popover at the end of the script.
header_actions = page_header(
    eyebrow=t("03 · BUDGET"),
    title=t("Går budgeten ihop?"),
)

# Status stepper: real controls, filled once every step is computed. Every
# step is still computed on every run (later steps use earlier results);
# CSS shows only the current one.
_BUD_STEPS = 5
stepper_slot = st.container()
_bud_step = min(max(int(st.session_state.get("bud_step", 1) or 1), 1), _BUD_STEPS)
st.html(
    "<style>"
    + "".join(
        f'div[data-testid="stExpander"]:has(.eks-step-marker[data-step="{n}"]),'
        f".st-key-eks_bud_step_{n} {{ display: none; }}"
        for n in range(1, _BUD_STEPS + 1)
        if n != _bud_step
    )
    + "</style>"
)


def _step_marker(step: int) -> str:
    return f'<span class="eks-step-marker" data-step="{step}" hidden></span>'


def _set_bud_step(step: int) -> None:
    st.session_state["bud_step"] = min(max(step, 1), _BUD_STEPS)


# Hover tooltip clarifying budget (plan) vs. resultaträkning/balansräkning (utfall)
st.html(
    info_tooltip(
        t("Budget vs. resultaträkning/balansräkning – vad är skillnaden?"),
        t(BUDGET_VS_RAKNING_HELP),
    )
)

# ---------------------------------------------------------------------------
# Scenario controls at top: LLM driven exempelföretag plus deterministic preset
# ---------------------------------------------------------------------------

# Writes generated values directly into the bud_* session_state keys before
# the widgets render, so the forms below pick them up.
_bud_scenario, _bud_code, bud_reset_clicked = render_scenario_controls(
    "bud", "budget", reset_label=t("Återställ standardvärden")
)

if bud_reset_clicked:
    clear_state("budget")
    _load_defaults()
    st.session_state.pop("bud_scenario_info", None)
    st.rerun()


_PERIOD_NOUN = {"Månad": "månad", "Kvartal": "kvartal", "Helår": "år"}


def _with_total(view: pd.DataFrame, full: pd.DataFrame, period: str) -> pd.DataFrame:
    """Add the year's "Totalt" column to a month or quarter view."""
    if period == "Helår" or "Totalt" not in full.columns:
        return view
    out = view.copy()
    out["Totalt"] = full["Totalt"]
    return out


def _income_vs_costs_figure(resultat_df: pd.DataFrame) -> go.Figure:
    """Column alternative to the waterfall: revenue, stacked costs, result."""
    values = dict(zip(resultat_df["Post"], resultat_df["Belopp"], strict=True))
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=[t("Intäkter")], y=[values.get("Försäljning", 0.0)],
        name=t("Försäljning"), marker_color=COLORS["primary"],
    ))
    # Seven cost posts, one colour each: the four non-primary categorical
    # colours, the brass accent and two neutral tones (the palette has no
    # green or red, which mean profit and loss here).
    cost_colors = {
        "Rörliga kostnader": PALETTE[1],
        "Personalkostnader": PALETTE[2],
        "Lokalkostnader": PALETTE[3],
        "Avskrivningar": PALETTE[4],
        "Övriga kostnader": COLORS["accent"],
        "Finansiella kostnader": TOKENS["reference"],
        "Skatt": TOKENS["text_tertiary"],
    }
    for post, color in cost_colors.items():
        amount = -float(values.get(post, 0.0))
        if abs(amount) < 0.5:
            continue
        fig.add_trace(go.Bar(
            x=[t("Kostnader")], y=[amount], name=t(post), marker_color=color,
        ))
    result = float(values.get("Årets resultat", 0.0))
    fig.add_trace(go.Bar(
        x=[t("Årets resultat")], y=[result], name=t("Årets resultat"),
        marker_color=color_by_sign(result),
        text=[format_sek(result)], textposition="outside",
    ))
    fig.update_layout(barmode="stack")
    fig.update_traces(hovertemplate="%{fullData.name}: %{y:,.0f} kr<extra></extra>")
    apply_layout(fig, title=t("Intäkter, kostnader och resultat (kr)"), height=440)
    fig.update_layout(legend_traceorder="normal")
    return fig


def _cash_bridge_figure(likviditet_df: pd.DataFrame, component_posts: list[str]) -> go.Figure:
    """Waterfall alternative: opening cash, each cash flow, closing cash."""
    values = dict(zip(likviditet_df["Post"], likviditet_df["Belopp"], strict=True))
    posts = ["Likvida medel IB", *component_posts, "Likvida medel UB"]
    measures = ["absolute", *["relative"] * len(component_posts), "total"]
    amounts = [float(values.get(p, 0.0)) for p in posts]
    fig = go.Figure(go.Waterfall(
        orientation="v",
        measure=measures,
        x=[t(p) for p in posts],
        y=amounts,
        connector=dict(line=dict(color=COLORS["neutral"])),
        increasing=dict(marker=dict(color=COLORS["success"])),
        decreasing=dict(marker=dict(color=COLORS["danger"])),
        totals=dict(marker=dict(color=COLORS["primary"])),
        text=[format_sek(a) if m != "relative" else "" for a, m in zip(amounts, measures, strict=True)],
        textposition="outside",
        hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
    ))
    apply_layout(fig, title=t("Från ingående till utgående kassa (kr)"), height=400)
    fig.update_layout(xaxis_tickangle=-25)
    return fig


def _num_or(src: dict, key: str, default: float) -> float:
    try:
        return float(src.get(key, default))
    except (TypeError, ValueError):
        return default


def _opening(post: str) -> float:
    """Current opening balance for ``post`` (kundfordringar, lager, ...).

    Prefers the steg 3 widget value, which already holds a just-submitted
    edit at the start of the run, over the stored value.
    """
    widget = st.session_state.get(f"inp_ob_{post}")
    if widget is not None:
        return float(widget)
    return float(st.session_state.get(f"bud_ob_{post}", 0.0))


if _bud_scenario is not None:
    # The inputs keep their own widget state (inp_*), which wins over the
    # bud_* values below. Dropping it lets every input show the new company.
    for _widget_key in [k for k in st.session_state if str(k).startswith("inp_")]:
        del st.session_state[_widget_key]
    intakter = _bud_scenario.get("intakter") or {}
    kostnader = _bud_scenario.get("kostnader") or {}
    balansposter = _bud_scenario.get("balansposter") or {}
    st.session_state["bud_forsaljning"] = _num_or(
        intakter, "Försäljning", _DEFAULT_REVENUES["Försäljning"]
    )
    for _state_key, _post in (
        ("bud_rorliga", "Rörliga kostnader"),
        ("bud_personal", "Personalkostnader"),
        ("bud_lokal", "Lokalkostnader"),
        ("bud_avskrivningar", "Avskrivningar"),
        ("bud_ovriga", "Övriga kostnader"),
        ("bud_finansiella", "Finansiella kostnader"),
    ):
        st.session_state[_state_key] = _num_or(kostnader, _post, _DEFAULT_COSTS[_post])
    # A generated company is scaled and rounded post by post, so its
    # opening balance can be a few hundred kronor off. Equity absorbs the
    # difference, otherwise the closing balance could never balance.
    _ob = balance_opening_equity({
        _post: _num_or(balansposter, _post, _DEFAULT_OPENING_BALANCE[_post])
        for _post in _DEFAULT_OPENING_BALANCE
    })
    for _state_key, _post in (
        ("bud_ob_anlaggning", "Anläggningstillgångar"),
        ("bud_ob_lager", "Lager"),
        ("bud_ob_kundfordringar", "Kundfordringar"),
        ("bud_ob_likvida", "Likvida medel"),
        ("bud_ob_eget_kapital", "Eget kapital"),
        ("bud_ob_langsiktiga", "Långsiktiga skulder"),
        ("bud_ob_leverantorsskulder", "Leverantörsskulder"),
    ):
        st.session_state[_state_key] = _ob[_post]
    # Steg 2 owns the opening cash and steg 3 mirrors it, so the company's
    # cash goes into the steg 2 key to keep its opening balance intact.
    st.session_state["bud_opening_cash"] = _ob["Likvida medel"]
    finish_scenario("bud", "budget", _bud_scenario, _bud_code)

render_scenario_info("bud")

# Results toolbar: the export is filled in at the end of the script, once
# every budget is computed. Reset lives in the scenario row above.
bud_export_slot, _ = results_toolbar()

# ===========================================================================
# STEG 1 — RESULTATBUDGET
# ===========================================================================

with st.expander(t("Steg 1: Resultatbudget"), expanded=True):
    st.html(_step_marker(1))
    col_in1, col_res1 = st.columns([1, 2], gap="large")

    with col_in1:
        st.markdown(t("**Intäkter**"))
        forsaljning = st.number_input(
            t("Försäljning (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_forsaljning"]),
            step=100_000.0,
            format="%.0f",
            key="inp_forsaljning",
            help=t("Budgeterad total försäljning för perioden"),
        )
        show_amount_caption(forsaljning)
        st.session_state["bud_forsaljning"] = forsaljning

        st.markdown(t("**Kostnader**"))
        # Two-column grid keeps the submit button above the fold. A
        # wrapping row (not st.columns) drops to one column when the
        # input column is too narrow for two fields (1024 px viewports).
        cost_row = st.container(horizontal=True, gap="small", key="eks_bud_costs")
        cost_left, cost_right = cost_row.container(), cost_row.container()
        with cost_left:
            rorliga = st.number_input(
                t("Rörliga kostnader (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_rorliga"]),
                step=100_000.0,
                format="%.0f",
                key="inp_rorliga",
                help=t("Rörliga kostnader (material, varor, etc.)"),
            )
            show_amount_caption(rorliga)
            st.session_state["bud_rorliga"] = rorliga
            lokal = st.number_input(
                t("Lokalkostnader (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_lokal"]),
                step=50_000.0,
                format="%.0f",
                key="inp_lokal",
                help=t("Hyra, el, uppvärmning"),
            )
            show_amount_caption(lokal)
            st.session_state["bud_lokal"] = lokal
            ovriga = st.number_input(
                t("Övriga kostnader (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_ovriga"]),
                step=50_000.0,
                format="%.0f",
                key="inp_ovriga",
                help=t("Övriga externa kostnader"),
            )
            show_amount_caption(ovriga)
            st.session_state["bud_ovriga"] = ovriga
        with cost_right:
            personal = st.number_input(
                t("Personalkostnader (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_personal"]),
                step=100_000.0,
                format="%.0f",
                key="inp_personal",
                help=t("Löner, sociala avgifter, pensioner"),
            )
            show_amount_caption(personal)
            st.session_state["bud_personal"] = personal
            avskrivningar = st.number_input(
                t("Avskrivningar (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_avskrivningar"]),
                step=50_000.0,
                format="%.0f",
                key="inp_avskrivningar",
                help=t("Planmässiga avskrivningar på anläggningstillgångar"),
            )
            show_amount_caption(avskrivningar)
            st.session_state["bud_avskrivningar"] = avskrivningar
            finansiella = st.number_input(
                t("Finansiella kostnader (kr)"),
                min_value=0.0,
                value=float(st.session_state["bud_finansiella"]),
                step=10_000.0,
                format="%.0f",
                key="inp_finansiella",
                help=t("Räntor på lån och krediter"),
            )
            show_amount_caption(finansiella)
            st.session_state["bud_finansiella"] = finansiella

        skattesats = st.number_input(
            t("Skattesats (%)"),
            min_value=0.0,
            max_value=100.0,
            value=float(st.session_state["bud_skattesats"]),
            step=0.1,
            format="%g",
            key="inp_skattesats",
            help=t("Bolagsskattesats (standard 20,6 %)"),
        )
        st.session_state["bud_skattesats"] = skattesats

    with col_res1:
        # Build resultatbudget
        revenues = {"Försäljning": forsaljning}
        costs = {
            "Rörliga kostnader": rorliga,
            "Personalkostnader": personal,
            "Lokalkostnader": lokal,
            "Avskrivningar": avskrivningar,
            "Övriga kostnader": ovriga,
            "Finansiella kostnader": finansiella,
        }
        resultat_df = build_resultatbudget(revenues, costs, skattesats=skattesats / 100.0)

        # Extract key metrics
        arets_resultat = resultat_df.loc[
            resultat_df["Post"] == "Årets resultat", "Belopp"
        ].values[0]
        bruttoresultat = resultat_df.loc[
            resultat_df["Post"] == "Bruttoresultat", "Belopp"
        ].values[0]
        rorelseresultat = resultat_df.loc[
            resultat_df["Post"] == "Rörelseresultat", "Belopp"
        ].values[0]

        # KPI grid: the step's answer first; cards wrap to a new line
        # instead of clipping their values in the narrow results column.
        render_kpi_grid([
            kpi_card(
                t("Årets resultat"),
                format_sek(arets_resultat),
                variant="success" if arets_resultat >= 0 else "danger",
                size="hero",
            ),
            kpi_card(
                t("Bruttoresultat"),
                format_sek(bruttoresultat),
                variant="success" if bruttoresultat >= 0 else "danger",
                size="sm",
            ),
            kpi_card(
                t("Rörelseresultat"),
                format_sek(rorelseresultat),
                variant="success" if rorelseresultat >= 0 else "danger",
                size="sm",
            ),
        ])

        # Statement layout; the sortable table stays one click away.
        st.markdown(t("**Resultatbudget**"))
        st.html(statement_table(resultat_rows(resultat_df), columns=["Post", "Belopp (kr)"]))
        with st.expander(t("Visa som tabell")):
            display_resultat = resultat_df.copy()
            display_resultat["Belopp (kr)"] = display_resultat["Belopp"].apply(format_sek)
            st.dataframe(
                t_frame(display_resultat[["Post", "Belopp (kr)"]]),
                width="stretch",
                hide_index=True,
            )

        # Plotly waterfall chart
        waterfall_posts = resultat_df["Post"].tolist()
        waterfall_values = resultat_df["Belopp"].tolist()

        # Build waterfall measures: absolute for first, relative for middle, total for summaries
        measures = []
        for post in waterfall_posts:
            if post in ("Bruttoresultat", "Rörelseresultat", "Resultat före skatt", "Årets resultat"):
                measures.append("total")
            else:
                measures.append("relative")
        # First item is absolute
        measures[0] = "absolute"
        # Labels only on the totals, so they cannot overlap; every bar
        # keeps its value on hover and in the statement above.
        waterfall_text = [
            format_sek(v) if m == "total" else ""
            for v, m in zip(waterfall_values, measures, strict=True)
        ]

        resultat_chart = chart_switch("bud_chart_resultat", ("Vattenfall", "Stapel"))
        fig_resultat = go.Figure(go.Waterfall(
            orientation="v",
            measure=measures,
            x=[t(p) for p in waterfall_posts],
            y=waterfall_values,
            connector=dict(line=dict(color=COLORS["neutral"])),
            increasing=dict(marker=dict(color=COLORS["success"])),
            decreasing=dict(marker=dict(color=COLORS["danger"])),
            totals=dict(marker=dict(color=COLORS["primary"])),
            text=waterfall_text,
            textposition="outside",
            textangle=0,
            textfont=dict(size=11),
            hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
        ))
        apply_layout(fig_resultat, title=t("Resultatbudget (vattenfall)"), height=440)
        fig_resultat.update_layout(xaxis_tickangle=-30)
        if resultat_chart == "Stapel":
            fig_resultat = _income_vs_costs_figure(resultat_df)
        show_chart(fig_resultat)

# ===========================================================================
# STEG 2 -- LIKVIDITETSBUDGET
# ===========================================================================

with st.expander(t("Steg 2: Likviditetsbudget"), expanded=True):
    st.html(_step_marker(2))
    col_in2, col_res2 = st.columns([1, 2], gap="large")

    with col_in2:
        st.markdown(t("**Likvida medel**"))
        opening_cash = st.number_input(
            t("Likvida medel IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_opening_cash"]),
            step=50_000.0,
            format="%.0f",
            key="inp_opening_cash",
            help=t("Ingående balans för likvida medel"),
        )
        show_amount_caption(opening_cash)
        st.session_state["bud_opening_cash"] = opening_cash

        st.markdown(t("**Rörelsekapital (dagar)**"))
        kf_dagar = st.number_input(
            t("Kundfordringar (dagar)"),
            min_value=0.0,
            max_value=365.0,
            value=float(st.session_state["bud_kf_dagar"]),
            step=1.0,
            format="%.0f",
            key="inp_kf_dagar",
            help=t("Genomsnittlig kredittid till kunder i dagar"),
        )
        st.session_state["bud_kf_dagar"] = kf_dagar

        ls_dagar = st.number_input(
            t("Leverantörsskulder (dagar)"),
            min_value=0.0,
            max_value=365.0,
            value=float(st.session_state["bud_ls_dagar"]),
            step=1.0,
            format="%.0f",
            key="inp_ls_dagar",
            help=t("Genomsnittlig betaltid till leverantörer i dagar"),
        )
        st.session_state["bud_ls_dagar"] = ls_dagar

        lager_dagar = st.number_input(
            t("Lagertid (dagar)"),
            min_value=0.0,
            max_value=365.0,
            value=float(st.session_state["bud_lager_dagar"]),
            step=1.0,
            format="%.0f",
            key="inp_lager_dagar",
            help=t("Genomsnittlig liggtid för lager i dagar"),
        )
        st.session_state["bud_lager_dagar"] = lager_dagar

        st.markdown(t("**Investeringar och finansiering**"))
        investeringar_belopp = st.number_input(
            t("Investeringar (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_investeringar"]),
            step=50_000.0,
            format="%.0f",
            key="inp_investeringar",
            help=t("Planerade investeringar i anläggningstillgångar (utflöde)"),
        )
        show_amount_caption(investeringar_belopp)
        st.session_state["bud_investeringar"] = investeringar_belopp

        finansiering_belopp = st.number_input(
            t("Finansiering (kr)"),
            value=float(st.session_state["bud_finansiering"]),
            step=50_000.0,
            format="%.0f",
            key="inp_finansiering",
            help=t("Nettoupplåning av lån (positivt = inflöde, negativt = amortering)"),
        )
        show_amount_caption(finansiering_belopp)
        st.session_state["bud_finansiering"] = finansiering_belopp

    with col_res2:
        # Build likviditetsbudget
        inkop = rorliga  # purchases approximated by variable costs
        st.caption(
            t("Förenkling: inköpen antas vara lika stora som de rörliga "
            "kostnaderna. I en fullständig likviditetsbudget skulle "
            "inköpen även justeras för lagerförändring.")
        )
        likviditet_df = build_likviditetsbudget(
            resultat_df=resultat_df,
            opening_cash=opening_cash,
            kundfordringar_dagar=kf_dagar,
            leverantorsskulder_dagar=ls_dagar,
            lager_dagar=lager_dagar,
            investeringar=investeringar_belopp,
            finansiering=finansiering_belopp,
            forsaljning=forsaljning,
            inkop=inkop,
            # The cash effect is the change from the opening balance. Steg 3
            # renders after this step, so read its submitted widget values
            # (falling back to the stored value) to avoid a one-run lag.
            ib_kundfordringar=_opening("kundfordringar"),
            ib_lager=_opening("lager"),
            ib_leverantorsskulder=_opening("leverantorsskulder"),
        )

        # Extract key metrics
        forandring = likviditet_df.loc[
            likviditet_df["Post"] == "Förändring likvida medel", "Belopp"
        ].values[0]
        likvida_ub = likviditet_df.loc[
            likviditet_df["Post"] == "Likvida medel UB", "Belopp"
        ].values[0]
        delta_rk = likviditet_df.loc[
            likviditet_df["Post"] == "Delta rörelsekapital", "Belopp"
        ].values[0]

        render_kpi_grid([
            kpi_card(
                t("Likvida medel UB"),
                format_sek(likvida_ub),
                variant="success" if likvida_ub >= 0 else "danger",
                size="hero",
            ),
            kpi_card(
                t("Förändring likvida medel"),
                format_sek(forandring),
                variant="success" if forandring >= 0 else "danger",
                size="sm",
            ),
            # Neutral: a change in working capital is neither good nor bad
            # by itself; negative cash is flagged on the UB card and below.
            kpi_card(
                t("Delta rörelsekapital"),
                format_sek(delta_rk),
                size="sm",
            ),
        ])

        # Warning for negative closing cash
        if likvida_ub < 0:
            st.error(
                t(
                    "Varning: Likvida medel UB är negativa ({0}). Företaget behöver ytterligare finansiering eller lägre investeringar för att undvika likviditetsbrist.",
                    format_sek(likvida_ub),
                )
            )

        # Statement layout; the sortable table stays one click away.
        st.markdown(t("**Likviditetsbudget**"))
        st.html(
            statement_table(likviditet_rows(likviditet_df), columns=["Post", "Belopp (kr)"])
        )
        with st.expander(t("Visa som tabell")):
            display_likviditet = likviditet_df.copy()
            display_likviditet["Belopp (kr)"] = display_likviditet["Belopp"].apply(format_sek)
            st.dataframe(
                t_frame(display_likviditet[["Post", "Belopp (kr)"]]),
                width="stretch",
                hide_index=True,
            )

        # Plotly bar chart of cash flow components
        # Show the main components: Årets resultat, Avskrivningar, Delta RK, Investeringar, Finansiering
        component_posts = [
            "Årets resultat",
            "Avskrivningar (återföring)",
            "Delta rörelsekapital",
            "Investeringar",
            "Finansiering",
        ]
        component_values = []
        for post in component_posts:
            val = likviditet_df.loc[likviditet_df["Post"] == post, "Belopp"].values[0]
            component_values.append(val)

        bar_colors = [
            COLORS["success"] if v >= 0 else COLORS["danger"] for v in component_values
        ]

        likviditet_chart = chart_switch("bud_chart_likviditet", ("Stapel", "Vattenfall"))
        fig_likviditet = go.Figure()
        fig_likviditet.add_trace(go.Bar(
            x=[t(p) for p in component_posts],
            y=component_values,
            marker_color=bar_colors,
            text=[format_sek(v) for v in component_values],
            textposition="outside",
            textfont=dict(size=10),
        ))
        fig_likviditet.add_hline(y=0, line_dash="dot", line_color=COLORS["neutral"], line_width=1)
        apply_layout(fig_likviditet, title=t("Kassaflödeskomponenter"), height=400)
        fig_likviditet.update_layout(xaxis_tickangle=-25)
        if likviditet_chart == "Vattenfall":
            fig_likviditet = _cash_bridge_figure(likviditet_df, component_posts)
        show_chart(fig_likviditet)

# ===========================================================================
# STEG 3 -- BALANSBUDGET
# ===========================================================================

with st.expander(t("Steg 3: Balansbudget"), expanded=True):
    st.html(_step_marker(3))
    col_in3, col_res3 = st.columns([1, 2], gap="large")

    with col_in3:
        st.markdown(t("**Ingående balansposter - Tillgångar**"))
        ob_anlaggning = st.number_input(
            t("Anläggningstillgångar IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_anlaggning"]),
            step=100_000.0,
            format="%.0f",
            key="inp_ob_anlaggning",
            help=t("Ingående balans för anläggningstillgångar"),
        )
        show_amount_caption(ob_anlaggning)
        st.session_state["bud_ob_anlaggning"] = ob_anlaggning

        ob_lager = st.number_input(
            t("Lager IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_lager"]),
            step=50_000.0,
            format="%.0f",
            key="inp_ob_lager",
            help=t("Ingående balans för lager"),
        )
        show_amount_caption(ob_lager)
        st.session_state["bud_ob_lager"] = ob_lager

        ob_kundfordringar = st.number_input(
            t("Kundfordringar IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_kundfordringar"]),
            step=50_000.0,
            format="%.0f",
            key="inp_ob_kundfordringar",
            help=t("Ingående balans för kundfordringar"),
        )
        show_amount_caption(ob_kundfordringar)
        st.session_state["bud_ob_kundfordringar"] = ob_kundfordringar

        # Sync likvida medel IB from Step 2 opening cash to avoid mismatches
        ob_likvida = float(st.session_state["bud_opening_cash"])
        st.session_state["bud_ob_likvida"] = ob_likvida
        # Streamlit ignores value= once a keyed widget exists, so the
        # synced figures are written to the widget keys instead.
        st.session_state["inp_ob_likvida"] = ob_likvida

        st.markdown(t("**Ingående balansposter - Skulder och EK**"))
        ob_eget_kapital = st.number_input(
            t("Eget kapital IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_eget_kapital"]),
            step=100_000.0,
            format="%.0f",
            key="inp_ob_eget_kapital",
            help=t("Ingående balans för eget kapital"),
        )
        show_amount_caption(ob_eget_kapital)
        st.session_state["bud_ob_eget_kapital"] = ob_eget_kapital

        ob_langsiktiga = st.number_input(
            t("Långsiktiga skulder IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_langsiktiga"]),
            step=100_000.0,
            format="%.0f",
            key="inp_ob_langsiktiga",
            help=t("Ingående balans för långsiktiga skulder (banklån etc.)"),
        )
        show_amount_caption(ob_langsiktiga)
        st.session_state["bud_ob_langsiktiga"] = ob_langsiktiga

        ob_leverantorsskulder = st.number_input(
            t("Leverantörsskulder IB (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_ob_leverantorsskulder"]),
            step=50_000.0,
            format="%.0f",
            key="inp_ob_leverantorsskulder",
            help=t("Ingående balans för leverantörsskulder"),
        )
        show_amount_caption(ob_leverantorsskulder)
        st.session_state["bud_ob_leverantorsskulder"] = ob_leverantorsskulder

        # Same figures as in steg 1 and 2, carried in read-only: entering
        # them twice was how a budget ended up unbalanced.
        nyanskaffning = float(investeringar_belopp)
        avskrivningar_balans = float(avskrivningar)
        st.session_state["inp_nyanskaffning"] = nyanskaffning
        st.session_state["inp_avskrivningar_balans"] = avskrivningar_balans
        st.html(carried_values_html([
            (t("Likvida medel IB"), format_sek(ob_likvida),
             t("Från steg 2, ingående likvida medel. Går till Likvida medel IB.")),
            (t("Nyanskaffning"), format_sek(nyanskaffning),
             t("Från steg 2, investeringar. Ökar anläggningstillgångarna.")),
            (t("Avskrivningar"), format_sek(avskrivningar_balans),
             t("Från steg 1, avskrivningar. Minskar anläggningstillgångarna.")),
        ]))

    with col_res3:
        # Build balansbudget
        opening_balance = {
            "Anläggningstillgångar": ob_anlaggning,
            "Lager": ob_lager,
            "Kundfordringar": ob_kundfordringar,
            "Likvida medel": ob_likvida,
            "Eget kapital": ob_eget_kapital,
            "Långsiktiga skulder": ob_langsiktiga,
            "Leverantörsskulder": ob_leverantorsskulder,
        }
        investeringar_dict = {
            "nyanskaffning": nyanskaffning,
            "avskrivningar": avskrivningar_balans,
        }
        balans_df = build_balansbudget(
            opening_balance=opening_balance,
            resultat_df=resultat_df,
            likviditet_df=likviditet_df,
            investeringar=investeringar_dict,
        )

        # Validate balance. With investments, depreciation and opening cash
        # linked between the steps, the closing balance can only be off if
        # the opening balance already is, so check that first and blame the
        # right step.
        is_balanced, difference = validate_budget_balance(balans_df)
        ib_tillgangar, ib_skulder_ek = opening_balance_totals(opening_balance)
        ib_diff = ib_tillgangar - ib_skulder_ek

        if abs(ib_diff) > 1.0:
            st.html(callout(
                "negative",
                t("Ingående balans går inte ihop."),
                t(
                    "Tillgångar {0} mot skulder och eget kapital {1}, differens {2}. Justera de ingående posterna, till exempel eget kapital, så att båda sidorna blir lika stora. Utgående balans kan inte gå ihop förrän ingående balans gör det.",
                    format_sek(ib_tillgangar),
                    format_sek(ib_skulder_ek),
                    display_minus(format_sek(ib_diff)),
                ),
            ))
        elif not is_balanced:
            st.html(callout(
                "negative",
                t("Balansbudgeten är inte i balans."),
                t("Differensen är {0}.", display_minus(format_sek(difference))),
            ))

        # The balance sheet as a T account: assets against equity and
        # liabilities, IB and UB, totals on one baseline. Cash is carried in
        # from step 2 and highlighted with the marker.
        def _bal(post: str) -> list[str]:
            row = balans_df.loc[balans_df["Post"] == post]
            ib = float(row["Ingaende"].values[0]) if len(row) else 0.0
            ub = float(row["Utgaende"].values[0]) if len(row) else 0.0
            return [t(post), display_minus(format_number(ib, 0)), display_minus(format_number(ub, 0))]

        _assets = ["Anläggningstillgångar", "Lager", "Kundfordringar", "Likvida medel"]
        _claims = ["Eget kapital", "Långsiktiga skulder", "Leverantörsskulder"]
        _off = abs(ib_diff) > 1.0 or not is_balanced
        _shown_diff = ib_diff if abs(ib_diff) > 1.0 else difference
        _diff_text = display_minus(format_sek(_shown_diff if _off else 0.0))
        st.html(t_account(
            t("Tillgångar"), [_bal(p) for p in _assets],
            t("Skulder och eget kapital"), [_bal(p) for p in _claims],
            [t("Post"), t("IB"), t("UB")],
            [t("Summa tillgångar"), *_bal("Summa tillgångar")[1:]],
            [t("Summa skulder och eget kapital"), *_bal("Summa skulder och eget kapital")[1:]],
            difference=_shown_diff if _off else 0.0,
            difference_text=_diff_text,
            left_marked=[(3, 1), (3, 2)],
            stamp_html=(
                stamp(t("Differens {0}", format_sek(abs(_shown_diff))), "diff") if _off
                else stamp(t("I balans"))
            ),
        ))
        with st.expander(t("Visa som tabell")):
            display_balans = balans_df.copy()

            # Format numeric columns, keep None as empty for section headers
            def _fmt_or_blank(val: object) -> str:
                if val is None or (isinstance(val, float) and pd.isna(val)):
                    return ""
                return format_sek(float(val))

            display_balans["Ingående (kr)"] = display_balans["Ingaende"].apply(_fmt_or_blank)
            display_balans["Utgående (kr)"] = display_balans["Utgaende"].apply(_fmt_or_blank)
            st.dataframe(
                t_frame(display_balans[["Post", "Ingående (kr)", "Utgående (kr)"]]),
                width="stretch",
                hide_index=True,
            )

        # KPI cards for totals
        summa_tillgangar_ub = balans_df.loc[
            balans_df["Post"] == "Summa tillgångar", "Utgaende"
        ].values[0]
        summa_skulder_ek_ub = balans_df.loc[
            balans_df["Post"] == "Summa skulder och eget kapital", "Utgaende"
        ].values[0]

        render_kpi_grid([
            kpi_card(
                t("Balans"),
                "OK" if is_balanced else f"Diff: {format_sek(difference)}",
                variant="success" if is_balanced else "danger",
                status=t("I balans") if is_balanced else t("Ej i balans"),
                size="hero",
            ),
            kpi_card(
                t("Summa tillgångar UB"),
                format_sek(summa_tillgangar_ub),
                variant="success" if is_balanced else "danger",
                size="sm",
            ),
            kpi_card(
                t("Summa skulder + EK UB"),
                format_sek(summa_skulder_ek_ub),
                variant="success" if is_balanced else "danger",
                size="sm",
            ),
        ])

        # Plotly grouped bar: opening vs closing for balance sheet items
        item_posts = [
            "Anläggningstillgångar",
            "Lager",
            "Kundfordringar",
            "Likvida medel",
            "Eget kapital",
            "Långsiktiga skulder",
            "Leverantörsskulder",
        ]
        ingaende_vals = []
        utgaende_vals = []
        for post in item_posts:
            row = balans_df.loc[balans_df["Post"] == post]
            if len(row) > 0:
                ingaende_vals.append(float(row["Ingaende"].values[0]))
                utgaende_vals.append(float(row["Utgaende"].values[0]))
            else:
                ingaende_vals.append(0.0)
                utgaende_vals.append(0.0)

        # Horizontal bars keep the long Swedish post names on the y-axis where
        # they have room to read. The previous vertical layout rotated them at
        # -30 deg in a narrow column, so the labels collided with the legend
        # below and the title above. orientation="h" removes the overlap.
        balans_chart = chart_switch("bud_chart_balans", ("Stapel", "Tabell med staplar"))
        fig_balans = go.Figure()
        fig_balans.add_trace(go.Bar(
            y=[t(p) for p in item_posts],
            x=ingaende_vals,
            name=t("Ingående balans"),
            orientation="h",
            marker_color=COLORS["secondary"],
            opacity=0.8,
        ))
        fig_balans.add_trace(go.Bar(
            y=[t(p) for p in item_posts],
            x=utgaende_vals,
            name=t("Utgående balans"),
            orientation="h",
            marker_color=COLORS["primary"],
            opacity=0.9,
        ))
        apply_layout(fig_balans, title=t("Ingående vs utgående balans"), height=420)
        fig_balans.update_layout(barmode="group")
        # autorange="reversed" lists Anläggningstillgångar at the top so the
        # posts read top-to-bottom; automargin reserves room for long names.
        fig_balans.update_yaxes(automargin=True, autorange="reversed")
        if balans_chart == "Tabell med staplar":
            st.html(bar_table_html(list(zip(item_posts, ingaende_vals, utgaende_vals, strict=True))))
            st.caption(t("Grå stapel: ingående balans. Blå stapel: utgående balans. Alla staplar har samma skala."))
        else:
            show_chart(fig_balans)

# ===========================================================================
# NYCKELTAL
# ===========================================================================

with st.container(key="eks_bud_step_4"):
    st.markdown(t("### Nyckeltal"))
    key_ratios = compute_key_ratios(resultat_df, balans_df)
    # The balance-sheet ratios also exist for the opening balance, so each
    # card can show how the budget year moves them.
    opening_ratios = opening_key_ratios(balans_df)


    def _ratio(value: float | None) -> str:
        return format_percent(value) if value is not None else "-"


    def _times(value: float | None) -> str:
        return t("{0} ggr", format_number(value, 2)) if value is not None else "-"


    _RATIO_HELP = {
        "soliditet": "Eget kapital / totala tillgångar vid årets slut. Visar hur stor del "
        "av tillgångarna som finansieras med eget kapital. Under 20 % räknas oftast som svagt.",
        "rorelsemarginal": "Rörelseresultat / försäljning. Hur många öre i rörelseresultat "
        "varje försäljningskrona ger.",
        "balanslikviditet": "Omsättningstillgångar / kortfristiga skulder. Över 2 ggr (200 %) "
        "brukar anses tryggt.",
        "kassalikviditet": "(Omsättningstillgångar − lager) / kortfristiga skulder. Över 1 ggr "
        "(100 %) betyder att de kortfristiga skulderna kan betalas utan att sälja lagret.",
        "avkastning_ek": "Årets resultat / genomsnittligt eget kapital. Ägarnas avkastning.",
        "avkastning_tk": "Rörelseresultat / genomsnittligt totalt kapital. Hur väl alla "
        "tillgångar förräntas, oavsett finansiering.",
    }

    def _ratio_card(
        label: str,
        value: str,
        ok: bool | None,
        words: tuple[str, str],
        benchmark: str,
        weak_variant: str = "warning",
        change: tuple[float | None, float | None, str] | None = None,
    ) -> str:
        """Key-ratio card with a status word and its benchmark as the delta line.

        ``ok`` is None when the ratio cannot be computed: no status then.
        ``change`` is (opening, budget, kind) with kind "pct" or "times"; the
        delta line then starts with the change against the opening balance.
        """
        delta, direction = benchmark, "flat"
        if change is not None and change[0] is not None and change[1] is not None:
            diff = change[1] - change[0]
            text = (
                t("{0} procentenheter", display_minus(f"{diff * 100:+.1f}".replace(".", ",")))
                if change[2] == "pct"
                else t("{0} ggr", display_minus(f"{diff:+.2f}".replace(".", ",")))
            )
            delta = t("{0} mot IB · {1}", text, benchmark)
            direction = "up" if diff > 1e-9 else "down" if diff < -1e-9 else "flat"
        if ok is None:
            return kpi_card(label, value, delta=delta, delta_direction=direction)
        return kpi_card(
            label,
            value,
            delta=delta,
            delta_direction=direction,
            variant="success" if ok else weak_variant,
            status=words[0] if ok else words[1],
        )


    def _meets(value: float | None, threshold: float, *, strict: bool = False) -> bool | None:
        if value is None:
            return None
        return value > threshold if strict else value >= threshold


    render_kpi_row([
        _ratio_card(
            t("Soliditet"),
            _ratio(key_ratios["soliditet"]),
            _meets(key_ratios["soliditet"], 0.2),
            (t("Stark"), t("Svag")),
            t("riktvärde ≥ 20 %"),
            change=(opening_ratios["soliditet"], key_ratios["soliditet"], "pct"),
        ),
        _ratio_card(
            t("Rörelsemarginal"),
            _ratio(key_ratios["rorelsemarginal"]),
            _meets(key_ratios["rorelsemarginal"], 0.0, strict=True),
            (t("Positiv"), t("Negativ")),
            t("riktvärde > 0 %"),
            weak_variant="danger",
        ),
        _ratio_card(
            t("Balanslikviditet"),
            _times(key_ratios["balanslikviditet"]),
            _meets(key_ratios["balanslikviditet"], 2.0),
            (t("Trygg"), t("Låg")),
            t("riktvärde ≥ 2 ggr"),
            change=(opening_ratios["balanslikviditet"], key_ratios["balanslikviditet"], "times"),
        ),
    ])
    render_kpi_row([
        _ratio_card(
            t("Kassalikviditet"),
            _times(key_ratios["kassalikviditet"]),
            _meets(key_ratios["kassalikviditet"], 1.0),
            (t("Trygg"), t("Låg")),
            t("riktvärde ≥ 1 ggr"),
            change=(opening_ratios["kassalikviditet"], key_ratios["kassalikviditet"], "times"),
        ),
        kpi_card(t("Avkastning på eget kapital"), _ratio(key_ratios["avkastning_ek"])),
        kpi_card(t("Avkastning på totalt kapital"), _ratio(key_ratios["avkastning_tk"])),
    ])
    with st.expander(t("Så räknas nyckeltalen")):
        st.markdown("\n".join(
            f"- **{t(label)}:** {t(_RATIO_HELP[key])}"
            for key, label in (
                ("soliditet", "Soliditet"),
                ("rorelsemarginal", "Rörelsemarginal"),
                ("balanslikviditet", "Balanslikviditet"),
                ("kassalikviditet", "Kassalikviditet"),
                ("avkastning_ek", "Avkastning på eget kapital"),
                ("avkastning_tk", "Avkastning på totalt kapital"),
            )
        ))
        st.caption(
            t("Kortfristiga skulder är här lika med leverantörsskulderna, eftersom "
            "budgeten inte har andra kortfristiga skulder.")
        )
        st.caption(
            t("Förändringen mot IB jämför budgetårets slut med den ingående balansen. "
            "Rörelsemarginal och avkastning bygger på årets resultat och har ingen "
            "jämförelse, eftersom föregående års resultaträkning inte finns i budgeten.")
        )

# ===========================================================================
# STEG 4 -- LIKVIDITETSBUDGET PER MÅNAD
# ===========================================================================

_SEASON_OPTIONS = [*SEASON_PROFILES, "Egen"]

with st.expander(t("Steg 4: Budget per månad, säsong och periodiseringar"), expanded=True):
    st.html(_step_marker(5))
    st.markdown(
        t("Årsbudgeten visar om kassan räcker vid årets slut, men inte om den "
        "räcker *under* året. Här fördelas försäljning och inköp efter en "
        "säsongsprofil och betalningarna förskjuts med kredittiderna från steg 2. "
        "Resultatet hamnar i den månad intäkten och kostnaden hör till, medan "
        "kassan rör sig när pengarna betalas: skillnaden är periodiseringseffekter.")
    )
    col_in4, col_res4 = st.columns([1, 2], gap="large")

    with col_in4:
        season_choice = st.selectbox(
            t("Säsongsprofil"),
            _SEASON_OPTIONS,
            index=_SEASON_OPTIONS.index(st.session_state["bud_season_profile"])
            if st.session_state["bud_season_profile"] in _SEASON_OPTIONS
            else 0,
            key="inp_season_profile",
            help=t("Andel av årets försäljning per månad. Välj Egen för att skriva in egna andelar."),
            format_func=t,
        )
        if season_choice != st.session_state["bud_season_profile"]:
            st.session_state["bud_season_profile"] = season_choice
            if season_choice in SEASON_PROFILES:
                st.session_state["bud_season_weights"] = list(SEASON_PROFILES[season_choice])
            st.session_state.pop("bud_season_editor", None)

        season_df = pd.DataFrame({
            "Månad": [t(m) for m in MONTHS],
            "Andel (%)": st.session_state["bud_season_weights"],
        })
        edited_season = st.data_editor(
            season_df,
            hide_index=True,
            width="stretch",
            disabled=["Månad"] if season_choice == "Egen" else True,
            key="bud_season_editor",
            column_config={
                "Månad": st.column_config.TextColumn(t("Månad")),
                "Andel (%)": st.column_config.NumberColumn(
                    t("Andel (%)"), min_value=0.0, max_value=100.0, format="localized"
                ),
            },
        )
        season_weights = [float(v or 0) for v in edited_season["Andel (%)"].tolist()]
        if season_choice == "Egen":
            st.session_state["bud_season_weights"] = season_weights
        _season_sum = sum(season_weights)
        if season_choice == "Egen" and abs(_season_sum - 100) > 0.5:
            st.caption(
                t(
                    "Andelarna summerar till {0} %. De skalas om så att de blir 100 %.",
                    format_number(_season_sum, 1),
                )
            )

        _month_opts = list(range(1, 13))
        inv_manad = st.selectbox(
            t("Investeringen betalas i"),
            _month_opts,
            index=int(st.session_state["bud_inv_manad"]) - 1,
            format_func=lambda m: MONTHS[m - 1],
            key="inp_inv_manad",
        )
        st.session_state["bud_inv_manad"] = inv_manad
        fin_manad = st.selectbox(
            t("Finansieringen kommer in i"),
            _month_opts,
            index=int(st.session_state["bud_fin_manad"]) - 1,
            format_func=lambda m: MONTHS[m - 1],
            key="inp_fin_manad",
        )
        st.session_state["bud_fin_manad"] = fin_manad

        st.markdown(t("**Förskott**"))
        lokal_forskott = st.checkbox(
            t("Lokalhyran betalas kvartalsvis i förskott"),
            value=bool(st.session_state["bud_lokal_forskott"]),
            key="inp_lokal_forskott",
            help=t("Hyran för januari till mars betalas i januari, april till juni i april och så vidare. Kostnaden fördelas ändå jämnt per månad."),
        )
        st.session_state["bud_lokal_forskott"] = lokal_forskott
        forutbetalt = st.number_input(
            t("Förutbetalt i januari (kr)"),
            min_value=0.0,
            value=float(st.session_state["bud_forutbetalt"]),
            step=10_000.0,
            format="%.0f",
            key="inp_forutbetalt",
            help=t("Den del av övriga kostnader som betalas för hela året i januari, till exempel försäkringar och licenser. Kostnaden fördelas med en tolftedel per månad."),
        )
        show_amount_caption(forutbetalt)
        st.session_state["bud_forutbetalt"] = forutbetalt
        if forutbetalt > ovriga:
            st.caption(
                t("Förskottet kan inte vara större än övriga kostnader ({0}), så {0} används.",
                  format_sek(ovriga))
            )

    with col_res4:
        _skatt = abs(float(resultat_df.loc[resultat_df["Post"] == "Skatt", "Belopp"].values[0]))
        manad_df = build_manadsbudget(
            forsaljning=forsaljning,
            inkop=inkop,
            personal=personal,
            lokal=lokal,
            ovriga=ovriga,
            finansiella=finansiella,
            skatt=_skatt,
            season=season_weights,
            kundfordringar_dagar=kf_dagar,
            leverantorsskulder_dagar=ls_dagar,
            ib_kundfordringar=ob_kundfordringar,
            ib_leverantorsskulder=ob_leverantorsskulder,
            opening_cash=opening_cash,
            investering=investeringar_belopp,
            investering_manad=inv_manad,
            finansiering=finansiering_belopp,
            finansiering_manad=fin_manad,
            lokal_forskott=lokal_forskott,
            forutbetalt=forutbetalt,
        )
        manad_resultat_df = build_manadsresultat(
            forsaljning=forsaljning,
            rorliga=rorliga,
            personal=personal,
            lokal=lokal,
            avskrivningar=avskrivningar,
            ovriga=ovriga,
            finansiella=finansiella,
            skatt=_skatt,
            season=season_weights,
        )
        periodisering_df = build_periodisering(manad_resultat_df, manad_df)
        _ub_row = manad_df.loc["Likvida medel UB", list(MONTHS)]
        _lowest_month = str(_ub_row.idxmin())
        _lowest = float(_ub_row.min())
        _negative_months = [m for m in MONTHS if float(_ub_row[m]) < 0]

        render_kpi_grid([
            kpi_card(
                t("Lägsta saldo"),
                format_sek(_lowest),
                delta=t("i {0}", t(_lowest_month)),
                delta_direction="flat",
                variant="success" if _lowest >= 0 else "danger",
                size="hero",
            ),
            kpi_card(
                t("Saldo i december"),
                format_sek(float(_ub_row["Dec"])),
                variant="success" if float(_ub_row["Dec"]) >= 0 else "danger",
                size="sm",
            ),
            kpi_card(
                t("Månader med underskott"),
                str(len(_negative_months)),
                variant="success" if not _negative_months else "danger",
                size="sm",
            ),
        ])
        if _negative_months:
            st.error(
                t(
                    "Kassan blir negativ i {0}. Företaget behöver en checkkredit på minst {1}, eller kan flytta investeringen till en starkare månad.",
                    ', '.join(t(m) for m in _negative_months),
                    format_sek(abs(_lowest)),
                )
            )

        period = chart_switch("bud_period", PERIODS, label="Period")
        manad_view = _with_total(aggregate_periods(manad_df, period), manad_df, period)
        _cols = [c for c in manad_view.columns if c != "Totalt"]
        _x = [t(c) for c in _cols]
        manad_chart = chart_switch(
            "bud_chart_manad", ("Kassaflöde och saldo", "Resultat mot kassaflöde")
        )
        if manad_chart == "Kassaflöde och saldo":
            _netto = manad_view.loc["Nettoflöde", _cols].tolist()
            fig_manad = go.Figure()
            fig_manad.add_trace(go.Bar(
                x=_x,
                y=_netto,
                name=t("Nettoflöde"),
                marker_color=[COLORS["success"] if v >= 0 else COLORS["danger"] for v in _netto],
                opacity=0.8,
            ))
            fig_manad.add_trace(go.Scatter(
                x=_x,
                y=manad_view.loc["Likvida medel UB", _cols].tolist(),
                name=t("Likvida medel UB"),
                mode="lines+markers",
                line=dict(color=COLORS["primary"], width=2),
            ))
            _title = t("Kassaflöde och saldo per {0}", t(_PERIOD_NOUN[period]))
        else:
            _pv = aggregate_periods(periodisering_df, period, opening_rows=(), closing_rows=())
            fig_manad = go.Figure()
            fig_manad.add_trace(go.Scatter(
                x=_x,
                y=_pv.loc["Resultat (periodiserat)", _cols].tolist(),
                name=t("Resultat (periodiserat)"),
                mode="lines+markers",
                line=dict(color=COLORS["primary"], width=2),
            ))
            fig_manad.add_trace(go.Scatter(
                x=_x,
                y=_pv.loc["Kassaflöde från rörelsen", _cols].tolist(),
                name=t("Kassaflöde från rörelsen"),
                mode="lines+markers",
                line=dict(color=COLORS["warning"], width=2, dash="dash"),
            ))
            _title = t("Resultat mot kassaflöde per {0}", t(_PERIOD_NOUN[period]))
        fig_manad.add_hline(y=0, line_dash="dot", line_color=COLORS["neutral"], line_width=1)
        apply_layout(fig_manad, title=_title, height=380)
        show_chart(fig_manad)

        # Numeric and right-aligned (sorts by value). Rounding to whole
        # kronor first gives the same text as format_number(v, 0).
        fin_dataframe(
            manad_view.round(0).astype("int64").reset_index(),
            num=list(manad_view.columns),
            text=["Post"],
        )
        st.caption(
            t("Inbetalningar och leverantörsbetalningar förskjuts med kredittiderna "
            "(30 dagar = en månad). Personal, lokaler, övrigt, räntor och "
            "preliminärskatt betalas med en tolftedel per månad. Saldot i december "
            "kan skilja sig från Likvida medel UB i steg 2, eftersom årsbudgeten "
            "även räknar med lagrets förändring och månadsbudgeten räknar med "
            "30-dagarsmånader.")
        )

    st.markdown(t("#### Periodiseringseffekter: resultat är inte kassaflöde"))
    st.markdown(
        t("Raderna visar varför kassaflödet från rörelsen skiljer sig från resultatet "
        "i varje {0}. Positiva belopp betyder att kassan får mer än resultatet visar, "
        "negativa att pengarna går ut före kostnaden eller kommer in efter intäkten.",
        t(_PERIOD_NOUN[period]))
    )
    _per_view = _with_total(
        aggregate_periods(periodisering_df, period, opening_rows=(), closing_rows=()),
        periodisering_df,
        period,
    )
    fin_dataframe(
        _per_view.round(0).astype("int64").reset_index(),
        num=list(_per_view.columns),
        text=["Post"],
    )
    _per_total = periodisering_df["Totalt"]
    _largest = max(PERIODISERING_POSTS[1:-1], key=lambda post: abs(float(_per_total[post])))
    st.caption(
        t("Över hela året är resultatet {0} och kassaflödet från rörelsen {1}. "
        "Den största skillnaden kommer från raden \"{2}\" ({3}).",
          display_minus(format_sek(float(_per_total["Resultat (periodiserat)"]))),
          display_minus(format_sek(float(_per_total["Kassaflöde från rörelsen"]))),
          t(_largest),
          display_minus(format_signed_sek(float(_per_total[_largest]))))
    )

    with st.expander(t("Resultatbudget per period (säsongsfördelad)")):
        _res_view = _with_total(
            aggregate_periods(manad_resultat_df, period, opening_rows=(), closing_rows=()),
            manad_resultat_df,
            period,
        )
        fin_dataframe(
            _res_view.round(0).astype("int64").reset_index(),
            num=list(_res_view.columns),
            text=["Post"],
        )
        st.caption(
            t("Försäljning och rörliga kostnader följer säsongsprofilen. Övriga "
            "kostnader, avskrivningar och skatt fördelas jämnt. Kolumnen Totalt "
            "är lika med resultatbudgeten i steg 1.")
        )

# ===========================================================================
# STATUS STEPPER (top of page): every step is computed now
# ===========================================================================

if abs(ib_diff) > 1.0:
    _balans_status = (t("Ingående balans går inte ihop"), "negative")
elif is_balanced:
    _balans_status = (t("I balans"), "positive")
else:
    _balans_status = (t("Ej i balans"), "negative")
_soliditet = key_ratios["soliditet"]
if not _negative_months:
    _manad_status = (t("Ingen månad negativ"), "positive")
elif len(_negative_months) == 1:
    _manad_status = (t("1 månad negativ"), "caution")
else:
    _manad_status = (t("{0} månader negativa", len(_negative_months)), "caution")

_step_nav = st.container(horizontal=True, horizontal_alignment="distribute", key="eks_bud_stepnav")
with _step_nav:
    st.button(
        t("← Föregående steg"), key="bud_step_prev", disabled=_bud_step <= 1,
        on_click=_set_bud_step, args=(_bud_step - 1,),
    )
    st.button(
        t("Nästa steg →"), key="bud_step_next", type="primary", disabled=_bud_step >= _BUD_STEPS,
        on_click=_set_bud_step, args=(_bud_step + 1,),
    )

with stepper_slot:
    stepper_controls([
    {
        "title": t("Resultatbudget"),
        "status": t("Årets resultat {0}", display_minus(format_sek(arets_resultat))),
        "tone": "positive" if arets_resultat >= 0 else "negative",
    },
    {
        "title": t("Likviditetsbudget"),
        "status": t("UB {0}", display_minus(format_sek(likvida_ub))),
        "tone": "negative" if likvida_ub < 0 else "positive",
    },
    {"title": t("Balansbudget"), "status": _balans_status[0], "tone": _balans_status[1]},
    {
        "title": t("Nyckeltal"),
        "status": t("Soliditet {0}", display_minus(_ratio(_soliditet))),
        "tone": "neutral" if _soliditet is None
        else ("positive" if _soliditet >= 0.2 else "caution"),
    },
    {"title": t("Månadsbudget"), "status": _manad_status[0], "tone": _manad_status[1]},
], "bud_step")

# ===========================================================================
# SAMMANFATTANDE ANALYS
# ===========================================================================

# Build summary dicts from the computed DataFrames
resultat_summary = {
    "forsaljning": forsaljning,
    "arets_resultat": arets_resultat,
    "bruttoresultat": bruttoresultat,
    "rorelseresultat": rorelseresultat,
}
likviditet_summary = {
    "opening_cash": opening_cash,
    "forandring_likvida_medel": forandring,
    "likvida_medel_ub": likvida_ub,
    "delta_rorelsekapital": delta_rk,
}
balans_summary_dict = {
    "summa_tillgangar_ub": summa_tillgangar_ub,
    "summa_skulder_ek_ub": summa_skulder_ek_ub,
    "differens": difference,
}

_budget_fallback_inputs = {
    "forsaljning": forsaljning,
    "arets_resultat": arets_resultat,
}
_budget_fallback_outputs = {
    "likvida_medel_ub": likvida_ub,
    "summa_tillgangar_ub": summa_tillgangar_ub,
    "balanserad": is_balanced,
}
with tutor_panel("Sammanfattande analys"):
    render_tutor_explanation(
        state_key="budget_consistency_llm",
        inputs={
            **resultat_summary,
            **likviditet_summary,
            **balans_summary_dict,
            "is_balanced": is_balanced,
        },
        outputs={"difference": difference},
        build_prompt=lambda: build_budget_consistency_prompt(
            resultat_summary, likviditet_summary, balans_summary_dict,
            is_balanced, difference,
        ),
        fallback_text=lambda: FALLBACK_TEMPLATES["budget"](
            "budget", _budget_fallback_inputs, _budget_fallback_outputs,
            interpretation=interpret_budget(
                forsaljning, rorelseresultat, likvida_ub, is_balanced,
                key_ratios["soliditet"],
            ),
        ),
        required_sections=TUTOR_REQUIRED_SECTIONS,
        expected_numbers={
            "arets_resultat": arets_resultat,
            "forandring_likvida_medel": forandring,
            "summa_tillgangar": summa_tillgangar_ub,
            "balansavvikelse": difference,
        },
        heading=None,
        spinner_label=t("Analyserar budgetkonsistens..."),
    )

    render_qa_chat(
        chat_key="budget_chat_history",
        input_key="budget_chat_input",
        placeholder=t("Fråga om budgeten"),
        context="budget",
        inputs={"forsaljning": forsaljning, "arets_resultat": arets_resultat},
        outputs={"likvida_medel_ub": likvida_ub, "balanserad": is_balanced},
        ground=False,
    )

# ===========================================================================
# BOTTOM -- EXPORT
# ===========================================================================

_bud_header = scenario_header_lines(st.session_state.get("bud_scenario_info"))
nyckeltal_df = pd.DataFrame({
    "Nyckeltal": [
        "Soliditet", "Rörelsemarginal", "Balanslikviditet", "Kassalikviditet",
        "Avkastning på eget kapital", "Avkastning på totalt kapital",
    ],
    "Värde": [
        _ratio(key_ratios["soliditet"]),
        _ratio(key_ratios["rorelsemarginal"]),
        _times(key_ratios["balanslikviditet"]),
        _times(key_ratios["kassalikviditet"]),
        _ratio(key_ratios["avkastning_ek"]),
        _ratio(key_ratios["avkastning_tk"]),
    ],
})
manad_export = manad_df.reset_index()
budget_charts = {
    "Resultatbudget": [{
        "type": "column",
        "title": "Resultatbudget per post",
        "categories": table_range("A", len(resultat_df), _bud_header),
        "values": table_range("B", len(resultat_df), _bud_header),
        "position": "D2",
        "y_axis_title": "Belopp (kr)",
    }],
    "Likviditetsbudget": [{
        "type": "column",
        "title": "Likviditetsflöden",
        "categories": table_range("A", len(likviditet_df), _bud_header),
        "values": table_range("B", len(likviditet_df), _bud_header),
        "position": "D2",
        "y_axis_title": "Belopp (kr)",
    }],
    "Balansbudget": [{
        "type": "bar",
        "title": "Utgående balansposter",
        "categories": table_range("A", len(balans_df), _bud_header),
        "values": table_range("C", len(balans_df), _bud_header),
        "position": "F2",
        "x_axis_title": "Belopp (kr)",
    }],
}

toolbar_download(
    bud_export_slot,
    t("Exportera budgetarna till Excel"),
    data=cached_excel(
        {
            "Resultatbudget": resultat_df,
            "Likviditetsbudget": likviditet_df,
            "Balansbudget": balans_df,
            "Nyckeltal": nyckeltal_df,
            "Manadsbudget": manad_export,
        },
        header_lines=_bud_header or None,
        charts=budget_charts,
    ),
    file_name="budget_helhetsplan.xlsx",
    mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
)

# Autosave current input values on every rerun.
save_state(
    "budget",
    {
        **{_k: st.session_state.get(_k) for _k in _BUD_STATE_KEYS},
        "bud_season_profile": st.session_state["bud_season_profile"],
        "bud_season_weights": [float(w) for w in st.session_state["bud_season_weights"]],
        "bud_inv_manad": int(st.session_state["bud_inv_manad"]),
        "bud_fin_manad": int(st.session_state["bud_fin_manad"]),
        "bud_lokal_forskott": bool(st.session_state["bud_lokal_forskott"]),
    },
)

# Rendered last (after save_state) into the header's action slot.
render_share_link(header_actions)

module_footer("budget")
st.html(footer_note(updated=APP_UPDATED))

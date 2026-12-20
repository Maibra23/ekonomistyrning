"""Standardkostnadsanalys - Variance analysis for standard costing.

All UI strings in Swedish.

Tab 1 decomposes several variable cost items (material, lön, rörliga
omkostnader) into volume, price and efficiency variances. Tab 2 splits
the fixed overhead variance into a budget and a volume part. Tab 3 adds
everything up.
"""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from utils.charts import COLORS, accent_color, apply_layout, show_chart
from utils.explain import interpret_variances, steps_fixed_overhead, steps_variance
from utils.export import table_range
from utils.formatting import (
    display_minus,
    format_number,
    format_percent,
    format_sek,
    format_signed_sek,
    variance_status,
)
from utils.i18n import t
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
    toolbar_reset,
)
from utils.prompts import (
    FALLBACK_TEMPLATES,
    TUTOR_REQUIRED_SECTIONS,
    build_standardkost_interpretation_prompt,
)
from utils.standardkost import (
    control_signals,
    ewma_chart,
    high_low_split,
    individuals_chart,
    ols_cost_split,
    variance_decomposition_rorlig,
    variance_fixed_overhead_volume,
    variance_summary,
)
from utils.state_save import (
    clear_state,
    link_records,
    load_state,
    restore_number,
    save_state,
)
from utils.tables import fin_dataframe
from utils.tutor import render_tutor_explanation, tutor_panel
from utils.ui import (
    APP_UPDATED,
    callout,
    footer_note,
    inject_css,
    kpi_card,
    ledger_table,
    module_footer,
    page_header,
    render_kpi_row,
    render_sidebar,
    show_amount_caption,
    stamp,
    variance_chip,
)

_XLSX_MIME = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_COMPONENTS = ("volymavvikelse", "prisavvikelse", "effektivitetsavvikelse")
_COMPONENT_LABELS = {
    "volymavvikelse": "Volymavvikelse",
    "prisavvikelse": "Prisavvikelse",
    "effektivitetsavvikelse": "Effektivitetsavvikelse",
}

# Item table columns
_C_NAME = "Kostnadsslag"
_C_UNIT = "Enhet"
_C_SP = "Standardpris (kr/enhet)"
_C_SF = "Standardförbrukning (enheter/st)"
_C_VP = "Verkligt pris (kr/enhet)"
_C_VF = "Verklig förbrukning (enheter/st)"
_ITEM_COLUMNS = [_C_NAME, _C_UNIT, _C_SP, _C_SF, _C_VP, _C_VF]

_DEFAULT_ITEMS = [
    {_C_NAME: "Direkt material", _C_UNIT: "kg", _C_SP: 50.0, _C_SF: 2.0, _C_VP: 55.0, _C_VF: 2.1},
    {_C_NAME: "Direkt lön", _C_UNIT: "timmar", _C_SP: 220.0, _C_SF: 0.5, _C_VP: 230.0, _C_VF: 0.48},
    {_C_NAME: "Rörliga omkostnader", _C_UNIT: "maskintimmar", _C_SP: 80.0, _C_SF: 0.3, _C_VP: 78.0, _C_VF: 0.33},
]
_DEFAULTS = {
    "std_volym": 1000.0,
    "verk_volym": 1100.0,
    "fast_budget": 500_000.0,
    "fast_verkligt": 550_000.0,
    "fast_normal_volym": 1000.0,
    "fast_verklig_volym": 1100.0,
}


# Twelve months of overhead and activity for the regression tab: roughly
# 180 000 kr fixed, 92 kr per machine hour and 1 500 kr per setup, with noise.
_C_PER = "Period"
_C_X1 = "Drivare 1"
_C_X2 = "Drivare 2"
_C_Y = "Omkostnader (kr)"
_DEFAULT_OLS = pd.DataFrame({
    _C_PER: ["Jan", "Feb", "Mar", "Apr", "Maj", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dec"],
    _C_X1: [720.0, 650.0, 810.0, 880.0, 760.0, 690.0, 620.0, 700.0, 840.0, 930.0, 980.0, 790.0],
    _C_X2: [12.0, 9.0, 14.0, 15.0, 11.0, 10.0, 8.0, 12.0, 16.0, 17.0, 20.0, 13.0],
    _C_Y: [264_500.0, 254_300.0, 277_900.0, 284_200.0, 266_800.0, 258_900.0,
           247_600.0, 262_100.0, 283_400.0, 291_700.0, 300_900.0, 271_200.0],
})

# Eighteen months of total variances for the control chart: random noise
# for a year, then a creeping unfavourable shift.
_C_VAR = "Avvikelse (kr)"
_DEFAULT_SPC = pd.DataFrame({
    _C_PER: [f"{m} {y}" for y, months in ((2025, ("jan", "feb", "mar", "apr", "maj", "jun",
                                                   "jul", "aug", "sep", "okt", "nov", "dec")),
                                          (2026, ("jan", "feb", "mar", "apr", "maj", "jun")))
             for m in months],
    _C_VAR: [2_100.0, -4_800.0, 3_500.0, -1_200.0, 5_600.0, -3_900.0, 800.0, -2_500.0,
             4_200.0, -600.0, -5_200.0, 1_900.0, 3_800.0, 6_100.0, 7_900.0, 6_900.0,
             9_800.0, 14_000.0],
})
_SPC_CHARTS = ("Individdiagram (Shewhart)", "EWMA")
_SIGMAS = ("±2σ", "±3σ")


def _items_df(records: list[dict]) -> pd.DataFrame:
    df = pd.DataFrame(records)
    for col in _ITEM_COLUMNS:
        if col not in df.columns:
            df[col] = "" if col in (_C_NAME, _C_UNIT) else 0.0
    return df[_ITEM_COLUMNS]


def _set_items_base(df: pd.DataFrame) -> None:
    """Replace the item table; the editor's own edits are cleared with it."""
    st.session_state["sk_items_df"] = df
    st.session_state.pop("sk_items_de", None)


def _num(value: object) -> float:
    try:
        out = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if pd.isna(out) else out


def _variance_card(label: str, value: float, *, size: str = "md") -> str:
    """KPI card for a variance with a text status (F/O), not colour alone."""
    status, tone = variance_status(value)
    glyph = {"negative": "▲", "positive": "▼"}.get(tone)
    return kpi_card(
        label,
        format_sek(value),
        variant="success" if value <= 0 else "danger",
        status=t(status),
        status_tone=tone,
        status_glyph=glyph,
        size=size,
    )


def _usage_ring(standard: float, actual: float) -> go.Figure:
    """Donut: actual cost as a share of standard cost.

    Under standard the ring shows the used part and what is left; over
    standard it shows the full standard and the overrun in red, and the
    centre gives the percentage either way.
    """
    share = actual / standard if standard > 0 else 0.0
    if actual <= standard:
        values = [actual, standard - actual]
        labels = [t("Verklig kostnad"), t("Kvar till standard")]
        colors = [COLORS["primary"], COLORS["neutral_light"]]
    else:
        values = [standard, actual - standard]
        labels = [t("Standardkostnad"), t("Över standard")]
        colors = [COLORS["primary"], COLORS["danger"]]
    fig = go.Figure(go.Pie(
        values=values,
        labels=labels,
        hole=0.68,
        sort=False,
        direction="clockwise",
        marker=dict(colors=colors),
        textinfo="none",
        hovertemplate="%{label}: %{value:,.0f} kr<extra></extra>",
    ))
    status = t("ofördelaktigt") if actual > standard else t("fördelaktigt") if actual < standard else ""
    fig.add_annotation(
        text=(
            f"<b>{format_percent(share)}</b><br>{t('av standardkostnaden')}"
            + (f"<br>{status}" if status else "")
        ),
        showarrow=False,
        font=dict(size=16),
    )
    apply_layout(fig, title=t("Hur stor del av standardkostnaden har gått åt?"), height=380)
    return fig


def _diverging_variances(items: list[dict]) -> go.Figure:
    """Horizontal bars, one per cost type and variance, largest first.

    Unfavourable (positive) variances point right in red, favourable ones
    left in green, so the biggest misses stand out.
    """
    rows = [
        (f"{t(r['komponent'])} · {t(_COMPONENT_LABELS[c])}", float(r[c]))
        for r in items for c in _COMPONENTS
        if abs(float(r[c])) >= 0.5
    ]
    rows.sort(key=lambda row: abs(row[1]))
    fig = go.Figure(go.Bar(
        y=[label for label, _ in rows],
        x=[value for _, value in rows],
        orientation="h",
        marker_color=[COLORS["danger"] if v > 0 else COLORS["success"] for _, v in rows],
        text=[display_minus(format_signed_sek(v)) for _, v in rows],
        textposition="outside",
        hovertemplate="%{y}: %{x:,.0f} kr<extra></extra>",
    ))
    fig.add_vline(x=0, line_color=COLORS["neutral"], line_width=1)
    apply_layout(
        fig,
        title=t("Avvikelser per post, störst överst (höger = ofördelaktigt)"),
        height=max(260, 70 + 34 * len(rows)),
        legend="none",
    )
    fig.update_yaxes(automargin=True)
    # Room beyond the longest bar on each side, so the outside labels fit.
    values = [v for _, v in rows] or [0.0]
    lo, hi = min(0.0, *values), max(0.0, *values)
    pad = 0.3 * ((hi - lo) or 1.0)
    fig.update_xaxes(range=[lo - (pad if lo < 0 else 0), hi + (pad if hi > 0 else 0)])
    fig.update_traces(cliponaxis=False)
    return fig


def _standard_vs_actual(items: list[dict]) -> go.Figure:
    """Columns: standard and actual cost per cost type, largest first."""
    ordered = sorted(items, key=lambda r: r["standard_kostnad"], reverse=True)
    names = [t(r["komponent"]) for r in ordered]
    fig = go.Figure([
        go.Bar(
            name=t("Standardkostnad"), x=names,
            y=[r["standard_kostnad"] for r in ordered], marker_color=COLORS["neutral"],
        ),
        go.Bar(
            name=t("Verklig kostnad"), x=names,
            y=[r["verklig_kostnad"] for r in ordered],
            marker_color=[
                COLORS["danger"] if r["verklig_kostnad"] > r["standard_kostnad"] else COLORS["success"]
                for r in ordered
            ],
            text=[display_minus(format_signed_sek(r["total"])) for r in ordered],
            textposition="outside",
        ),
    ])
    fig.update_layout(barmode="group")
    apply_layout(fig, title=t("Standard mot verklig kostnad per kostnadsslag (kr)"), height=400)
    return fig


def _fo_label(value: float) -> str:
    """Short F/O marker for a table row total (positive = unfavourable)."""
    if value > 0:
        return "O"
    if value < 0:
        return "F"
    return "-"


# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Standardkostnadsanalys, Ekonomistyrning",
    layout="wide",
    initial_sidebar_state="auto",
)
inject_css()
render_sidebar("standardkostnad")

for _k, _v in _DEFAULTS.items():
    st.session_state.setdefault(_k, _v)
if "sk_items_df" not in st.session_state:
    st.session_state["sk_items_df"] = _items_df(_DEFAULT_ITEMS)

st.session_state.setdefault("sk_ols_df", _DEFAULT_OLS.copy())
st.session_state.setdefault("sk_spc_df", _DEFAULT_SPC.copy())

# The regression tab renders after the tabs whose inputs it can fill, so a
# click there is parked here and applied on the next run, before those
# widgets exist.
_ols_apply = st.session_state.pop("_sk_apply_ols", None)
if _ols_apply:
    if "fast_budget" in _ols_apply:
        st.session_state["fast_budget"] = float(_ols_apply["fast_budget"])
    if "rate" in _ols_apply:
        _items_now = st.session_state["sk_items_df"].copy()
        _mask = _items_now[_C_NAME].astype(str).str.lower().str.contains("omkostnad")
        if _mask.any():
            _items_now.loc[_mask.idxmax(), _C_SP] = round(float(_ols_apply["rate"]), 2)
        else:
            _items_now = pd.concat([_items_now, _items_df([{
                _C_NAME: "Rörliga omkostnader", _C_UNIT: "maskintimmar",
                _C_SP: round(float(_ols_apply["rate"]), 2), _C_SF: 0.3,
                _C_VP: round(float(_ols_apply["rate"]), 2), _C_VF: 0.3,
            }])], ignore_index=True)
        _set_items_base(_items_now)
    st.session_state["_sk_apply_notice"] = _ols_apply.get("notice", "")

if st.session_state.pop("_reset_sk", False):
    for _k, _v in _DEFAULTS.items():
        st.session_state[_k] = _v
    _set_items_base(_items_df(_DEFAULT_ITEMS))
    st.session_state.pop("sk_scenario_info", None)
    st.session_state["sk_ols_df"] = _DEFAULT_OLS.copy()
    st.session_state.pop("sk_ols_de", None)
    st.session_state["sk_spc_df"] = _DEFAULT_SPC.copy()
    st.session_state.pop("sk_spc_de", None)

# ---------------------------------------------------------------------------
# Page header
# ---------------------------------------------------------------------------

# The right-hand slot gets the share popover at the end of the script.
header_actions = page_header(
    eyebrow=t("04 · AVVIKELSEANALYS"),
    title=t("Var uppstod avvikelserna?"),
)

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    t("Rörliga kostnader"),
    t("Fasta omkostnader"),
    t("Sammanställning"),
    t("Fast eller rörlig? (regression)"),
    t("Utreda eller inte? (styrdiagram)"),
])

_notice = st.session_state.pop("_sk_apply_notice", "")
if _notice:
    st.success(t(_notice))

# ===========================================================================
# TAB 1 -- RÖRLIGA KOSTNADER
# ===========================================================================

with tab1:
    st.markdown(
        t("Ange produktionsvolymen och, för varje rörligt kostnadsslag, standard "
        "och utfall för pris och förbrukning per tillverkad styck. Avvikelsen "
        "bryts ner i volym, pris och effektivitet per kostnadsslag.")
    )

    # Autosave: restore saved inputs once per session, before widgets render.
    _sk_saved = load_state("standardkost_rorlig")
    if _sk_saved is not None:
        for _k in ("std_volym", "verk_volym"):
            restore_number(_sk_saved, _k)
        _sk_rows = link_records(_sk_saved, "items", _ITEM_COLUMNS, (_C_NAME, _C_UNIT))
        if _sk_rows:
            _set_items_base(_items_df(_sk_rows))
        elif "std_pris" in _sk_saved:
            # Saved before the table existed: one item with the old fields.
            _set_items_base(_items_df([{
                _C_NAME: "Direkt material", _C_UNIT: "enhet",
                _C_SP: _num(_sk_saved.get("std_pris")),
                _C_SF: _num(_sk_saved.get("std_forbrukning")),
                _C_VP: _num(_sk_saved.get("verk_pris")),
                _C_VF: _num(_sk_saved.get("verk_forbrukning")),
            }]))

    _sk_scenario, _sk_code, _ = render_scenario_controls("sk", "standardkost")
    if _sk_scenario is not None:
        st.session_state["std_volym"] = _num(_sk_scenario.get("standard_volym", 1000.0)) or 1000.0
        st.session_state["verk_volym"] = _num(_sk_scenario.get("verklig_volym", 1100.0))
        st.session_state["fast_normal_volym"] = st.session_state["std_volym"]
        st.session_state["fast_verklig_volym"] = st.session_state["verk_volym"]
        _set_items_base(_items_df([{
            _C_NAME: str(_sk_scenario.get("kostnadsslag") or "Direkt material"),
            _C_UNIT: "enhet",
            _C_SP: _num(_sk_scenario.get("standard_pris", 50.0)),
            _C_SF: _num(_sk_scenario.get("standard_forbrukning", 2.0)),
            _C_VP: _num(_sk_scenario.get("verkligt_pris", 55.0)),
            _C_VF: _num(_sk_scenario.get("verklig_forbrukning", 2.1)),
        }]))
        finish_scenario("sk", "standardkost", _sk_scenario, _sk_code)
    render_scenario_info("sk")

    col_v1, col_v2 = st.columns(2, gap="large")
    with col_v1:
        std_volym = st.number_input(
            t("Standardvolym (styck)"),
            min_value=0.0,
            step=100.0,
            format="%.0f",
            key="std_volym",
            help=t("Budgeterad produktionsvolym i antal enheter"),
        )
    with col_v2:
        verk_volym = st.number_input(
            t("Verklig volym (styck)"),
            min_value=0.0,
            step=100.0,
            format="%.0f",
            key="verk_volym",
            help=t("Faktisk produktionsvolym i antal enheter"),
        )
    st.markdown(t("**Rörliga kostnadsslag**"))
    items_df: pd.DataFrame = st.data_editor(
        st.session_state["sk_items_df"],
        num_rows="dynamic",
        width="stretch",
        hide_index=True,
        key="sk_items_de",
        column_config={
            _C_NAME: st.column_config.TextColumn(
                t("Kostnadsslag"), required=True, help=t(_C_NAME)
            ),
            _C_UNIT: st.column_config.TextColumn(
                t("Enhet"), help=t("Insatsens enhet, t.ex. kg eller timmar"), width="small"
            ),
            _C_SP: st.column_config.NumberColumn(
                t("Std-pris (kr/enh)"), help=t(_C_SP),
                min_value=0.0, format="localized", width="small",
            ),
            _C_SF: st.column_config.NumberColumn(
                t("Std-förbr. (enh/st)"), help=t(_C_SF),
                min_value=0.0, format="localized", width="small",
            ),
            _C_VP: st.column_config.NumberColumn(
                t("Verkl. pris (kr/enh)"), help=t(_C_VP),
                min_value=0.0, format="localized", width="small",
            ),
            _C_VF: st.column_config.NumberColumn(
                t("Verkl. förbr. (enh/st)"), help=t(_C_VF),
                min_value=0.0, format="localized", width="small",
            ),
        },
    )

    items: list[dict] = []
    for _, row in items_df.iterrows():
        name = row.get(_C_NAME)
        if not isinstance(name, str) or not name.strip():
            continue
        res = variance_decomposition_rorlig(
            standard_volym=std_volym,
            standard_pris=_num(row.get(_C_SP)),
            standard_forbrukning_per_styck=_num(row.get(_C_SF)),
            verklig_volym=verk_volym,
            verkligt_pris=_num(row.get(_C_VP)),
            verklig_forbrukning_per_styck=_num(row.get(_C_VF)),
        )
        res["komponent"] = name.strip()
        res["enhet"] = str(row.get(_C_UNIT) or "enhet")
        res["inputs"] = (
            _num(row.get(_C_SP)), _num(row.get(_C_SF)),
            _num(row.get(_C_VP)), _num(row.get(_C_VF)),
        )
        items.append(res)

    sk_rorlig_export_slot, sk_reset_slot = results_toolbar()
    if not items:
        st.session_state["sk_rorlig_result"] = None
        st.info(t("Lägg till minst ett kostnadsslag i tabellen för att beräkna avvikelser."))
    else:
        totals = {
            key: sum(r[key] for r in items)
            for key in (*_COMPONENTS, "total", "standard_kostnad", "verklig_kostnad")
        }
        totals["reconciliation_ok"] = all(r["reconciliation_ok"] for r in items)
        st.session_state["sk_rorlig_result"] = {
            **totals,
            "items": [
                {k: r[k] for k in ("komponent", *_COMPONENTS, "total")} for r in items
            ],
        }

        render_kpi_row([
            _variance_card(t("Total avvikelse"), totals["total"]),
            *[_variance_card(t(_COMPONENT_LABELS[c]), totals[c]) for c in _COMPONENTS],
        ])

        total_chart = chart_switch("sk_chart_total", ("Vattenfall", "Ring"))
        # Waterfall: standard cost -> the three components -> actual cost
        fig_waterfall = go.Figure(go.Waterfall(
            orientation="v",
            measure=["absolute", "relative", "relative", "relative", "total"],
            x=[t("Standardkostnad"), *[t(_COMPONENT_LABELS[c]) for c in _COMPONENTS], t("Verklig kostnad")],
            y=[
                totals["standard_kostnad"],
                *[totals[c] for c in _COMPONENTS],
                totals["verklig_kostnad"],
            ],
            connector=dict(line=dict(color=COLORS["neutral"])),
            increasing=dict(marker=dict(color=COLORS["danger"])),
            decreasing=dict(marker=dict(color=COLORS["success"])),
            totals=dict(marker=dict(color=accent_color())),
            text=[
                format_sek(totals["standard_kostnad"]),
                *[format_sek(totals[c]) for c in _COMPONENTS],
                format_sek(totals["verklig_kostnad"]),
            ],
            textposition="outside",
            textfont=dict(size=11),
        ))
        apply_layout(fig_waterfall, title=t("Avvikelseanalys, alla rörliga kostnader (vattenfall)"), height=420)
        if total_chart == "Ring":
            fig_waterfall = _usage_ring(totals["standard_kostnad"], totals["verklig_kostnad"])
        show_chart(fig_waterfall)

        # Per item: which cost type drives which variance
        summary_df = variance_summary(items)
        items_chart = chart_switch(
            "sk_chart_items", ("Avvikelse per post", "Standard mot verkligt")
        )
        if items_chart == "Avvikelse per post":
            fig_items = _diverging_variances(items)
        else:
            fig_items = _standard_vs_actual(items)
        show_chart(fig_items)

        # Every variance as amount, glyph and word; the total row is the
        # sum of the cost types.
        def _amt(value: float) -> str:
            return display_minus(format_number(float(value), 0))

        st.html(ledger_table(
            [t("Kostnadsslag"), *[t(_COMPONENT_LABELS[c]) for c in _COMPONENTS], t("Totalt")],
            [
                [t(str(row["komponent"])), *[_amt(row[c]) for c in _COMPONENTS], variance_chip(float(row["total"]))]
                for _, row in summary_df.iterrows()
            ],
            total_row=[
                t("Summa"), *[_amt(totals[c]) for c in _COMPONENTS], variance_chip(totals["total"]),
            ],
            caption=t("Avvikelser per kostnadsslag"),
            meta=t("Belopp i kronor. Positivt belopp är ofördelaktigt."),
        ))

        # The reconciliation line: the three components must add up to the
        # total variance. The stamp is shown only where the app checks it.
        _comp_sum = sum(totals[c] for c in _COMPONENTS)
        _rec_diff = _comp_sum - totals["total"]
        _rec_text = t(
            "Volymavvikelse + prisavvikelse + effektivitetsavvikelse = {0}, lika med total avvikelse {1}.",
            display_minus(format_sek(_comp_sum)),
            display_minus(format_sek(totals["total"])),
        )
        if totals["reconciliation_ok"]:
            st.html(f'<div class="eks-stamp-line"><span>{html.escape(_rec_text)}</span>{stamp(t("Avstämt"))}</div>')
        else:
            st.html(
                '<div class="eks-stamp-line"><span>'
                + html.escape(t("Komponenterna summerar inte exakt till totalavvikelsen. Kontrollera inmatade värden."))
                + "</span>"
                + stamp(t("Differens {0}", format_sek(abs(_rec_diff), 2)), "diff")
                + "</div>"
            )

        # The formulas with the student's own numbers: what they need for
        # the exam, and it works without the explanation service.
        with st.expander(t("Visa uträkningen")):
            for r in items:
                sp, sf, vp, vf = r["inputs"]
                st.markdown(f"#### {t(r['komponent'])}")
                st.markdown(steps_variance(std_volym, sp, sf, verk_volym, vp, vf, unit=r["enhet"]))

        _rorlig_components = [
            {
                "typ": r["komponent"],
                **{c: r[c] for c in _COMPONENTS},
                "total": r["total"],
            }
            for r in items
        ]
        _rorlig_outputs = {"total_avvikelse": totals["total"], **{c: totals[c] for c in _COMPONENTS}}
        with tutor_panel("Tolkning"):
            render_tutor_explanation(
                state_key="sk_rorlig_llm",
                inputs={
                    "standard_volym": std_volym,
                    "verklig_volym": verk_volym,
                    "kostnadsslag": ", ".join(r["komponent"] for r in items),
                },
                outputs=_rorlig_outputs,
                build_prompt=lambda: build_standardkost_interpretation_prompt(_rorlig_components),
                fallback_text=lambda: FALLBACK_TEMPLATES["standardkost"](
                    "standardkost",
                    {"standard_volym": std_volym, "verklig_volym": verk_volym},
                    _rorlig_outputs,
                    interpretation=interpret_variances(totals),
                ),
                required_sections=TUTOR_REQUIRED_SECTIONS,
                expected_numbers=_rorlig_outputs,
                heading=None,
                spinner_label=t("Analyserar avvikelser..."),
            )

        _sk_header = scenario_header_lines(st.session_state.get("sk_scenario_info"))
        _rorlig_export_df = pd.DataFrame({
            "Kostnadsslag": [*summary_df["komponent"], "TOTALT"],
            **{
                _COMPONENT_LABELS[c]: [*summary_df[c], totals[c]] for c in _COMPONENTS
            },
            "Total avvikelse": [*summary_df["total"], totals["total"]],
        })
        toolbar_download(
            sk_rorlig_export_slot,
            t("Exportera till Excel"),
            data=cached_excel(
                {"Rorliga avvikelser": _rorlig_export_df},
                header_lines=_sk_header or None,
                charts={"Rorliga avvikelser": [{
                    "type": "column",
                    "title": "Total avvikelse per kostnadsslag",
                    "categories": table_range("A", len(summary_df), _sk_header),
                    "values": table_range("E", len(summary_df), _sk_header),
                    "position": f"A{len(_sk_header) + len(_rorlig_export_df) + 4}",
                    "y_axis_title": "Belopp (kr)",
                }]},
            ),
            file_name="avvikelser_rorliga.xlsx",
            mime=_XLSX_MIME,
            key="sk_rorlig_export",
        )

    save_state(
        "standardkost_rorlig",
        {
            "std_volym": std_volym,
            "verk_volym": verk_volym,
            "items": items_df.to_dict(orient="records"),
        },
    )

    if toolbar_reset(sk_reset_slot, t("Återställ till standardvärden"), key="sk_reset_autosave"):
        clear_state("standardkost_rorlig")
        clear_state("standardkost_fast")
        st.session_state["_reset_sk"] = True
        st.rerun()

# ===========================================================================
# TAB 2 -- FASTA OMKOSTNADER
# ===========================================================================

with tab2:
    st.markdown(
        t("Fasta omkostnader fördelas på produkterna med en sats per styck som "
        "bygger på normalvolymen. Avvikelsen delas i en **budgetavvikelse** "
        "(vi betalade mer eller mindre än budget) och en **volymavvikelse** "
        "(vi tillverkade mer eller mindre än normalvolymen, så för lite eller "
        "för mycket omkostnader fördelades).")
    )

    _sk_fast_saved = load_state("standardkost_fast")
    if _sk_fast_saved is not None:
        for _k in ("fast_budget", "fast_verkligt", "fast_normal_volym", "fast_verklig_volym"):
            restore_number(_sk_fast_saved, _k)

    if st.button(t("Hämta volymer från Rörliga kostnader"), key="fast_pull_volumes"):
        st.session_state["fast_normal_volym"] = float(st.session_state["std_volym"])
        st.session_state["fast_verklig_volym"] = float(st.session_state["verk_volym"])

    col_fix_in, col_fix_res = st.columns([1, 2], gap="large")

    with col_fix_in:
        st.markdown(t("**Fasta omkostnader**"))
        budget_belopp = st.number_input(
            t("Budgeterat belopp (kr)"),
            min_value=0.0,
            step=10_000.0,
            format="%.0f",
            key="fast_budget",
            help=t("Budgeterade fasta omkostnader för perioden"),
        )
        show_amount_caption(budget_belopp)
        verkligt_belopp = st.number_input(
            t("Verkligt belopp (kr)"),
            min_value=0.0,
            step=10_000.0,
            format="%.0f",
            key="fast_verkligt",
            help=t("Verkliga fasta omkostnader för perioden"),
        )
        show_amount_caption(verkligt_belopp)
        st.markdown(t("**Volym**"))
        normal_volym = st.number_input(
            t("Normalvolym (styck)"),
            min_value=0.0,
            step=100.0,
            format="%.0f",
            key="fast_normal_volym",
            help=t("Den volym som omkostnadssatsen bygger på (budget / normalvolym = sats per styck)"),
        )
        fast_verklig_volym = st.number_input(
            t("Verklig volym (styck)"),
            min_value=0.0,
            step=100.0,
            format="%.0f",
            key="fast_verklig_volym",
            help=t("Faktisk produktionsvolym under perioden"),
        )

    with col_fix_res:
        sk_fast_export_slot, _ = results_toolbar()
        fast_result = variance_fixed_overhead_volume(
            budget_belopp, verkligt_belopp, normal_volym, fast_verklig_volym
        )
        st.session_state["sk_fast_result"] = fast_result

        render_kpi_row([
            _variance_card(t("Budgetavvikelse"), fast_result["budgetavvikelse"]),
            _variance_card(t("Volymavvikelse"), fast_result["volymavvikelse"]),
            _variance_card(t("Total avvikelse"), fast_result["total"]),
        ])
        if normal_volym <= 0:
            st.warning(t("Ange en normalvolym över noll för att räkna ut volymavvikelsen."))

        parts = []
        if fast_result["budgetavvikelse"] > 0:
            parts.append(t(
                "De fasta omkostnaderna blev {0} högre än budget (ofördelaktig budgetavvikelse).",
                format_sek(fast_result["budgetavvikelse"]),
            ))
        elif fast_result["budgetavvikelse"] < 0:
            parts.append(t(
                "De fasta omkostnaderna blev {0} lägre än budget (fördelaktig budgetavvikelse).",
                format_sek(abs(fast_result["budgetavvikelse"])),
            ))
        if normal_volym > 0 and fast_result["volymavvikelse"] > 0:
            parts.append(t(
                "Volymen låg under normalvolymen, så {0} av de fasta omkostnaderna "
                "fördelades aldrig ut på produkterna (ofördelaktig volymavvikelse, undertäckning).",
                format_sek(fast_result["volymavvikelse"]),
            ))
        elif normal_volym > 0 and fast_result["volymavvikelse"] < 0:
            parts.append(t(
                "Volymen låg över normalvolymen, så {0} mer än budget fördelades ut "
                "(fördelaktig volymavvikelse, övertäckning).",
                format_sek(abs(fast_result["volymavvikelse"])),
            ))
        if parts:
            st.html(callout(
                "negative" if fast_result["total"] > 0 else "positive",
                t("Ofördelaktigt totalt.") if fast_result["total"] > 0 else t("Fördelaktigt totalt."),
                " ".join(parts),
            ))
        else:
            st.info(t("Inga avvikelser. Utfallet matchar budget och normalvolym."))

        fig_fast = go.Figure()
        fig_fast.add_trace(go.Bar(
            x=[t("Budgeterat"), t("Verkligt"), t("Fördelat på produkterna")],
            y=[budget_belopp, verkligt_belopp, fast_result["absorberat"]],
            marker_color=[COLORS["primary"], COLORS["primary_light"], COLORS["neutral"]],
            text=[
                format_sek(budget_belopp),
                format_sek(verkligt_belopp),
                format_sek(fast_result["absorberat"]),
            ],
            textposition="outside",
            textfont=dict(size=11),
        ))
        apply_layout(fig_fast, title=t("Fasta omkostnader: budget, utfall och fördelat"), height=380)
        show_chart(fig_fast)

        with st.expander(t("Visa uträkningen")):
            st.markdown(
                steps_fixed_overhead(budget_belopp, verkligt_belopp, normal_volym, fast_verklig_volym)
            )

        _sk_header_fast = scenario_header_lines(st.session_state.get("sk_scenario_info"))
        _fast_export_df = pd.DataFrame({
            "Post": [
                "Budgeterat belopp", "Verkligt belopp", "Fördelat (absorberat)",
                "Budgetavvikelse", "Volymavvikelse", "Total avvikelse",
            ],
            "Belopp (kr)": [
                budget_belopp, verkligt_belopp, fast_result["absorberat"],
                fast_result["budgetavvikelse"], fast_result["volymavvikelse"],
                fast_result["total"],
            ],
        })
        toolbar_download(
            sk_fast_export_slot,
            t("Exportera till Excel"),
            data=cached_excel(
                {"Fasta omkostnader": _fast_export_df},
                header_lines=_sk_header_fast or None,
                charts={"Fasta omkostnader": [{
                    "type": "column",
                    "title": "Fasta omkostnader och avvikelser",
                    "categories": table_range("A", len(_fast_export_df), _sk_header_fast),
                    "values": table_range("B", len(_fast_export_df), _sk_header_fast),
                    "position": "D2",
                    "y_axis_title": "Belopp (kr)",
                }]},
            ),
            file_name="avvikelser_fasta.xlsx",
            mime=_XLSX_MIME,
            key="sk_fast_export",
        )

    save_state(
        "standardkost_fast",
        {
            "fast_budget": budget_belopp,
            "fast_verkligt": verkligt_belopp,
            "fast_normal_volym": normal_volym,
            "fast_verklig_volym": fast_verklig_volym,
        },
    )

    _fast_components = [{
        "typ": "Fast omkostnad",
        "budgeterat": budget_belopp,
        "verkligt": verkligt_belopp,
        "budgetavvikelse": fast_result["budgetavvikelse"],
        "volymavvikelse": fast_result["volymavvikelse"],
    }]
    _fast_outputs = {
        "budgetavvikelse": fast_result["budgetavvikelse"],
        "volymavvikelse": fast_result["volymavvikelse"],
        "total_avvikelse": fast_result["total"],
    }
    with tutor_panel("Tolkning"):
        render_tutor_explanation(
            state_key="sk_fast_llm",
            inputs={
                "budgeterat": budget_belopp,
                "verkligt": verkligt_belopp,
                "normalvolym": normal_volym,
                "verklig_volym": fast_verklig_volym,
            },
            outputs=_fast_outputs,
            build_prompt=lambda: build_standardkost_interpretation_prompt(_fast_components),
            fallback_text=lambda: FALLBACK_TEMPLATES["standardkost"](
                "standardkost",
                {"budgeterat": budget_belopp, "verkligt": verkligt_belopp},
                _fast_outputs,
                interpretation=(
                    "Budgetavvikelsen följs upp av den som ansvarar för kostnaderna, "
                    "volymavvikelsen av den som planerar produktion och försäljning. "
                    "Volymavvikelsen är ingen verklig kostnad utan visar hur mycket av "
                    "de fasta omkostnaderna som inte fördelades ut på produkterna."
                ),
            ),
            expected_numbers={"total_avvikelse": fast_result["total"]},
            heading=None,
            spinner_label=t("Analyserar..."),
        )

# ===========================================================================
# TAB 3 -- SAMMANSTÄLLNING
# ===========================================================================

with tab3:
    st.markdown(
        t("Sammanställning av alla avvikelser från rörliga kostnader och fasta omkostnader. "
        "Ger en helhetsbild av kostnadsavvikelserna för perioden.")
    )

    rorlig_res = st.session_state.get("sk_rorlig_result")
    fast_res = st.session_state.get("sk_fast_result")

    # Defined unconditionally: the blocks below and the chat at the bottom
    # must not depend on which branch executed.
    total_all = 0.0
    bar_names: list[str] = []
    bar_values: list[float] = []
    rorlig_total = rorlig_res["total"] if rorlig_res else 0.0
    fast_total = fast_res["total"] if fast_res else 0.0

    sk_sum_export_slot, _ = results_toolbar()
    if rorlig_res is None and fast_res is None:
        st.info(
            t("Inga beräkningar tillgängliga. "
            "Fyll i värden i flikarna 'Rörliga kostnader' och 'Fasta omkostnader' först.")
        )
    else:
        total_all = rorlig_total + fast_total

        render_kpi_row([
            _variance_card(t("Total avvikelse (alla)"), total_all),
            _variance_card(t("Rörliga kostnader"), rorlig_total),
            _variance_card(t("Fasta omkostnader"), fast_total),
        ])

        summary_rows: list[dict] = []
        if rorlig_res:
            for item in rorlig_res["items"]:
                for comp in _COMPONENTS:
                    summary_rows.append({
                        "Komponent": f"{t(_COMPONENT_LABELS[comp])}, {t(item['komponent']).lower()}",
                        "Belopp (kr)": item[comp],
                        "Typ": "Rörlig",
                    })
            for comp in _COMPONENTS:
                bar_names.append(t(_COMPONENT_LABELS[comp]))
                bar_values.append(rorlig_res[comp])
        if fast_res:
            summary_rows.append({
                "Komponent": "Budgetavvikelse, fasta omkostnader",
                "Belopp (kr)": fast_res["budgetavvikelse"],
                "Typ": "Fast",
            })
            summary_rows.append({
                "Komponent": "Volymavvikelse, fasta omkostnader",
                "Belopp (kr)": fast_res["volymavvikelse"],
                "Typ": "Fast",
            })
            bar_names.extend([t("Budgetavvikelse (fasta)"), t("Volymavvikelse (fasta)")])
            bar_values.extend([fast_res["budgetavvikelse"], fast_res["volymavvikelse"]])

        if summary_rows:
            dominant = max(summary_rows, key=lambda r: abs(r["Belopp (kr)"]))
            direction = t("fördelaktig") if dominant["Belopp (kr)"] < 0 else t("ofördelaktig")
            st.info(
                t(
                    "Största enskilda avvikelse: {0} på {1} ({2}). Den bör prioriteras vid uppföljningen.",
                    dominant['Komponent'],
                    format_sek(dominant['Belopp (kr)']),
                    direction,
                )
            )

        bar_colors = [
            COLORS["success"] if v < 0 else (COLORS["danger"] if v > 0 else COLORS["neutral"])
            for v in bar_values
        ]
        fig_summary = go.Figure()
        fig_summary.add_trace(go.Bar(
            x=bar_names,
            y=bar_values,
            marker_color=bar_colors,
            text=[format_signed_sek(v) for v in bar_values],
            textposition="outside",
            textfont=dict(size=11),
        ))
        fig_summary.add_hline(y=0, line_dash="dot", line_color=COLORS["neutral"], line_width=1)
        apply_layout(fig_summary, title=t("Sammanställning av alla avvikelser"), height=420)
        show_chart(fig_summary)

        # Display: per-row F/O and a Summa row from fin_dataframe; the export
        # frame keeps its own TOTALT row and original columns.
        display_df = pd.DataFrame(summary_rows)
        display_df["F/O"] = display_df["Belopp (kr)"].map(_fo_label)
        fin_dataframe(
            display_df,
            money=["Belopp (kr)"],
            text=["Komponent", "Typ", "F/O"],
            total_row="Summa",
        )
        summary_rows.append({"Komponent": "TOTALT", "Belopp (kr)": total_all, "Typ": ""})
        export_df = pd.DataFrame(summary_rows)

        _sum_header = scenario_header_lines(st.session_state.get("sk_scenario_info"))
        toolbar_download(
            sk_sum_export_slot,
            t("Exportera till Excel"),
            data=cached_excel(
                {"Sammanställning": export_df},
                header_lines=_sum_header or None,
                charts={"Sammanställning": [{
                    "type": "bar",
                    "title": "Avvikelser per komponent",
                    "categories": table_range("A", len(export_df) - 1, _sum_header),
                    "values": table_range("B", len(export_df) - 1, _sum_header),
                    "position": "E2",
                    "x_axis_title": "Belopp (kr)",
                }]},
            ),
            file_name="standardkostnadsanalys.xlsx",
            mime=_XLSX_MIME,
        )

    with tutor_panel("Tolkning"):
        if bar_values:
            _all_components: list[dict] = []
            if rorlig_res:
                for item in rorlig_res["items"]:
                    _all_components.append({"typ": item["komponent"], **{c: item[c] for c in _COMPONENTS}})
            if fast_res:
                _all_components.append({
                    "typ": "Fast omkostnad",
                    "budgetavvikelse": fast_res["budgetavvikelse"],
                    "volymavvikelse": fast_res["volymavvikelse"],
                })
            _expected: dict[str, float] = {"total_avvikelse": total_all}
            if rorlig_res:
                for comp in _COMPONENTS:
                    _expected[comp] = rorlig_res[comp]
            render_tutor_explanation(
                state_key="sk_summary_llm",
                inputs={"rorlig_total": rorlig_total, "fast_avvikelse": fast_total},
                outputs=_expected,
                build_prompt=lambda: build_standardkost_interpretation_prompt(_all_components),
                fallback_text=lambda: FALLBACK_TEMPLATES["standardkost"](
                    "standardkost",
                    {"rorlig_total": rorlig_total, "fast_avvikelse": fast_total},
                    {"total_avvikelse": total_all},
                    interpretation=(
                        interpret_variances(rorlig_res) if rorlig_res else None
                    ),
                ),
                expected_numbers=_expected,
                heading=None,
                spinner_label=t("Analyserar sammanställning..."),
            )

        render_qa_chat(
            chat_key="sk_chat_history",
            input_key="sk_chat_input",
            placeholder=t("Fråga om standardkostnadsanalysen"),
            context="standardkost",
            inputs={"total_avvikelse": total_all} if bar_values else {},
            outputs={"total_avvikelse": total_all} if bar_values else {},
            ground=False,
        )
    st.caption(
        t("Positivt belopp = ofördelaktig avvikelse (högre kostnad än standard), "
        "negativt belopp = fördelaktig.")
    )

# ===========================================================================
# TAB 4 -- FAST ELLER RÖRLIG? (REGRESSION)
# ===========================================================================

with tab4:
    st.markdown(
        t("Innan omkostnadsavvikelser kan räknas ut behövs en uppdelning i en fast del "
        "per period och en rörlig sats per enhet av en kostnadsdrivare. Regressionen "
        "(minsta kvadratmetoden, OLS) anpassar linjen **omkostnader = a + b × drivare** "
        "till alla perioder. **a** skattar de fasta omkostnaderna, **b** den rörliga "
        "satsen och **R²** hur stor del av variationen drivaren förklarar.")
    )
    col_ols_in, col_ols_res = st.columns([2, 3], gap="large")
    with col_ols_in:
        x1_name = st.text_input(t("Kostnadsdrivare 1"), value=t("Maskintimmar"), key="sk_ols_x1_name")
        use_x2 = st.checkbox(
            t("Lägg till en andra kostnadsdrivare (multipel regression)"),
            key="sk_ols_use_x2",
            help=t("Används när omkostnaderna beror på mer än en sak, till exempel både maskintimmar och antal ställ."),
        )
        x2_name = (
            st.text_input(t("Kostnadsdrivare 2"), value=t("Antal ställ"), key="sk_ols_x2_name")
            if use_x2 else ""
        )
        _ols_cols = [_C_PER, _C_X1, *([_C_X2] if use_x2 else []), _C_Y]
        ols_df: pd.DataFrame = st.data_editor(
            st.session_state["sk_ols_df"][_ols_cols],
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key="sk_ols_de",
            column_config={
                _C_PER: st.column_config.TextColumn(t("Period")),
                _C_X1: st.column_config.NumberColumn(x1_name or t("Drivare 1"), min_value=0.0),
                _C_X2: st.column_config.NumberColumn(x2_name or t("Drivare 2"), min_value=0.0),
                _C_Y: st.column_config.NumberColumn(t("Omkostnader (kr)"), min_value=0.0, format="localized"),
            },
        )
        st.caption(t("Fyll i en rad per period: drivarens volym och de totala omkostnaderna."))

    _ols_clean = ols_df.dropna(subset=[c for c in _ols_cols if c != _C_PER])
    _x_cols = [_C_X1, *([_C_X2] if use_x2 else [])]
    with col_ols_res:
        try:
            ols = ols_cost_split(
                _ols_clean[_x_cols].astype(float).values.tolist() if use_x2
                else _ols_clean[_C_X1].astype(float).tolist(),
                _ols_clean[_C_Y].astype(float).tolist(),
            )
            hl = high_low_split(_ols_clean[_C_X1].astype(float).tolist(), _ols_clean[_C_Y].astype(float).tolist())
        except (ValueError, KeyError, TypeError, np.linalg.LinAlgError):
            ols = hl = None
            st.info(t("Regressionen behöver minst fyra perioder där drivaren varierar."))

        if ols is not None:
            _names = [x1_name or t("Drivare 1"), *([x2_name or t("Drivare 2")] if use_x2 else [])]
            r2_tone = "positive" if ols["r2"] >= 0.8 else "caution" if ols["r2"] >= 0.5 else "negative"
            render_kpi_row([
                kpi_card(t("Fasta omkostnader per period (a)"), format_sek(ols["a"]), size="sm"),
                *[
                    kpi_card(
                        t("Rörlig sats b ({0})", name.lower()), format_sek(b, decimals=2),
                        delta=t("p-värde {0}", format_number(p, 3)), delta_direction="flat", size="sm",
                    )
                    for name, b, p in zip(_names, ols["b"], ols["p_b"], strict=True)
                ],
                kpi_card(
                    t("Förklaringsgrad (R²)"), format_percent(ols["r2"]),
                    status=t("Stark") if r2_tone == "positive" else t("Måttlig") if r2_tone == "caution" else t("Svag"),
                    status_tone=r2_tone, size="sm",
                ),
            ])

            ols_chart = chart_switch("sk_chart_ols", ("Spridningsdiagram", "Residualer"))
            _y = _ols_clean[_C_Y].astype(float).tolist()
            _periods = [str(v) for v in _ols_clean[_C_PER].fillna("").tolist()]
            if ols_chart == "Spridningsdiagram" and not use_x2:
                _x = _ols_clean[_C_X1].astype(float).tolist()
                _xs = [min(_x), max(_x)]
                fig_ols = go.Figure()
                fig_ols.add_trace(go.Scatter(
                    x=_x, y=_y, mode="markers", name=t("Perioder"), text=_periods,
                    marker=dict(size=9, color=COLORS["primary"]),
                    hovertemplate="%{text}: %{x:,.0f} → %{y:,.0f} kr<extra></extra>",
                ))
                fig_ols.add_trace(go.Scatter(
                    x=_xs, y=[ols["a"] + ols["b"][0] * v for v in _xs], mode="lines",
                    name=t("OLS-linje"), line=dict(color=COLORS["primary"], width=2),
                ))
                fig_ols.add_trace(go.Scatter(
                    x=_xs, y=[hl["a"] + hl["b"] * v for v in _xs], mode="lines",
                    name=t("High-low-linje"), line=dict(color=COLORS["warning"], width=2, dash="dash"),
                ))
                fig_ols.add_trace(go.Scatter(
                    x=[_x[hl["low"]], _x[hl["high"]]], y=[_y[hl["low"]], _y[hl["high"]]],
                    mode="markers", name=t("Punkter som high-low använder"),
                    marker=dict(size=14, symbol="circle-open", color=COLORS["warning"], line=dict(width=2)),
                ))
                apply_layout(fig_ols, title=t("Omkostnader mot {0}", x1_name.lower() or t("drivare")), height=400, legend="inside")
                fig_ols.update_xaxes(title_text=x1_name)
                fig_ols.update_yaxes(title_text=t("Omkostnader (kr)"))
            elif ols_chart == "Spridningsdiagram":
                fig_ols = go.Figure()
                fig_ols.add_trace(go.Scatter(
                    x=ols["fitted"], y=_y, mode="markers", text=_periods, name=t("Perioder"),
                    marker=dict(size=9, color=COLORS["primary"]),
                    hovertemplate="%{text}: %{x:,.0f} → %{y:,.0f} kr<extra></extra>",
                ))
                _lim = [min(_y + ols["fitted"]), max(_y + ols["fitted"])]
                fig_ols.add_trace(go.Scatter(
                    x=_lim, y=_lim, mode="lines", name=t("Perfekt skattning"),
                    line=dict(color=COLORS["neutral"], dash="dot"),
                ))
                apply_layout(fig_ols, title=t("Verkliga mot skattade omkostnader (kr)"), height=400, legend="inside")
                fig_ols.update_xaxes(title_text=t("Skattat av regressionen (kr)"))
                fig_ols.update_yaxes(title_text=t("Verkligt (kr)"))
            else:
                fig_ols = go.Figure(go.Bar(
                    x=_periods, y=ols["residuals"],
                    marker_color=[COLORS["danger"] if r > 0 else COLORS["success"] for r in ols["residuals"]],
                    hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
                ))
                fig_ols.add_hline(y=0, line_color=COLORS["neutral"], line_width=1)
                apply_layout(fig_ols, title=t("Residualer: verkligt minus skattat per period (kr)"), height=360, legend="none")
            show_chart(fig_ols)

            fin_dataframe(
                pd.DataFrame({
                    "Metod": ["OLS (alla perioder)", "High-low (två perioder)"],
                    "Fast del a (kr)": [ols["a"], hl["a"]],
                    "Rörlig sats b (kr)": [ols["b"][0], hl["b"]],
                }),
                money=["Fast del a (kr)", "Rörlig sats b (kr)"],
                money_decimals={"Rörlig sats b (kr)": 2},
                text=["Metod"],
            )
            _diff = hl["b"] - ols["b"][0]
            _r2_text = (
                t("Drivaren förklarar {0} av variationen i omkostnaderna, så den är ett bra val.", format_percent(ols["r2"]))
                if ols["r2"] >= 0.8 else
                t("Drivaren förklarar bara {0} av variationen. Pröva en annan eller en andra kostnadsdrivare.", format_percent(ols["r2"]))
            )
            st.info(
                _r2_text + " " + t(
                    "High-low bygger bara på perioderna med lägst och högst aktivitet och ger "
                    "en rörlig sats som skiljer {0} per enhet från OLS. OLS använder alla {1} "
                    "perioder och är därför mindre känslig för en enskild ovanlig månad.",
                    display_minus(format_signed_sek(_diff, decimals=2)), ols["n"],
                )
            )
            with st.expander(t("Visa uträkningen")):
                st.markdown(t(
                    "**OLS** väljer a och b så att summan av de kvadrerade residualerna "
                    "(verkligt minus skattat) blir så liten som möjligt.\n\n"
                    "- a = {0}\n- b = {1} per enhet\n- R² = 1 − (summa kvadrerade residualer / "
                    "total kvadratsumma) = {2}\n\n"
                    "**High-low:** b = (högsta kostnad − lägsta kostnad) / (högsta aktivitet − "
                    "lägsta aktivitet) = {3}, a = högsta kostnad − b × högsta aktivitet = {4}.",
                    format_sek(ols["a"]), format_sek(ols["b"][0], decimals=2),
                    format_percent(ols["r2"]), format_sek(hl["b"], decimals=2), format_sek(hl["a"]),
                ))
            b1, b2 = st.columns(2)
            if b1.button(t("Använd a som budget för fasta omkostnader"), key="sk_ols_to_fast", width="stretch"):
                st.session_state["_sk_apply_ols"] = {
                    "fast_budget": round(ols["a"], -2),
                    "notice": "De fasta omkostnaderna i fliken Fasta omkostnader bygger nu på regressionen.",
                }
                st.rerun()
            if b2.button(t("Använd b som standardpris för rörliga omkostnader"), key="sk_ols_to_rate", width="stretch"):
                st.session_state["_sk_apply_ols"] = {
                    "rate": ols["b"][0],
                    "notice": "Standardpriset för rörliga omkostnader i fliken Rörliga kostnader bygger nu på regressionen.",
                }
                st.rerun()

# ===========================================================================
# TAB 5 -- UTREDA ELLER INTE? (STYRDIAGRAM)
# ===========================================================================

with tab5:
    st.markdown(
        t("Varje månad har små avvikelser av ren slump. Ett styrdiagram behandlar "
        "avvikelsen som en process: bara när den hamnar utanför styrgränserna, eller "
        "när sju perioder i rad ligger på samma sida om mittlinjen, är det värt att "
        "utreda. Mittlinjen är noll, den avvikelse en riktig standard ger i snitt.")
    )
    col_spc_in, col_spc_res = st.columns([2, 3], gap="large")
    with col_spc_in:
        _rorlig_now = st.session_state.get("sk_rorlig_result")
        if _rorlig_now and st.button(
            t("Lägg till periodens avvikelse ({0})", display_minus(format_signed_sek(_rorlig_now["total"]))),
            key="sk_spc_add", width="stretch",
            help=t("Lägger till den totala avvikelsen från fliken Rörliga kostnader som en ny period sist i serien."),
        ):
            _spc_now = st.session_state.get("sk_spc_df", _DEFAULT_SPC).copy()
            _spc_now = pd.concat([_spc_now, pd.DataFrame({
                _C_PER: [t("Period {0}", len(_spc_now) + 1)], _C_VAR: [float(_rorlig_now["total"])],
            })], ignore_index=True)
            st.session_state["sk_spc_df"] = _spc_now
            st.session_state.pop("sk_spc_de", None)
        spc_df: pd.DataFrame = st.data_editor(
            st.session_state["sk_spc_df"],
            num_rows="dynamic",
            width="stretch",
            hide_index=True,
            key="sk_spc_de",
            column_config={
                _C_PER: st.column_config.TextColumn(t("Period")),
                _C_VAR: st.column_config.NumberColumn(t("Avvikelse (kr)"), format="localized"),
            },
        )
        spc_kind = chart_switch("sk_spc_kind", _SPC_CHARTS, label="Typ av styrdiagram")
        sigma_choice = st.radio(
            t("Styrgränser"), _SIGMAS, index=1, horizontal=True, key="sk_spc_sigma",
            help=t("±2σ larmar oftare och hittar förändringar tidigare, men ger fler falsklarm. ±3σ är vanligast."),
        )
        _vals_all = [float(v) for v in spc_df[_C_VAR].dropna().tolist()]
        baseline = st.number_input(
            t("Basperiod (antal perioder)"),
            min_value=2, max_value=max(2, len(_vals_all)), value=min(12, max(2, len(_vals_all))),
            step=1, key="sk_spc_baseline",
            help=t("Perioderna som spridningen (σ) skattas från. Välj en period då processen gick som normalt."),
        )
        lam = 0.2
        if spc_kind == "EWMA":
            lam = st.slider(
                t("Vikt för senaste perioden (λ)"), 0.05, 0.5, 0.2, 0.05, key="sk_spc_lambda",
                help=t("Lågt λ jämnar ut mer och fångar små, bestående förskjutningar."),
            )

    with col_spc_res:
        _periods_spc = [str(v) for v in spc_df.dropna(subset=[_C_VAR])[_C_PER].fillna("").tolist()]
        k_sigma = 2.0 if sigma_choice == "±2σ" else 3.0
        if len(_vals_all) < 3:
            st.info(t("Lägg in minst tre perioder för att rita styrdiagrammet."))
        else:
            if spc_kind == "EWMA":
                chart = ewma_chart(_vals_all, baseline=int(baseline), k=k_sigma, lam=lam)
            else:
                chart = individuals_chart(_vals_all, baseline=int(baseline), k=k_sigma)
            # Successive EWMA values depend on each other, so long runs on one
            # side are expected there; the run rule only fits the X chart.
            signals = control_signals(
                chart, run=7 if spc_kind != "EWMA" else len(_vals_all) + 1
            )
            _unfav = [s for s in signals if s["side"] == "ofördelaktig"]
            render_kpi_row([
                kpi_card(
                    t("Perioder att utreda"), str(len(signals)),
                    variant="danger" if _unfav else ("warning" if signals else "success"),
                    status=t("Inga larm") if not signals else t("Utred"),
                    status_tone="positive" if not signals else "negative",
                    size="sm",
                ),
                kpi_card(t("Standardavvikelse"), format_sek(chart["sigma"]), size="sm"),
                kpi_card(t("Övre styrgräns"), format_sek(chart["ucl"][-1]), size="sm"),
            ])
            fig_spc = go.Figure()
            if spc_kind == "EWMA":
                fig_spc.add_trace(go.Scatter(
                    x=_periods_spc, y=_vals_all, mode="markers", name=t("Avvikelse"),
                    marker=dict(size=6, color=COLORS["neutral"]),
                ))
            fig_spc.add_trace(go.Scatter(
                x=_periods_spc, y=chart["stat"], mode="lines+markers",
                name=t("EWMA") if spc_kind == "EWMA" else t("Avvikelse"),
                line=dict(color=COLORS["primary"], width=2),
            ))
            fig_spc.add_trace(go.Scatter(
                x=_periods_spc, y=chart["ucl"], mode="lines", name=t("Styrgränser"),
                line=dict(color=COLORS["danger"], dash="dash", width=1.5),
            ))
            fig_spc.add_trace(go.Scatter(
                x=_periods_spc, y=chart["lcl"], mode="lines", showlegend=False,
                line=dict(color=COLORS["danger"], dash="dash", width=1.5),
            ))
            fig_spc.add_hline(y=chart["center"], line_color=COLORS["neutral"], line_width=1)
            if int(baseline) < len(_vals_all):
                fig_spc.add_vline(
                    x=int(baseline) - 0.5, line_dash="dot", line_color=COLORS["neutral"],
                    annotation_text=t("Slut på basperiod"), annotation_position="top left",
                )
            if signals:
                fig_spc.add_trace(go.Scatter(
                    x=[_periods_spc[s["index"]] for s in signals],
                    y=[chart["stat"][s["index"]] for s in signals],
                    mode="markers", name=t("Utred"),
                    marker=dict(size=15, symbol="x", color=COLORS["danger"], line=dict(width=1)),
                ))
            apply_layout(
                fig_spc,
                title=t("{0}: avvikelse per period (kr)", t(spc_kind)),
                height=400,
            )
            show_chart(fig_spc)
            if signals:
                fin_dataframe(
                    pd.DataFrame({
                        "Period": [_periods_spc[s["index"]] for s in signals],
                        "Avvikelse (kr)": [_vals_all[s["index"]] for s in signals],
                        "Regel": [
                            t("Utanför styrgränsen") if s["rule"] == "utanför"
                            else t("Sju perioder i rad på samma sida") for s in signals
                        ],
                        "Riktning": [t(s["side"].capitalize()) for s in signals],
                    }),
                    money=["Avvikelse (kr)"],
                    text=["Period", "Regel", "Riktning"],
                )
                st.warning(t(
                    "Utred perioderna i tabellen. En avvikelse utanför gränserna är troligen inte "
                    "slump, och en lång serie åt samma håll tyder på att något har ändrats, "
                    "till exempel priser eller arbetssätt, eller att standarden behöver ses över."
                ))
            else:
                st.success(t(
                    "Alla avvikelser ligger inom styrgränserna och utan långa serier åt samma håll. "
                    "De kan förklaras av slump, så ingen utredning behövs."
                ))
            st.caption(t(
                "σ skattas från basperiodens glidande variationsvidd (σ ≈ genomsnittlig "
                "skillnad mellan två perioder i rad / 1,128). EWMA väger ihop alla tidigare "
                "perioder och reagerar därför på små förskjutningar som ett vanligt diagram missar. "
                "Regeln om sju perioder i rad används bara i individdiagrammet, eftersom "
                "EWMA-värden i rad hänger ihop."
            ))

# One share link for the whole page: the URL holds the inputs of every tab.
# Rendered last (after every save_state) into the header's action slot.
render_share_link(header_actions)

module_footer("standardkostnad")
st.html(footer_note(updated=APP_UPDATED))

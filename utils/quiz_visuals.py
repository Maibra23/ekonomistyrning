"""Diagrams for quiz questions, built from each question's own numbers.

A generated question carries a ``visual`` spec (see utils.quiz_generator):

* ``chain``: the formula as boxes and arrows. Before the student answers,
  the boxes the student has to work out show "?"; in the solution they
  show the numbers.
* ``chart``: a small chart of the same numbers, shown with the solution.

The spec is plain lists and dicts so a question stays JSON-serialisable.
Questions without a spec (from the explanation service or the static
bank) simply get no diagram. Like the questions themselves, the diagram
text is Swedish.
"""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import plotly.graph_objects as go

from utils.charts import COLORS, PALETTE, apply_layout
from utils.flows import chain_html

_TONES = {
    "primary": COLORS["primary"],
    "accent": COLORS["primary_light"],
    "neutral": COLORS["neutral"],
    "positive": COLORS["success"],
    "negative": COLORS["danger"],
    "warning": COLORS["warning"],
}


def visual_chain_html(visual: Mapping[str, Any] | None, *, reveal: bool) -> str:
    """The formula chain, with "?" in the unknown boxes unless ``reveal``."""
    rows = (visual or {}).get("chain") or []
    if not rows:
        return ""
    out_rows = []
    for title, tokens in rows:
        out_tokens: list[tuple] = []
        for token in tokens:
            if token[0] == "op":
                out_tokens.append(("op", token[1]))
                continue
            _, label, value, kind, hidden = token
            if hidden and not reveal:
                out_tokens.append(("box", label, "?", "unknown"))
            else:
                out_tokens.append(("box", label, value, kind))
        out_rows.append((title, out_tokens))
    caption = (
        "Frågetecknen är det du räknar ut. Rutorna utan frågetecken är givna."
        if not reveal else ""
    )
    return chain_html(out_rows, caption=caption)


def _waterfall(spec: Mapping[str, Any]) -> go.Figure:
    steps = spec["steps"]
    palette = spec.get("palette", "cost")
    up, down = {
        "cost": (COLORS["primary"], COLORS["success"]),
        "variance": (COLORS["danger"], COLORS["success"]),
        "result": (COLORS["success"], COLORS["danger"]),
    }[palette]
    fig = go.Figure(go.Waterfall(
        orientation="v",
        measure=[s[2] for s in steps],
        x=[s[0] for s in steps],
        y=[s[1] for s in steps],
        connector={"line": {"color": COLORS["neutral_light"]}},
        increasing={"marker": {"color": up}},
        decreasing={"marker": {"color": down}},
        totals={"marker": {"color": COLORS["primary_light"]}},
        hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
    ))
    fig.update_layout(xaxis_tickangle=-20)
    return fig


def _bars(spec: Mapping[str, Any]) -> go.Figure:
    tones = spec.get("tones") or ["primary"] * len(spec["values"])
    fig = go.Figure(go.Bar(
        x=spec["labels"],
        y=spec["values"],
        marker_color=[_TONES.get(tone, COLORS["primary"]) for tone in tones],
        hovertemplate="%{x}: %{y:,.0f}<extra></extra>",
    ))
    return fig


def _stacked(spec: Mapping[str, Any]) -> go.Figure:
    fig = go.Figure()
    for i, (name, values) in enumerate(spec["series"]):
        fig.add_trace(go.Bar(
            name=name, x=spec["labels"], y=values, marker_color=PALETTE[i % len(PALETTE)],
            hovertemplate=f"{name}: %{{y:,.0f}} kr<extra></extra>",
        ))
    fig.update_layout(barmode="stack")
    return fig


def _timeline(spec: Mapping[str, Any]) -> go.Figure:
    years = [f"År {y}" for y in spec["years"]]
    flows = spec["flows"]
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=years, y=flows, name="Kassaflöde",
        marker_color=[COLORS["danger"] if v < 0 else COLORS["primary"] for v in flows],
        hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
    ))
    if spec.get("pv"):
        fig.add_trace(go.Bar(
            x=years, y=spec["pv"], name="Nuvärde",
            marker_color=COLORS["primary_light"],
            hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
        ))
    if spec.get("cumulative"):
        fig.add_trace(go.Scatter(
            x=years, y=spec["cumulative"], name=spec.get("cumulative_label", "Ackumulerat"),
            mode="lines+markers", line={"color": COLORS["warning"], "width": 2},
            hovertemplate="%{x}: %{y:,.0f} kr<extra></extra>",
        ))
    fig.add_hline(y=0, line_color=COLORS["neutral"], line_width=1)
    fig.update_layout(barmode="group")
    return fig


def _breakeven(spec: Mapping[str, Any]) -> go.Figure:
    pris, rorlig, fasta = spec["pris"], spec["rorlig"], spec["fasta"]
    tb = pris - rorlig
    marks = [v for v in (spec.get("volym"), fasta / tb if tb > 0 else None) if v]
    x_max = max(marks or [1.0]) * 1.4
    xs = [0.0, x_max]
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=xs, y=[x * pris for x in xs], name="Intäkt", mode="lines",
        line={"color": COLORS["primary"], "width": 2},
    ))
    fig.add_trace(go.Scatter(
        x=xs, y=[fasta + x * rorlig for x in xs], name="Total kostnad", mode="lines",
        line={"color": COLORS["danger"], "width": 2},
    ))
    if tb > 0:
        be = fasta / tb
        fig.add_trace(go.Scatter(
            x=[be], y=[be * pris], name="Nollpunkt", mode="markers",
            marker={"size": 12, "color": COLORS["warning"]},
            hovertemplate="Nollpunkt: %{x:,.0f} st<extra></extra>",
        ))
    if spec.get("volym"):
        fig.add_vline(
            x=spec["volym"], line_dash="dot", line_color=COLORS["neutral"],
            annotation_text=spec.get("volym_label", "Volym"), annotation_position="top left",
        )
    fig.update_xaxes(title_text="Antal enheter (st)")
    fig.update_yaxes(title_text="Kronor (kr)")
    return fig


_BUILDERS = {
    "waterfall": _waterfall,
    "bars": _bars,
    "stacked": _stacked,
    "timeline": _timeline,
    "breakeven": _breakeven,
}


def visual_chart(visual: Mapping[str, Any] | None) -> go.Figure | None:
    """The solution chart, or None when the question has none."""
    spec = (visual or {}).get("chart")
    if not spec or spec.get("kind") not in _BUILDERS:
        return None
    fig = _BUILDERS[spec["kind"]](spec)
    multi_series = spec["kind"] in ("stacked", "timeline", "breakeven")
    apply_layout(fig, title=spec.get("title"), height=340, legend="top" if multi_series else "none")
    return fig


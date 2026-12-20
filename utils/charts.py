"""Shared Plotly chart styling and rendering.

Centralizes color palette, layout defaults and the Streamlit renderer so
every chart in the app shares the same visual identity and toolbar.
"""
from __future__ import annotations

from typing import Any, Literal

import plotly.graph_objects as go

from utils.ui import (
    CHART_ACCENT,
    CHART_ACCENT_DARK,
    CHART_CATEGORICAL,
    CHART_CATEGORICAL_DARK,
    TOKENS,
    TOKENS_DARK,
)

# Compatibility mapping used by the pages; values come from utils.ui.TOKENS.
# "primary_light" (waterfall totals, the series that carries the answer) is
# the brass accent, so totals stand out from the ink primary.
COLORS = {
    "primary": TOKENS["primary"],
    "primary_light": CHART_ACCENT,
    "accent": CHART_ACCENT,
    "secondary": CHART_CATEGORICAL[1],
    "success": TOKENS["positive"],
    "danger": TOKENS["negative"],
    "warning": TOKENS["caution"],
    "neutral": TOKENS["text_secondary"],
    "neutral_light": TOKENS["border"],
    "background": TOKENS["canvas"],
}

# Categorical series colours (no green or red; those carry financial meaning).
PALETTE = list(CHART_CATEGORICAL)

# Semantic chart colours: outcomes plus a reference grey for zero lines and
# benchmarks.
CHART_SEMANTIC = {
    "positive": TOKENS["positive"],
    "negative": TOKENS["negative"],
    "caution": TOKENS["caution"],
    "reference": TOKENS["reference"],
}

CHART_FONT = "IBM Plex Sans, system-ui, sans-serif"

# Plotly toolbar settings shared by every chart (see show_chart).
CHART_CONFIG: dict[str, Any] = {
    "displaylogo": False,
    "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
    "toImageButtonOptions": {"format": "png", "scale": 2},
}

LegendPosition = Literal["top", "inside", "none"]


def _legend_layout(legend: LegendPosition) -> dict[str, Any]:
    if legend == "none":
        return {"showlegend": False}
    if legend == "inside":
        # Upper-left corner inside the plot, for charts whose series rise to
        # the right (e.g. break-even) and leave that corner empty.
        return {
            "legend": {
                "orientation": "v",
                "yanchor": "top",
                "y": 0.98,
                "xanchor": "left",
                "x": 0.02,
                "bgcolor": "rgba(255, 255, 255, 0.85)",
                "bordercolor": TOKENS["border"],
                "borderwidth": 1,
            },
        }
    # Default: horizontal, left-aligned, directly above the plot area, so it
    # never collides with x-axis titles or rotated tick labels.
    return {
        "legend": {
            "orientation": "h",
            "yanchor": "bottom",
            "y": 1.02,
            "xanchor": "left",
            "x": 0,
            "bgcolor": "rgba(0, 0, 0, 0)",
        },
    }


def _is_dark_theme() -> bool:
    """True when the visitor chose the dark theme; light when unavailable."""
    try:
        from utils.ui import get_theme

        return get_theme() == "dark"
    except Exception:
        return False


def apply_layout(
    fig: go.Figure,
    title: str | None = None,
    height: int = 420,
    legend: LegendPosition = "top",
) -> go.Figure:
    """Apply consistent layout to a Plotly figure.

    Sets font, title, margins, hover, legend, axes, colorway and the
    Swedish number format. ``legend`` is ``"top"`` (horizontal above the
    plot, default), ``"inside"`` (upper-left inside the plot) or ``"none"``.
    """
    dark = _is_dark_theme()
    tk = TOKENS_DARK if dark else TOKENS
    fig.update_layout(
        template="plotly_dark" if dark else "simple_white",
        title={
            "text": title,
            "font": {"size": 15, "color": tk["text_primary"], "family": CHART_FONT},
            "x": 0,
            "xref": "paper",
            "xanchor": "left",
            "y": 1,
            "yref": "container",
            "yanchor": "top",
            "pad": {"t": 10},
        },
        font={"family": CHART_FONT, "size": 13, "color": tk["text_primary"]},
        # With a title the legend sits between title and plot; 64 px leaves
        # room for both. Without a title only the legend needs space.
        margin={"l": 56, "r": 24, "t": 64 if title else 36, "b": 48},
        height=height,
        colorway=list(CHART_CATEGORICAL_DARK if dark else CHART_CATEGORICAL),
        hoverlabel={
            "bgcolor": tk["canvas"],
            "bordercolor": tk["border"],
            "font": {"family": CHART_FONT, "size": 13, "color": tk["text_primary"]},
        },
        plot_bgcolor=tk["canvas"],
        paper_bgcolor=tk["canvas"],
        separators=", ",  # comma decimal, space thousands
        **_legend_layout(legend),
    )
    axis_style: dict[str, Any] = {
        "showgrid": True,
        "gridcolor": tk["grid"],
        "zeroline": True,
        "zerolinecolor": tk["reference"],
        "linecolor": tk["border"],
        "automargin": True,
        "tickfont": {"color": tk["text_secondary"]},
        "tickcolor": tk["border"],
    }
    fig.update_xaxes(**axis_style)
    fig.update_yaxes(**axis_style)
    # A secondary y-axis drawn on top of the first would add a second,
    # misaligned grid; keep only the primary grid.
    fig.for_each_yaxis(lambda ax: ax.update(showgrid=False) if ax.overlaying else None)
    return fig


def accent_color() -> str:
    """CHART_ACCENT for the theme on screen (totals, the answer series)."""
    return CHART_ACCENT_DARK if _is_dark_theme() else CHART_ACCENT


def show_chart(fig: go.Figure, *, key: str | None = None, summary: str | None = None) -> None:
    """Render a Plotly figure full-width with the shared toolbar config.

    The figure title is drawn as HTML above the chart instead of inside it:
    Plotly never wraps titles or legends, so in a narrow chart a two-row
    legend rose into the title and long titles were cut. As HTML the title
    wraps, and the legend gets the top margin to itself (Plotly expands the
    margin for a legend outside the plot area).

    Screen readers get a text summary before the chart: ``summary`` when
    given, else "Diagram" and the title.
    """
    import html

    import streamlit as st  # local import keeps the module usable without Streamlit

    from utils.i18n import t

    title = fig.layout.title.text
    spoken = summary or (t("Diagram: {0}", title) if title else t("Diagram"))
    head = f'<p class="eks-sr-only">{html.escape(str(spoken))}</p>'
    if title:
        head += f'<div class="eks-chart-title" aria-hidden="true">{html.escape(str(title))}</div>'
        fig.update_layout(title_text=None, margin_t=36)
    st.html(head)
    st.plotly_chart(fig, width="stretch", config=dict(CHART_CONFIG), key=key)


def color_by_sign(value: float, favorable_when_negative: bool = False) -> str:
    """Return success or danger color based on sign of value."""
    if value == 0:
        return COLORS["neutral"]
    is_positive = value > 0
    if favorable_when_negative:
        return COLORS["success"] if not is_positive else COLORS["danger"]
    return COLORS["success"] if is_positive else COLORS["danger"]

"""Design system for Ekonomistyrning Sandbox.

All CSS is injected via inject_css(). All component functions return HTML
strings rendered with st.html(). Call inject_css() and render_sidebar()
immediately after st.set_page_config() on every page.

CSS classes use the 'eks-' prefix. GLOBAL_CSS uses % string interpolation
against TOKENS (plus the font stacks), so literal % in CSS must be written
as %%.
"""
from __future__ import annotations

import html
import re

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from utils.i18n import get_lang, sync_lang_param, t

# ---------------------------------------------------------------------------
# App metadata (single source of truth)
#
# Version, last-updated date and the displayed LLM model name all live here so
# the hero, sidebar and footer can never drift out of sync.
# ---------------------------------------------------------------------------

APP_VERSION = "0.3.0"
APP_UPDATED = "2026-11-24"


# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------

# Single source of truth for colours. Every other colour constant in the app
# (ui.COLORS, charts.COLORS, charts.PALETTE) is derived from these values.
# Text tokens hold at least 4.5:1 against white (WCAG AA), and text_secondary
# also against surface_muted; tests/test_design_tokens.py enforces this.
TOKENS: dict[str, str] = {
    "primary": "#1E40AF",
    "primary_hover": "#1E3A8A",
    "primary_subtle": "#EEF2FF",
    "canvas": "#FFFFFF",
    "surface_muted": "#F7F8FA",
    "surface_input": "#F2F4F7",
    "border": "#E4E7EC",
    "border_strong": "#D0D5DD",
    "text_primary": "#101828",
    "text_secondary": "#475467",
    "text_tertiary": "#667085",
    "positive": "#067647",
    "positive_subtle": "#ECFDF3",
    "negative": "#B42318",
    "negative_subtle": "#FEF3F2",
    "caution": "#B54708",
    "caution_subtle": "#FFFAEB",
    "focus_ring": "#2E5BFF",
    "reference": "#98A2B3",
    "grid": "#F2F4F7",
}

# Dark variants of TOKENS (same keys). Text tokens hold at least 4.5:1 against
# canvas and surface_muted; tests/test_design_tokens.py enforces this.
TOKENS_DARK: dict[str, str] = {
    "primary": "#8DA2FB",
    "primary_hover": "#B4C0FD",
    "primary_subtle": "#1E2A52",
    "canvas": "#0E1117",
    "surface_muted": "#161B26",
    "surface_input": "#1D2433",
    "border": "#2F3747",
    "border_strong": "#475066",
    "text_primary": "#F2F4F7",
    "text_secondary": "#B0B8C8",
    "text_tertiary": "#98A2B3",
    "positive": "#4ADE80",
    "positive_subtle": "#0F2A1C",
    "negative": "#F97066",
    "negative_subtle": "#331614",
    "caution": "#FDB022",
    "caution_subtle": "#33240A",
    "focus_ring": "#84A0FF",
    "reference": "#667085",
    "grid": "#1D2433",
}

# Categorical chart series with no financial meaning. Deliberately contains
# no green or red, so those stay reserved for favourable/unfavourable values.
CHART_CATEGORICAL: list[str] = [
    "#1E40AF",  # navy
    "#DC6803",  # orange
    "#6941C6",  # violet
    "#0086C9",  # sky
    "#475467",  # slate
    "#C11574",  # magenta
]

SPACE: tuple[int, ...] = (4, 8, 12, 16, 24, 32, 48)
RADIUS = 6
FONT_UI = "Inter, system-ui, sans-serif"
FONT_MONO = '"IBM Plex Mono", ui-monospace, monospace'

# Compatibility mapping for existing callers. Keys are the legacy names;
# values come from TOKENS.
COLORS: dict[str, str] = {
    "primary": TOKENS["primary"],
    "primary_mid": TOKENS["primary_hover"],
    "primary_light": TOKENS["focus_ring"],
    "sidebar_bg": TOKENS["primary_hover"],
    "success": TOKENS["positive"],
    "danger": TOKENS["negative"],
    "warning": TOKENS["caution"],
    "bg": TOKENS["surface_input"],
    "card_bg": TOKENS["canvas"],
    "text_primary": TOKENS["text_primary"],
    "text_secondary": TOKENS["text_secondary"],
    "text_tertiary": TOKENS["text_tertiary"],
    "border": TOKENS["border"],
    "grid": TOKENS["grid"],
    "neutral": TOKENS["text_secondary"],
}

# ---------------------------------------------------------------------------
# Shared help / tooltip texts
#
# Kept here as single sources of truth so the same explanation appears
# identically on every page that reuses the concept.
# ---------------------------------------------------------------------------

# Shown as the "?" tooltip next to every "Svårighetsgrad" selectbox that
# drives the AI scenario generator (Kalkyl, Investering, Budget,
# Standardkostnadsanalys). Explains that the scale is shared across modules.
SCENARIO_DIFFICULTY_HELP: str = (
    "Styr hur avancerat det genererade exempelföretaget blir. "
    "Lätt ger rena, runda tal som är lätta att följa, Medel liknar ett "
    "vanligt företag och Svår lägger till mer realistiska siffror och fler "
    "komplicerande faktorer. Samma skala används i alla moduler – välj en "
    "lägre nivå när du lär dig en metod och en högre när du vill öva."
)

# Explains the difference between the three forward-looking budgets built on
# the Budget page and the realized resultaträkning / balansräkning. Rendered
# as a hover tooltip via info_tooltip() under the budget pipeline.
BUDGET_VS_RAKNING_HELP: str = (
    "Budget = en plan för framtiden. Resultatbudgeten visar planerat "
    "resultat, likviditetsbudgeten planerade in- och utbetalningar och "
    "balansbudgeten företagets planerade ställning vid årets slut. "
    "Resultaträkning och balansräkning är samma uppställningar i bokslutet "
    "men visar vad som faktiskt hände. Här bygger du budgetarna – utfallet "
    "följs sedan upp i Standardkostnadsanalys."
)

# ---------------------------------------------------------------------------
# Global CSS
# ---------------------------------------------------------------------------

# Values interpolated into GLOBAL_CSS: every token plus the font stacks.
_FONT_VARS: dict[str, str] = {"font_ui": FONT_UI, "font_mono": FONT_MONO}
_CSS_VARS: dict[str, str] = {**TOKENS, **_FONT_VARS}
_CSS_VARS_DARK: dict[str, str] = {**TOKENS_DARK, **_FONT_VARS}

# Selectors target the data-testid attributes of Streamlit 1.67;
# tests/test_design_tokens.py keeps them on an explicit allow-list.
_GLOBAL_CSS_TEMPLATE: str = (
    """
/* === Fonts ===
   Inter and IBM Plex Mono are self-hosted (static/fonts/) and registered
   for the whole document by theme.fontFaces in .streamlit/config.toml, so
   the custom eks- HTML below uses them without its own @font-face rules. */

/* === Chrome === */
#MainMenu {visibility: hidden;}
footer {visibility: hidden;}
header[data-testid="stHeader"] {display: none;}
div[data-testid="stDecoration"] {display: none;}
div[data-testid="stToolbar"] {display: none;}
/* Guard: the custom sidebar replaces Streamlit's automatic page nav. */
div[data-testid="stSidebarNav"] {display: none !important;}
section[data-testid="stSidebar"] > div > div > div > ul {display: none !important;}
section[data-testid="stSidebar"] nav {display: none !important;}

/* === Layout ===
   Streamlit adds the header height to theme.paddingTop. The header is
   hidden on desktop, so the top padding is set to 32px there; on mobile the
   header is visible and the theme value applies. */
div[data-testid="stMainBlockContainer"] {
    max-width: 1400px;
    padding-left: 40px;
    padding-right: 40px;
}
@media (min-width: 768px) {
    div[data-testid="stMainBlockContainer"] {
        padding-top: 32px;
    }
}

/* === Sidebar ===
   Colours come from [theme.sidebar] in config.toml. */
/* Lock sidebar open on desktop only: hide every Streamlit collapse handle
   so the student cannot accidentally hide the navigation. On narrow
   screens (< 768px) the lock is released so the sidebar can be closed and
   does not permanently cover the content. */
@media (min-width: 768px) {
    section[data-testid="stSidebar"] {
        min-width: 260px !important;
        width: 260px !important;
        transform: translateX(0) !important;
        visibility: visible !important;
        display: block !important;
    }
    div[data-testid="stSidebarCollapseButton"],
    button[data-testid="stSidebarCollapseButton"],
    button[data-testid="stSidebarCollapsedControl"],
    div[data-testid="collapsedControl"],
    button[kind="header"] {
        display: none !important;
        visibility: hidden !important;
        pointer-events: none !important;
    }
}
/* On mobile the header must stay visible: it hosts the sidebar
   expand/collapse control, which is the only way to reach navigation
   once the sidebar is closed. */
@media (max-width: 767.98px) {
    header[data-testid="stHeader"] {
        display: block !important;
    }
    /* The expand button lives inside the toolbar; show the toolbar but
       keep its other actions hidden. */
    div[data-testid="stToolbar"] {
        display: flex !important;
    }
    div[data-testid="stToolbarActions"],
    div[data-testid="stAppDeployButton"] {
        display: none !important;
    }
    div[data-testid="stMainBlockContainer"] {
        padding-left: 16px;
        padding-right: 16px;
    }
}
.eks-sidebar-brand {
    padding: 12px 8px 12px 8px;
    border-bottom: 1px solid %(border)s;
}
.eks-brand-bar {
    width: 24px;
    height: 3px;
    background: %(primary)s;
    margin-bottom: 8px;
}
.eks-brand-title {
    font-family: %(font_ui)s;
    font-size: 15px;
    font-weight: 700;
    color: %(text_primary)s;
    display: block;
}
.eks-brand-sub {
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(text_secondary)s;
    display: block;
}
.eks-sidebar-section-label {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: %(text_tertiary)s;
    padding: 8px 8px 0 8px;
    display: block;
}
.eks-sidebar-divider {
    border-top: 1px solid %(border)s;
    margin: 4px 0;
}
/* Grouped navigation. Each group is a keyed container (.st-key-eks_nav_*);
   the current page sits inside .st-key-eks_nav_active. */
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a {
    min-height: 36px;
    margin: 0;
}
.st-key-eks_nav_active div[data-testid="stPageLink"] a,
.st-key-eks_nav_active div[data-testid="stPageLink"] a:hover {
    background-color: %(primary_subtle)s;
}
.st-key-eks_nav_active div[data-testid="stPageLink"] a * {
    color: %(primary)s;
}
.eks-company {
    padding: 8px 16px 4px 16px;
    font-family: %(font_ui)s;
}
.eks-company-name {
    font-size: 13px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-company-meta {
    font-size: 12px;
    color: %(text_tertiary)s;
    margin-top: 2px;
}
.eks-company-desc {
    font-size: 12px;
    line-height: 1.4;
    color: %(text_secondary)s;
    margin-top: 6px;
    display: -webkit-box;
    -webkit-line-clamp: 3;
    -webkit-box-orient: vertical;
    overflow: hidden;
}
.eks-meter {
    padding: 0 16px 4px 16px;
    font-family: %(font_ui)s;
    font-size: 12px;
    font-variant-numeric: tabular-nums;
    color: %(text_secondary)s;
}

/* === Components === */

/* --- Hero block --- */
.eks-hero {
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-top: 4px solid %(primary)s;
    border-radius: 4px;
    padding: 32px 36px;
    margin-bottom: 16px;
}
.eks-eyebrow {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 1.5px;
    color: %(focus_ring)s;
    margin-bottom: 8px;
}
.eks-hero .eks-eyebrow {
    color: %(focus_ring)s;
    letter-spacing: 2px;
}
.eks-hero h1 {
    font-family: %(font_ui)s;
    font-size: clamp(24px, 2.6vw, 32px);
    font-weight: 700;
    color: %(text_primary)s;
    margin: 8px 0 12px 0;
}
.eks-lead {
    font-family: %(font_ui)s;
    font-size: 16px;
    font-weight: 400;
    color: %(text_secondary)s;
    max-width: 720px;
    line-height: 1.6;
}

/* --- Page title (inner pages) --- */
.eks-page-title {
    margin-bottom: 24px;
}
.eks-page-title .eks-eyebrow {
    color: %(focus_ring)s;
    margin-bottom: 4px;
}
.eks-page-title h1 {
    font-family: %(font_ui)s;
    font-size: 26px;
    font-weight: 700;
    color: %(text_primary)s;
    margin: 0 0 4px 0;
}
.eks-subtitle {
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
}

/* --- KPI card ---
   Values never wrap inside a number: the card is a size container and the
   value scales with its width; anything still too long is clipped with an
   ellipsis and shown in full in the card's title tooltip. */
.eks-kpi {
    container-type: inline-size;
    min-width: 0;
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-radius: 4px;
    padding: 18px 20px;
    position: relative;
    border-left: 3px solid %(border)s;
}
.eks-kpi--hero { padding: 20px; }
.eks-kpi--sm   { padding: 14px 16px; }
/* The left border carries colour only when a tone is set; the status
   pill (or the delta arrow) carries the same meaning in text. */
.eks-kpi.tone-positive { border-left-color: %(positive)s; }
.eks-kpi.tone-negative { border-left-color: %(negative)s; }
.eks-kpi.tone-caution  { border-left-color: %(caution)s; }
.eks-kpi-label {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: %(text_secondary)s;
    margin-bottom: 6px;
    /* A single long word (TILLVERKNINGSKOSTNAD) hyphenates instead of
       touching the card edge in narrow columns. */
    overflow-wrap: break-word;
    hyphens: auto;
}
.eks-chart-title {
    font-family: %(font_ui)s;
    font-size: 15px;
    font-weight: 600;
    color: %(text_primary)s;
    margin: 4px 0 -8px;
    line-height: 1.35;
}
.eks-kpi-value {
    font-family: %(font_ui)s;
    font-size: 22px;
    font-weight: 700;
    color: %(text_primary)s;
    line-height: 1.2;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
.eks-kpi--hero .eks-kpi-value { font-size: 28px; }
.eks-kpi--sm .eks-kpi-value   { font-size: 18px; font-weight: 600; }
@container (min-width: 220px) {
    .eks-kpi--hero .eks-kpi-value { font-size: clamp(20px, 11cqi, 28px); }
}
/* Narrow cards (four KPIs in a results column) scale down further. */
@container (max-width: 219.98px) {
    .eks-kpi-value { font-size: clamp(13px, 12cqi, 22px); }
    .eks-kpi--hero .eks-kpi-value { font-size: clamp(16px, 13cqi, 28px); }
    .eks-kpi--sm .eks-kpi-value { font-size: clamp(12px, 10cqi, 18px); }
}
/* The unit holds its own leading NBSP and sits inside the nowrap value,
   so it can never wrap away from the number. */
.eks-kpi-unit {
    font-size: max(0.6em, 11.5px);
    font-weight: 500;
    color: %(text_secondary)s;
}
.eks-kpi-status { margin-top: 8px; }

/* --- Status pill: glyph + word, never colour alone --- */
.eks-pill {
    display: inline-flex;
    align-items: center;
    gap: 4px;
    padding: 2px 8px;
    border-radius: 999px;
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    line-height: 1.4;
    white-space: nowrap;
    background: %(surface_input)s;
    color: %(text_secondary)s;
}
.eks-pill--positive { background: %(positive_subtle)s; color: %(positive)s; }
.eks-pill--negative { background: %(negative_subtle)s; color: %(negative)s; }
.eks-pill--caution  { background: %(caution_subtle)s; color: %(caution)s; }
.eks-kpi-delta {
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    margin-top: 6px;
}
.eks-kpi-delta.delta-up   { color: %(positive)s; }
.eks-kpi-delta.delta-down { color: %(negative)s; }
.eks-kpi-delta.delta-flat { color: %(text_tertiary)s; }

/* --- Investering components: KPI grid ---
   Wraps to the next line instead of squeezing cards below 180 px; cards in
   a row share one height. */
.eks-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    gap: 12px;
}

/* --- Investering components: probability meter --- */
.eks-meter {
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-radius: 4px;
    padding: 18px 20px;
    margin: 8px 0 16px;
}
.eks-meter-head {
    display: flex;
    align-items: baseline;
    flex-wrap: wrap;
    gap: 4px 12px;
}
.eks-meter-value {
    font-family: %(font_ui)s;
    font-size: 40px;
    font-weight: 700;
    line-height: 1.1;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    color: %(text_primary)s;
}
.eks-meter-track {
    height: 8px;
    border-radius: 999px;
    background: %(surface_input)s;
    overflow: hidden;
    margin: 12px 0 8px;
}
.eks-meter-fill { height: 100%%; border-radius: 999px; }
.eks-meter--positive .eks-meter-fill { background: %(positive)s; }
.eks-meter--caution .eks-meter-fill  { background: %(caution)s; }
.eks-meter--negative .eks-meter-fill { background: %(negative)s; }
.eks-meter-label {
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_secondary)s;
}

/* --- Investering components: base-values bar --- */
.eks-base-values {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 24px;
    margin: 0;
}
.eks-base-values > div { min-width: 0; }
.eks-base-values dt {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: %(text_tertiary)s;
}
.eks-base-values dd {
    margin: 0;
    font-family: %(font_ui)s;
    font-size: 15px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    color: %(text_primary)s;
}

/* --- Stat strip (quiet inline row) --- */
.eks-stat-strip {
    display: flex;
    flex-wrap: wrap;
    gap: 8px 40px;
    margin: 0 0 24px 0;
    padding: 0 4px;
}
.eks-stat-cell {
    min-width: 0;
}
.eks-stat-value {
    font-family: %(font_ui)s;
    font-size: 18px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: %(text_primary)s;
    display: inline;
    margin-right: 8px;
}
.eks-stat-label {
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 400;
    color: %(text_tertiary)s;
    display: inline;
}

/* --- Pipeline steps --- */
.eks-pipeline {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0;
    margin: 24px 0;
    flex-wrap: wrap;
}
.eks-pipeline-step {
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-radius: 4px;
    min-width: 140px;
    padding: 14px 20px;
    text-align: center;
}
.eks-step-num {
    font-family: %(font_mono)s;
    font-size: 11px;
    color: %(focus_ring)s;
    display: block;
    margin-bottom: 4px;
}
.eks-step-label {
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-pipeline-arrow {
    font-size: 18px;
    color: %(focus_ring)s;
    padding: 0 8px;
}

/* --- Status stepper (Budget): labels with a computed status, not buttons --- */
/* "div ol" outranks Streamlit's own ".container ol" list indent. */
div ol.eks-stepper {
    list-style: none;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 8px;
    margin: 8px 0 20px 0;
    padding: 0;
}
/* Element + class beats the generic list styles of the page. */
ol.eks-stepper > li.eks-stepper-item {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    min-width: 0;
    margin: 0;
    padding: 12px 14px;
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-top: 3px solid %(border)s;
    border-radius: 4px;
}
.eks-stepper-item.tone-positive { border-top-color: %(positive)s; }
.eks-stepper-item.tone-negative { border-top-color: %(negative)s; }
.eks-stepper-item.tone-caution  { border-top-color: %(caution)s; }
.eks-stepper-num {
    flex: 0 0 auto;
    width: 22px;
    height: 22px;
    border-radius: 999px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 700;
    color: %(primary)s;
    background: %(primary_subtle)s;
}
.eks-stepper-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.eks-stepper-title {
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-stepper-status {
    font-family: %(font_ui)s;
    font-size: 12.5px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    color: %(text_secondary)s;
}
.eks-stepper-item.tone-positive .eks-stepper-status { color: %(positive)s; }
.eks-stepper-item.tone-negative .eks-stepper-status { color: %(negative)s; }
.eks-stepper-item.tone-caution  .eks-stepper-status { color: %(caution)s; }
.eks-stepper-glyph { margin-right: 4px; }

/* --- In-page section heading --- */
.eks-section-heading {
    margin: 20px 0 8px 0;
}
.eks-section-heading h2 {
    font-family: %(font_ui)s;
    font-size: 20px;
    font-weight: 700;
    color: %(text_primary)s;
    margin: 2px 0 0 0;
}

/* --- Landing: module cards and numbered steps --- */
.eks-card-role {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    letter-spacing: 1.5px;
    text-transform: uppercase;
    color: %(focus_ring)s;
    display: block;
    margin-bottom: 6px;
}
.eks-card-title {
    font-family: %(font_ui)s;
    font-size: 14px;
    font-weight: 700;
    color: %(text_primary)s;
    margin: 0 0 6px 0;
    line-height: 1.25;
    overflow-wrap: break-word;
    hyphens: manual;
}
.eks-card-desc {
    font-family: %(font_ui)s;
    font-size: 13px;
    line-height: 1.5;
    color: %(text_secondary)s;
    margin: 8px 0 0 0;
    overflow-wrap: break-word;
}
/* Module cards: a wrapping row of equal-height cards, at least 170 px wide. */
.st-key-eks_module_cards { align-items: stretch !important; }
.st-key-eks_module_cards > div { flex: 1 1 170px !important; min-width: 0; }
.eks-steps {
    font-family: %(font_ui)s;
    font-size: 15px;
    color: %(text_primary)s;
    margin: 4px 0 20px 0;
    padding-left: 24px;
    line-height: 1.7;
}
.eks-steps li::marker { font-weight: 600; color: %(focus_ring)s; }

/* --- Inline info tooltip (hover badge) --- */
.eks-tip {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin: 0 0 20px 0;
    font-family: %(font_ui)s;
    font-size: 12.5px;
    font-weight: 600;
    color: %(text_secondary)s;
    cursor: help;
}
.eks-tip-badge {
    font-family: %(font_mono)s;
    font-size: 11.5px;
    font-weight: 700;
    color: %(primary)s;
    background: %(surface_input)s;
    border: 1px solid %(border)s;
    border-radius: 999px;
    width: 18px;
    height: 18px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex: 0 0 auto;
}
.eks-tip-text {
    visibility: hidden;
    opacity: 0;
    position: absolute;
    top: calc(100%% + 8px);
    left: 0;
    z-index: 60;
    width: 360px;
    max-width: 80vw;
    background: %(text_primary)s;
    color: #FFFFFF;
    font-size: 12.5px;
    font-weight: 400;
    line-height: 1.6;
    padding: 12px 15px;
    border-radius: 6px;
    box-shadow: 0 8px 24px rgba(16,24,40,0.12);
    transition: opacity 0.15s ease;
    pointer-events: none;
}
.eks-tip:hover .eks-tip-text,
.eks-tip:focus-within .eks-tip-text {
    visibility: visible;
    opacity: 1;
}

/* --- Summary callout --- */
.eks-summary {
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
    background: %(surface_input)s;
    border-left: 3px solid %(focus_ring)s;
    padding: 14px 20px;
    margin-bottom: 24px;
    border-radius: 0 4px 4px 0;
    line-height: 1.6;
}

/* --- Footer --- */
.eks-footer {
    text-align: center;
    padding: 20px 0 8px 0;
    margin-top: 32px;
    border-top: 1px solid %(border)s;
}
.eks-footer-label {
    font-family: %(font_ui)s;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: %(text_tertiary)s;
}
.eks-footer-version {
    font-family: %(font_mono)s;
    font-size: 11.5px;
    color: %(text_tertiary)s;
    background: %(surface_input)s;
    padding: 2px 8px;
    border-radius: 3px;
    margin-left: 8px;
}

/* --- Explanation status messages --- */
.eks-offline-badge {
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 600;
    color: %(caution)s;
    background: %(caution_subtle)s;
    border: 1px solid %(caution)s;
    padding: 4px 12px;
    border-radius: 4px;
    display: inline-block;
    margin-bottom: 8px;
}
.eks-grounding-warn {
    font-family: %(font_ui)s;
    font-size: 13px;
    line-height: 1.5;
    color: %(caution)s;
    background: %(caution_subtle)s;
    border: 1px solid %(caution)s;
    border-left-width: 4px;
    padding: 6px 12px;
    border-radius: 6px;
    display: inline-block;
    margin-top: 8px;
}

/* --- Company card (page_blocks.render_scenario_info) --- */
.eks-company-card {
    font-family: %(font_ui)s;
    border-top: 1px solid %(border)s;
    padding-top: 12px;
}
.eks-company-name {
    font-size: 14px;
    font-weight: 600;
    color: %(text_primary)s;
    margin-bottom: 2px;
}
.eks-company-desc {
    font-size: 13px;
    line-height: 1.5;
    color: %(text_secondary)s;
}
.eks-company-eyebrow {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: %(text_secondary)s;
    margin-bottom: 2px;
}
.eks-company-facts {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 10px 20px;
    margin: 10px 0 0;
}
.eks-company-facts div { min-width: 0; }
.eks-company-facts dt {
    font-size: 11px;
    font-weight: 600;
    color: %(text_secondary)s;
    margin: 0;
}
.eks-company-facts dd {
    font-size: 13px;
    line-height: 1.45;
    color: %(text_primary)s;
    margin: 2px 0 0;
    overflow-wrap: anywhere;
}
/* --- Table with in-cell bars (utils.tables.bar_table_html) --- */
.eks-bartable .tone-positive { color: %(positive)s; }
.eks-bartable .tone-negative { color: %(negative)s; }
.eks-bartable-barcol { width: 28%%; min-width: 96px; }
.eks-bartable-bar {
    display: block;
    height: 7px;
    border-radius: 2px;
    margin: 2px 0;
}
.eks-bartable-ib { background: %(border_strong)s; }
.eks-bartable-ub { background: %(primary)s; }

/* --- Formula chain (utils.flows.chain_html) --- */
.eks-chain {
    font-family: %(font_ui)s;
    margin: 4px 0 16px;
}
.eks-chain-row { margin-bottom: 12px; }
.eks-chain-title {
    font-size: 12px;
    font-weight: 600;
    color: %(text_secondary)s;
    margin-bottom: 6px;
}
.eks-chain-items {
    display: flex;
    flex-wrap: wrap;
    align-items: stretch;
    gap: 6px;
}
.eks-chain-box {
    display: flex;
    flex-direction: column;
    justify-content: center;
    min-width: 0;
    max-width: 100%%;
    padding: 6px 10px;
    border: 1px solid %(border)s;
    border-left: 3px solid %(border_strong)s;
    border-radius: 4px;
    background: %(canvas)s;
}
.eks-chain-step { border-left-color: %(caution)s; }
.eks-chain-unknown {
    border-style: dashed;
    border-left: 3px dashed %(primary)s;
}
.eks-chain-unknown .eks-chain-value { color: %(primary)s; }
.eks-chain-total {
    border-left-color: %(primary)s;
    background: %(primary_subtle)s;
}
.eks-chain-negative {
    border-left-color: %(negative)s;
    background: %(negative_subtle)s;
}
.eks-chain-label {
    font-size: 11px;
    line-height: 1.3;
    color: %(text_secondary)s;
    overflow-wrap: anywhere;
}
.eks-chain-value {
    font-size: 14px;
    font-weight: 600;
    font-variant-numeric: tabular-nums;
    color: %(text_primary)s;
    white-space: nowrap;
}
.eks-chain-op {
    align-self: center;
    font-size: 16px;
    font-weight: 600;
    color: %(text_secondary)s;
    padding: 0 2px;
}
.eks-chain-caption {
    font-size: 12px;
    color: %(text_secondary)s;
}
.eks-company-project {
    font-size: 13px;
    line-height: 1.5;
    color: %(text_secondary)s;
    margin-top: 10px;
}

/* --- Statement table (utils.tables.statement_table) --- */
.eks-statement-wrap {
    width: 100%%;
    overflow-x: auto;
    margin: 0 0 16px;
}
.eks-statement {
    width: 100%%;
    border-collapse: collapse;
    font-family: %(font_ui)s;
    font-size: 14px;
    font-variant-numeric: tabular-nums;
    color: %(text_primary)s;
}
.eks-statement caption {
    caption-side: top;
    text-align: left;
    font-size: 12px;
    font-weight: 600;
    color: %(text_secondary)s;
    padding: 0 0 8px;
}
.eks-statement th,
.eks-statement td {
    padding: 6px 12px;
    line-height: 1.4;
    text-align: left;
    font-weight: 400;
    border-bottom: 1px solid %(border)s;
}
.eks-statement thead th {
    background: %(surface_muted)s;
    font-size: 12px;
    font-weight: 600;
    color: %(text_secondary)s;
    border-bottom: 1px solid %(border_strong)s;
}
.eks-statement .eks-num {
    text-align: right;
    white-space: nowrap;
}
.eks-statement tbody th {
    padding-left: calc(12px + var(--eks-indent, 0) * 16px);
}
.eks-statement-subtotal th,
.eks-statement-subtotal td {
    font-weight: 600;
    border-top: 1px solid %(border_strong)s;
}
.eks-statement-total th,
.eks-statement-total td {
    font-weight: 700;
    border-top: 3px double %(text_primary)s;
}
.eks-statement-section th {
    padding-top: 16px;
    font-size: 11.5px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.06em;
    color: %(text_tertiary)s;
}
/* Budget step 1 cost fields: two per row, one per row when narrow. */
.st-key-eks_bud_costs > div { flex: 1 1 130px !important; min-width: 0; }
@media (max-width: 639.98px) {
    .eks-statement { min-width: 480px; }
    /* Page header: stack the title and the share action on phones, as the
       former column split did, instead of squeezing the title. */
    .st-key-eks_page_header { flex-direction: column; }
}

/* === Kunskapstest (quiz card) === */
.eks-quiz-card {
    background: %(canvas)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 24px;
    margin: 16px 0;
    box-shadow: 0 1px 2px rgba(16,24,40,0.04);
}
.eks-quiz-badges {
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    margin-bottom: 16px;
}
.eks-quiz-badge {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 0.04em;
    color: %(primary)s;
    background: %(primary_subtle)s;
    border: 1px solid %(primary)s33;
    padding: 4px 12px;
    border-radius: 999px;
    text-transform: uppercase;
}
.eks-quiz-badge.diff-latt  { color: %(positive)s; background: %(positive_subtle)s; border-color: %(positive)s33; }
.eks-quiz-badge.diff-medel { color: %(caution)s;  background: %(caution_subtle)s;  border-color: %(caution)s33; }
.eks-quiz-badge.diff-svar  { color: %(negative)s; background: %(negative_subtle)s; border-color: %(negative)s33; }
.eks-quiz-scenario {
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_secondary)s;
    background: %(surface_muted)s;
    border-left: 3px solid %(primary)s;
    padding: 12px 16px;
    border-radius: 0 4px 4px 0;
    margin-bottom: 16px;
    line-height: 1.55;
}
.eks-quiz-question {
    font-family: %(font_ui)s;
    font-size: 17px;
    font-weight: 600;
    color: %(text_primary)s;
    line-height: 1.45;
    margin-bottom: 16px;
}
.eks-quiz-given {
    background: %(surface_input)s;
    border-radius: 4px;
    padding: 12px 16px;
    margin-bottom: 16px;
}
.eks-quiz-given-title {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.06em;
    text-transform: uppercase;
    color: %(text_tertiary)s;
    margin-bottom: 8px;
}
.eks-quiz-given ul {
    margin: 0;
    padding-left: 18px;
    font-family: %(font_ui)s;
    font-variant-numeric: tabular-nums;
    font-size: 13px;
    color: %(text_primary)s;
}
.eks-quiz-given li { margin: 2px 0; }
.eks-quiz-chip {
    display: inline-block;
    font-family: %(font_ui)s;
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    color: %(text_tertiary)s;
    background: %(surface_input)s;
    border: 1px solid %(border)s;
    padding: 2px 8px;
    border-radius: 999px;
}

/* === Accessibility === */
.eks-tip:focus-visible,
div[data-testid="stPageLink"] a:focus-visible,
[class^="eks-"][tabindex]:focus-visible,
[class*=" eks-"][tabindex]:focus-visible,
a[class^="eks-"]:focus-visible,
button[class^="eks-"]:focus-visible {
    outline: 2px solid %(focus_ring)s;
    outline-offset: 2px;
    border-radius: 3px;
}
@media (prefers-reduced-motion: reduce) {
    .eks-tip-text { transition: none; }
    * { scroll-behavior: auto !important; }
}
"""
    )

GLOBAL_CSS_LIGHT: str = _GLOBAL_CSS_TEMPLATE % _CSS_VARS
# Dark mode: the same rules with dark token values. inject_css adds them
# when the visitor has chosen the dark theme in the sidebar, whatever the OS
# prefers.
GLOBAL_CSS_DARK: str = _GLOBAL_CSS_TEMPLATE % _CSS_VARS_DARK
GLOBAL_CSS: str = GLOBAL_CSS_LIGHT

# Sidebar theme switch. Light is the default for every visitor. The choice
# is kept in session state and, for dark, in the URL (?tema=morkt) so it
# survives a reload and a shared link, like the language choice.
THEME_KEY = "eks_theme"
THEME_CHOICE_KEY = "eks_theme_choice"
THEME_PARAM = "tema"
THEME_PARAM_DARK = "morkt"
THEMES = ("light", "dark")
DEFAULT_THEME = "light"

# Hides Streamlit's main menu while the theme switch script uses it.
_THEME_SWITCH_CSS = (
    'html.eks-theme-switching [data-testid="stMainMenuPopover"] '
    "{visibility: hidden !important;}"
)

# ---------------------------------------------------------------------------
# Core injection
# ---------------------------------------------------------------------------


def get_theme() -> str:
    """The theme the visitor chose: session, then URL, else light.

    The choice lives in its own session key (THEME_CHOICE_KEY) because
    Streamlit drops a widget's state when the visitor moves to another page.
    """
    chosen = st.session_state.get(THEME_CHOICE_KEY)
    if chosen in THEMES:
        return chosen
    try:
        from_url = st.query_params.get(THEME_PARAM)
    except Exception:
        from_url = None
    return "dark" if from_url == THEME_PARAM_DARK else DEFAULT_THEME


def sync_theme_param() -> None:
    """Mirror the theme choice to the URL (only dark needs a param)."""
    try:
        if get_theme() == "dark":
            if st.query_params.get(THEME_PARAM) != THEME_PARAM_DARK:
                st.query_params[THEME_PARAM] = THEME_PARAM_DARK
        elif THEME_PARAM in st.query_params:
            del st.query_params[THEME_PARAM]
    except (AttributeError, RuntimeError, KeyError):
        return


def inject_css() -> None:
    """Inject global CSS. Call immediately after st.set_page_config()."""
    css = GLOBAL_CSS_LIGHT + "\n" + _THEME_SWITCH_CSS
    if get_theme() == "dark":
        css += "\n" + GLOBAL_CSS_DARK
    st.html(f"<style>{css}</style>")


def apply_theme_choice() -> None:
    """Make Streamlit's own theme match the choice in the sidebar.

    Streamlit has no API to set the theme from Python. Its main menu has
    Light and Dark items that switch the theme instantly, without a reload,
    and remember it in the browser. The menu is hidden in this app, so the
    script opens it out of sight, clicks the chosen item and closes it. It
    acts only when the page shows the other theme, judged by the app
    background, which only Streamlit's theme sets. The app's own CSS and
    the charts follow the choice directly in Python (inject_css,
    utils.charts), so they are right on the same run.
    """
    item = "Dark" if get_theme() == "dark" else "Light"
    st.html(
        "<script>"
        "(function () {"
        f"  var item = '{item}';"
        "  var app = document.querySelector('[data-testid=stApp]');"
        "  if (!app) return;"
        "  var rgb = (getComputedStyle(app).backgroundColor.match(/[0-9]+/g) || [255, 255, 255]);"
        "  var dark = 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2] < 128;"
        "  if (dark === (item === 'Dark')) return;"
        "  var menu = document.querySelector('[data-testid=stMainMenuButton]');"
        "  if (!menu) return;"
        "  var root = document.documentElement;"
        "  root.classList.add('eks-theme-switching');"
        "  menu.click();"
        "  var tries = 0;"
        "  (function pick() {"
        "    var el = document.querySelector("
        "      '[data-testid=stMainMenuItem-theme-' + item + ']');"
        "    if (!el) {"
        "      if (++tries < 40) { setTimeout(pick, 25); return; }"
        "      root.classList.remove('eks-theme-switching');"
        "      return;"
        "    }"
        "    el.click();"
        "    setTimeout(function () {"
        "      if (document.querySelector('[data-testid=stMainMenuPopover]')) menu.click();"
        "      root.classList.remove('eks-theme-switching');"
        "    }, 50);"
        "  })();"
        "})();"
        "</script>",
        unsafe_allow_javascript=True,
    )


def set_document_lang() -> None:
    """Set <html lang> to the current UI language (sv or en).

    Streamlit has no API for this, so a script (st.html with
    unsafe_allow_javascript) sets the attribute on the document in a browser.

    The same script closes the sidebar after a menu link is tapped on a
    phone: the menu uses st.page_link, which Streamlit never collapses, so
    the overlay sidebar otherwise stays over the new page. The listener is
    registered once per browser tab.
    """
    lang = "en" if get_lang() == "en" else "sv"
    st.html(
        "<script>"
        f"document.documentElement.lang = '{lang}';"
        "if (!window.__eksNavClose) {"
        "  window.__eksNavClose = true;"
        "  document.addEventListener('click', function (e) {"
        "    if (window.innerWidth >= 640) return;"
        "    var link = e.target.closest('[data-testid=stSidebar] a');"
        "    if (!link) return;"
        "    setTimeout(function () {"
        "      var btn = document.querySelector("
        "        '[data-testid=stSidebarCollapseButton] button');"
        "      if (btn) btn.click();"
        "    }, 150);"
        "  }, true);"
        "}"
        "</script>",
        unsafe_allow_javascript=True,
    )


# ---------------------------------------------------------------------------
# Component functions
# ---------------------------------------------------------------------------


def hero(eyebrow: str, title: str, lead: str) -> str:
    """Hero block for the landing page."""
    return (
        f'<div class="eks-hero">'
        f'<div class="eks-eyebrow">{eyebrow}</div>'
        f"<h1>{title}</h1>"
        f'<div class="eks-lead">{lead}</div>'
        f"</div>"
    )


def page_header(
    eyebrow: str,
    title: str,
    subtitle: str = "",
) -> DeltaGenerator:
    """Render the module page header and return its right-hand action slot.

    The title block (eyebrow, ``h1``, subtitle) stretches
    on the left; the returned container is a content-width slot on the right
    for page-level actions. Pages fill it with the share popover at the end of
    the script, after every ``save_state`` call has written the query
    string::

        header_actions = page_header(t("BUDGETERING"), t("Budget"), ...)
        ...                                   # the rest of the page
        render_share_link(header_actions)     # last, so the URL is complete

    All text is escaped. Pass already translated strings.
    """
    eyebrow_text = html.escape(eyebrow)
    # A horizontal row whose action slot takes only its content width, so the
    # share button keeps its label on one line at every viewport (a fixed
    # 5:1 column split squeezed it onto three lines at 1024 px).
    row = st.container(
        horizontal=True, vertical_alignment="top", gap="medium", key="eks_page_header"
    )
    left = row.container(width="stretch")
    right = row.container(width="content")
    with left:
        st.html(
            '<div class="eks-page-title">'
            f'<div class="eks-eyebrow">{eyebrow_text}</div>'
            f"<h1>{html.escape(title)}</h1>"
            + (f'<div class="eks-subtitle">{html.escape(subtitle)}</div>' if subtitle else "")
            + "</div>"
        )
    return right


# variant (legacy) -> status tone. "default" has no tone: neutral border.
_VARIANT_TONES: dict[str, str] = {
    "success": "positive",
    "danger": "negative",
    "warning": "caution",
}
_TONES: tuple[str, ...] = ("positive", "negative", "caution", "neutral")
_PILL_GLYPHS: dict[str, str] = {
    "positive": "✓",
    "negative": "✕",
    "caution": "!",
    "neutral": "•",
}
_KPI_SIZES: tuple[str, ...] = ("hero", "md", "sm")

# A trailing unit on a pre-formatted value ("1 966,20 kr", "12,5 %",
# "3,2 år", "40 000 kr/år"). The separator before the unit (NBSP or space)
# belongs to the unit group, so number + unit concatenate back to the
# original string.
_UNIT_RE = re.compile(
    r"^(?P<num>.*?\S)(?P<unit>[ \u00a0](?:kr|%|år|st|ggr)(?:/år|/yr)?|/år|/yr)$"
)


def _split_unit(value: str) -> tuple[str, str]:
    """Split a formatted value into (number, unit). unit is '' if none."""
    match = _UNIT_RE.match(value)
    if not match:
        return value, ""
    unit = match.group("unit")
    if unit[0] == " ":
        unit = "\u00a0" + unit[1:]
    return match.group("num"), unit


def status_pill(text: str, tone: str = "neutral", glyph: str | None = None) -> str:
    """Status pill: glyph + word on a tinted background (never colour alone).

    Args:
        text: Status word, e.g. "Lönsam" or "Ofördelaktig". Escaped.
        tone: 'positive' | 'negative' | 'caution' | 'neutral'.
        glyph: Optional glyph override, e.g. '▲'/'▼' for F/O variances.
    """
    tone = tone if tone in _TONES else "neutral"
    mark = html.escape(glyph if glyph is not None else _PILL_GLYPHS[tone])
    return (
        f'<span class="eks-pill eks-pill--{tone}">'
        f'<span aria-hidden="true">{mark}</span>{html.escape(text)}</span>'
    )


def kpi_card(
    label: str,
    value: str,
    unit: str = "",
    delta: str | None = None,
    delta_direction: str = "flat",
    variant: str = "default",
    *,
    status: str | None = None,
    status_tone: str | None = None,
    size: str = "md",
    help: str | None = None,
    status_glyph: str | None = None,
) -> str:
    """KPI metric card.

    Args:
        label: Short uppercase label shown above the value. Escaped.
        value: Primary metric value (pre-formatted string). A trailing unit
            ("kr", "%", "år", "st", "ggr", "/år") is split into its own span
            so it is styled smaller but never wraps away from the number.
        unit: Optional explicit unit shown next to the value.
        delta: Optional change string (e.g. '+12 kr').
        delta_direction: 'up' | 'down' | 'flat'
        variant: Legacy tone: 'default' | 'success' | 'danger' | 'warning'.
        status: Optional status word, rendered as a pill under the value.
        status_tone: 'positive' | 'negative' | 'caution' | 'neutral'.
            Defaults to the tone mapped from variant.
        size: 'hero' | 'md' | 'sm'.
        help: Optional explanation added to the card's title tooltip.
        status_glyph: Optional glyph for the status pill (e.g. '▲' / '▼').
    """
    tone = status_tone if status_tone in _TONES else _VARIANT_TONES.get(variant, "neutral")
    size = size if size in _KPI_SIZES else "md"
    classes = f"eks-kpi eks-kpi--{size} tone-{tone}"
    if variant != "default":
        classes += f" variant-{variant}"

    if unit:
        num, unit_text = value, "\u00a0" + unit
    else:
        num, unit_text = _split_unit(value)
    unit_html = f'<span class="eks-kpi-unit">{unit_text}</span>' if unit_text else ""

    # Full value as a tooltip, for the rare case that a long value is
    # clipped with an ellipsis on a narrow card; help text follows it.
    title_text = f"{label}: {value}{' ' + unit if unit else ''}"
    if help:
        title_text += f"\n{help}"
    title = html.escape(title_text, quote=True)

    # Direction arrow so color is never the only signal carrier (WCAG 1.4.1).
    delta_arrow = {"up": "▲ ", "down": "▼ "}.get(delta_direction, "")
    delta_html = (
        f'<div class="eks-kpi-delta delta-{delta_direction}">'
        f"{delta_arrow}{delta}</div>"
        if delta
        else ""
    )
    status_html = (
        f'<div class="eks-kpi-status">{status_pill(status, tone, status_glyph)}</div>' if status else ""
    )
    return (
        f'<div class="{classes}" title="{title}">'
        f'<div class="eks-kpi-label">{html.escape(label)}</div>'
        f'<div class="eks-kpi-value"><span class="eks-kpi-num">{num}</span>{unit_html}</div>'
        f"{delta_html}"
        f"{status_html}"
        f"</div>"
    )


def render_kpi_row(cards: list[str], sizes: list[float] | None = None) -> None:
    """Render kpi_card() HTML strings side by side.

    Args:
        cards: Card HTML strings.
        sizes: Optional relative column widths (e.g. [2, 1, 1] lets a hero
            card take two units). Equal widths when omitted.
    """
    if sizes is not None and len(sizes) != len(cards):
        raise ValueError("sizes must have one entry per card")
    cols = st.columns(sizes if sizes is not None else len(cards))
    for col, card_html in zip(cols, cards, strict=True):
        col.html(card_html)


def stat_strip(cells: list[tuple[str, str]]) -> str:
    """Horizontal stat strip. Each tuple is (value, label)."""
    cells_html = "".join(
        f'<div class="eks-stat-cell">'
        f'<span class="eks-stat-value">{v}</span>'
        f'<span class="eks-stat-label">{lbl}</span>'
        f"</div>"
        for v, lbl in cells
    )
    return f'<div class="eks-stat-strip">{cells_html}</div>'


def pipeline_steps(steps: list[str]) -> str:
    """Horizontal pipeline with numbered steps and arrow separators."""
    parts: list[str] = []
    for i, step in enumerate(steps):
        parts.append(
            f'<div class="eks-pipeline-step">'
            f'<span class="eks-step-num">STEG {i + 1}</span>'
            f'<span class="eks-step-label">{step}</span>'
            f"</div>"
        )
        if i < len(steps) - 1:
            parts.append('<span class="eks-pipeline-arrow">&#8594;</span>')
    return f'<div class="eks-pipeline">{"".join(parts)}</div>'


# --- Budget components ---


def status_stepper(items: list[dict[str, str]]) -> str:
    """Numbered status overview: one item per step with glyph and status text.

    Purely presentational (the items are labels, not navigation).

    Args:
        items: One dict per step with keys ``title`` (step name), ``status``
            (short status text) and ``tone`` ('positive' | 'negative' |
            'caution' | 'neutral'). Title and status are escaped; pass them
            already translated.
    """
    parts: list[str] = []
    for i, item in enumerate(items, start=1):
        tone = item.get("tone", "neutral")
        tone = tone if tone in _TONES else "neutral"
        title = item.get("title", "")
        status = item.get("status", "")
        aria = html.escape(t("Steg {0}: {1}, {2}", i, title, status), quote=True)
        parts.append(
            f'<li class="eks-stepper-item tone-{tone}" aria-label="{aria}">'
            f'<span class="eks-stepper-num" aria-hidden="true">{i}</span>'
            f'<span class="eks-stepper-body">'
            f'<span class="eks-stepper-title">{html.escape(title)}</span>'
            f'<span class="eks-stepper-status">'
            f'<span class="eks-stepper-glyph" aria-hidden="true">'
            f"{html.escape(_PILL_GLYPHS[tone])}</span>"
            f"{html.escape(status)}</span>"
            f"</span></li>"
        )
    label = html.escape(t("Budgetens status"), quote=True)
    return f'<ol class="eks-stepper" aria-label="{label}">{"".join(parts)}</ol>'


def section_heading(eyebrow: str, title: str) -> str:
    """Render a lightweight in-page section heading (eyebrow + title).

    Smaller than the ``page_header`` title; used to introduce sections on the landing
    page so they match the design system instead of raw Markdown headers.
    """
    return (
        f'<div class="eks-section-heading">'
        f'<div class="eks-eyebrow">{eyebrow}</div>'
        f"<h2>{title}</h2>"
        f"</div>"
    )


# --- Landing page helpers (T09) ---
def module_card_head(role: str, title: str) -> str:
    """Role eyebrow and title for a landing-page module card."""
    return (
        f'<span class="eks-card-role">{role}</span>'
        f'<h4 class="eks-card-title">{title}</h4>'
    )


def module_card_desc(desc: str) -> str:
    """Description paragraph for a landing-page module card."""
    return f'<p class="eks-card-desc">{desc}</p>'


def numbered_steps(steps: list[str]) -> str:
    """Compact numbered list of workflow steps."""
    items = "".join(f"<li>{step}</li>" for step in steps)
    return f'<ol class="eks-steps">{items}</ol>'


def summary_box(text: str) -> str:
    """Highlighted contextual summary box with blue left border."""
    return f'<div class="eks-summary">{text}</div>'


def info_tooltip(label: str, text: str) -> str:
    """Inline label with a "?" badge that reveals ``text`` on hover/focus.

    A lightweight, design-system-styled alternative to Streamlit's widget
    ``help`` icon for explaining a concept that is not tied to a single
    widget (e.g. the difference between budget and bokslut). ``tabindex``
    makes the badge keyboard focusable so the tooltip is also reachable
    without a mouse.
    """
    return (
        f'<span class="eks-tip" tabindex="0">'
        f'<span class="eks-tip-badge">?</span>'
        f"<span>{label}</span>"
        f'<span class="eks-tip-text">{text}</span>'
        f"</span>"
    )


def footer_note(version: str = APP_VERSION, updated: str = "") -> str:
    """Page footer with version badge and optional updated date."""
    label = t("Uppdaterad {0}", updated) if updated else "Ekonomistyrning Sandbox"
    return (
        f'<div class="eks-footer">'
        f'<span class="eks-footer-label">{label}</span>'
        f'<span class="eks-footer-version">v{version}</span>'
        f"</div>"
    )


# --- Investering components ---


def render_kpi_grid(cards: list[str]) -> None:
    """Render kpi_card() HTML strings in a wrapping grid.

    Unlike :func:`render_kpi_row` (one Streamlit column per card), the grid
    moves a card to the next line when it would get narrower than 180 px,
    so values in a narrow results column keep a legible size.
    """
    st.html(f'<div class="eks-kpi-grid">{"".join(cards)}</div>')


def probability_meter(prob_pct: float, thresholds: tuple[float, float] = (70.0, 50.0)) -> str:
    """Probability meter for "probability of a positive NPV".

    Shows the percentage large, an 8 px track filled to the value, a status
    pill ("Hög"/"Måttlig"/"Låg") and the label. ``thresholds`` are the
    (high, moderate) limits in percent; the defaults are the ones the
    Monte Carlo decision text uses, so the meter and the text always agree.

    Args:
        prob_pct: Probability in percent (0 to 100). Clamped.
        thresholds: (high, moderate) limits in percent.
    """
    p = max(0.0, min(100.0, float(prob_pct)))
    high, moderate = thresholds
    if p >= high:
        tone, word = "positive", t("Hög")
    elif p >= moderate:
        tone, word = "caution", t("Måttlig")
    else:
        tone, word = "negative", t("Låg")
    shown = f"{p:.1f}".replace(".", ",") + " %"
    label = t("Sannolikhet för positivt NPV")
    return (
        f'<div class="eks-meter eks-meter--{tone}" role="meter" '
        f'aria-valuenow="{p:.1f}" aria-valuemin="0" aria-valuemax="100" '
        f'aria-valuetext="{html.escape(shown + " " + word, quote=True)}" '
        f'aria-label="{html.escape(label, quote=True)}">'
        f'<div class="eks-meter-head">'
        f'<span class="eks-meter-value">{shown}</span>'
        f"{status_pill(word, tone)}"
        f"</div>"
        f'<div class="eks-meter-track"><div class="eks-meter-fill" '
        f'style="width:{p:.1f}%"></div></div>'
        f'<div class="eks-meter-label">{html.escape(label)}</div>'
        f"</div>"
    )


def base_values_html(items: list[tuple[str, str]]) -> str:
    """Label/value pairs of a base-values bar as an escaped ``<dl>``."""
    cells = "".join(
        f"<div><dt>{html.escape(label)}</dt><dd>{html.escape(value)}</dd></div>"
        for label, value in items
    )
    return f'<dl class="eks-base-values">{cells}</dl>'


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

# Grouped sidebar navigation: (group label, [(key, label, path, icon)]).
# Labels are Swedish source text, translated through t() at render time.
_NAV_GROUPS: list[tuple[str, list[tuple[str, str, str, str]]]] = [
    (
        "ÖVERSIKT",
        [("hem", "Hem", "pages/0_Hem.py", ":material/home:")],
    ),
    (
        "MODULER",
        [
            ("kalkyl", "Kalkylering", "pages/1_Kalkyl.py", ":material/calculate:"),
            (
                "investering",
                "Investering",
                "pages/2_Investering.py",
                ":material/trending_up:",
            ),
            ("budget", "Budget", "pages/3_Budget.py", ":material/account_balance:"),
            (
                "standardkostnad",
                "Standardkostnadsanalys",
                "pages/4_Standardkostnadsanalys.py",
                ":material/difference:",
            ),
        ],
    ),
    (
        "ÖVNING",
        [("quiz", "Kunskapstest", "pages/5_Kunskapstest.py", ":material/quiz:")],
    ),
]


_DIFFICULTY_DISPLAY = {"latt": "Lätt", "medel": "Medel", "svar": "Svår"}


def scenario_banner_html(
    name: str, meta_bits: list[str], description: str
) -> str:
    """Sidebar banner for the app-wide current company.

    Name, description and source label all originate from the LLM scenario
    generator, so every fragment is escaped before interpolation. Long
    descriptions are truncated for a tidy sidebar; the full text remains
    available on each page's per-module info banner.
    """
    meta_html = (
        '<div class="eks-company-meta">'
        f"{' • '.join(html.escape(bit) for bit in meta_bits)}</div>"
        if meta_bits
        else ""
    )
    desc_html = ""
    if description:
        snippet = (
            description if len(description) <= 140 else description[:137] + "..."
        )
        desc_html = f'<div class="eks-company-desc">{html.escape(snippet)}</div>'
    return (
        '<div class="eks-company">'
        f'<div class="eks-company-name">{html.escape(name)}</div>'
        f"{meta_html}{desc_html}"
        "</div>"
    )


def company_profile_html(name: str, profile: dict, project: str = "") -> str:
    """The "Om företaget" card: who the company is, in five short facts.

    ``profile`` is a normalized ``foretag_profil`` (see
    ``utils.scenarios.normalize_profile``). ``project`` is the investment
    being assessed, shown under the facts on the Investering page. Every
    fragment comes from the scenario generator and is escaped.
    """
    from utils.formatting import format_number

    size = t(
        "Cirka {0} anställda, omsättning cirka {1} mkr per år",
        profile["anstallda"],
        format_number(profile["omsattning_mkr"], 1).replace(",0", ""),
    )
    facts = (
        (t("Bransch"), t(profile["bransch"])),
        (t("Säljer"), t(profile["erbjudande"])),
        (t("Kunder"), t(profile["kunder"])),
        (t("Storlek"), size),
        (t("Kostnadsstruktur"), t(profile["kostnadsstruktur"])),
    )
    items = "".join(
        f"<div><dt>{html.escape(label)}</dt><dd>{html.escape(value)}</dd></div>"
        for label, value in facts
    )
    project_html = (
        f'<div class="eks-company-project"><strong>{html.escape(t("Projekt"))}:</strong> '
        f"{html.escape(project)}</div>"
        if project else ""
    )
    return (
        '<div class="eks-company-card">'
        f'<div class="eks-company-eyebrow">{html.escape(t("Om företaget"))}</div>'
        f'<div class="eks-company-name">{html.escape(name)}</div>'
        f'<dl class="eks-company-facts">{items}</dl>'
        f"{project_html}"
        "</div>"
    )


def _render_current_scenario_banner() -> None:
    """Render an app-wide banner with the most recently generated company.

    Reads ``current_scenario`` from session_state via
    ``utils.scenarios.get_current_scenario`` so any page that generates an
    example company is reflected here until another page generates a new one.
    """
    try:
        from utils.scenarios import (
            clear_current_scenario,
            get_current_scenario,
        )
    except ImportError:  # pragma: no cover - defensive
        return
    info = get_current_scenario()
    if not info:
        return
    name = str(info.get("foretag_namn", "")).strip()
    if not name:
        return
    description = str(info.get("beskrivning", "")).strip()
    source = str(info.get("source_label", "")).strip()
    difficulty_code = str(info.get("difficulty", "")).strip()
    difficulty_label = _DIFFICULTY_DISPLAY.get(difficulty_code, difficulty_code)

    st.html(f'<span class="eks-sidebar-section-label">{t("AKTUELLT FÖRETAG")}</span>')
    meta_bits: list[str] = []
    if source:
        meta_bits.append(t(source))
    if difficulty_label:
        meta_bits.append(t(difficulty_label))
    st.html(scenario_banner_html(name, meta_bits, description))
    if st.button(
        t("Rensa aktuellt företag"),
        key="eks_clear_current_scenario",
        width="stretch",
    ):
        clear_current_scenario()
        st.rerun()


def _render_language_switch() -> None:
    """Svenska / English switch for the interface.

    The widget key is the same session key that utils.i18n reads, so the
    whole page renders in the new language on the run after a click.
    """
    get_lang()  # seeds the key from the URL before the widget exists
    st.radio(
        "Språk / Language",
        options=["sv", "en"],
        format_func=lambda code: {"sv": "Svenska", "en": "English"}[code],
        key="lang",
        horizontal=True,
    )
    sync_lang_param()


def _render_theme_switch() -> None:
    """Ljust / Mörkt switch. Light is the default; see apply_theme_choice."""
    choice = get_theme()
    st.session_state[THEME_CHOICE_KEY] = choice
    st.session_state[THEME_KEY] = choice

    def _remember() -> None:
        st.session_state[THEME_CHOICE_KEY] = st.session_state[THEME_KEY]

    st.radio(
        "Tema / Theme",
        options=list(THEMES),
        format_func=lambda name: t({"light": "Ljust", "dark": "Mörkt"}[name]),
        key=THEME_KEY,
        horizontal=True,
        on_change=_remember,
    )
    sync_theme_param()
    apply_theme_choice()


def render_sidebar(active_page: str) -> None:
    """Render the full sidebar with brand, navigation, LLM status, and session info.

    Order: brand, grouped navigation, divider, language and theme switches, then
    the current company card and explanation budget meter.

    Args:
        active_page: One of 'hem', 'kalkyl', 'investering', 'budget',
                     'standardkostnad', 'quiz'. Marks the current page link
                     with the ``eks_nav_active`` style hook.
    """
    with st.sidebar:
        set_document_lang()
        st.html(
            '<div class="eks-sidebar-brand">'
            '<div class="eks-brand-bar"></div>'
            '<span class="eks-brand-title">Ekonomistyrning</span>'
            f'<span class="eks-brand-sub">{t("Interaktiv övningsmiljö")}</span>'
            "</div>"
        )

        for group_label, links in _NAV_GROUPS:
            st.html(f'<span class="eks-sidebar-section-label">{t(group_label)}</span>')
            with st.container(key=f"eks_nav_{links[0][0]}", gap=None):
                for key, label, path, icon in links:
                    if key == active_page:
                        # Streamlit's own current-page styling cannot be
                        # targeted from CSS; this wrapper carries the
                        # .st-key-eks_nav_active hook instead.
                        with st.container(key="eks_nav_active", gap=None):
                            st.page_link(path, label=t(label), icon=icon)
                    else:
                        st.page_link(path, label=t(label), icon=icon)

        st.html('<div class="eks-sidebar-divider"></div>')
        _render_language_switch()
        _render_theme_switch()

        _render_current_scenario_banner()


def render_session_cap_card() -> None:
    """Render the friendly Swedish info card for the 50 call session cap.

    Used by every module page when an LLM call raises LLMSessionCapError.
    Purely informational: the counter is deliberately not user-resettable,
    so the cap cannot be cleared from the UI. It resets when a
    new browser session starts.
    """
    import streamlit as st

    from utils.llm import SESSION_CAP_MESSAGE

    st.info(t(SESSION_CAP_MESSAGE))
    st.caption(t("Beräkningar och diagram fungerar normalt även utan förklaringar."))

"""Design system "Huvudboken" for Ekonomistyrning.

A ledger look: paper canvas, white sheets, ink text and brass accents, with
Newsreader for headings and large figures, IBM Plex Sans for text and IBM
Plex Mono for every figure in tables, tapes and inputs. Tokens mirror
docs/design/tokens.json.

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
from collections.abc import Sequence

import streamlit as st
from streamlit.delta_generator import DeltaGenerator

from utils import __version__
from utils.i18n import get_lang, sync_lang_param, t

# ---------------------------------------------------------------------------
# App metadata (single source of truth)
#
# The version comes from utils.__version__; the release date lives here so
# the hero, sidebar and footer can never drift out of sync.
# ---------------------------------------------------------------------------

APP_VERSION = __version__
APP_UPDATED = "2026-12-20"
REPO_URL = "https://github.com/Maibra23/ekonomistyrning"


# ---------------------------------------------------------------------------
# Design tokens
# ---------------------------------------------------------------------------

# Single source of truth for colours (docs/design/tokens.json). Every other
# colour constant in the app (ui.COLORS, charts.COLORS, charts.PALETTE) is
# derived from these values. Text tokens hold at least 4.5:1 against canvas,
# sheet and surface_muted, border_strong and brass_line at least 3:1;
# tests/test_design_tokens.py enforces this in both themes.
TOKENS: dict[str, str] = {
    "primary": "#1B2433",
    "primary_hover": "#2A3549",
    "primary_subtle": "#F4E9D3",
    "canvas": "#FBF9F4",
    "sheet": "#FFFFFF",
    "surface_muted": "#F3EFE6",
    "surface_input": "#FFFFFF",
    "border": "#E4DDCE",
    "border_strong": "#958B76",
    "rule_strong": "#1B2433",
    "text_primary": "#1B2433",
    "text_secondary": "#4A5262",
    "text_tertiary": "#60656F",
    "brass": "#8A5A12",
    "brass_line": "#B07D2B",
    "marker": "#FFF1B8",
    "positive": "#1D6B44",
    "positive_subtle": "#E5F2EA",
    "negative": "#A3291F",
    "negative_subtle": "#F8E6E3",
    "caution": "#B54708",
    "caution_subtle": "#FFFAEB",
    "focus_ring": "#B07D2B",
    "reference": "#B5AC98",
    "grid": "#EEE8DC",
}

# Dark variants of TOKENS (same keys).
TOKENS_DARK: dict[str, str] = {
    "primary": "#EDE8DC",
    "primary_hover": "#FFFFFF",
    "primary_subtle": "#33291A",
    "canvas": "#12161E",
    "sheet": "#1A1F29",
    "surface_muted": "#161B24",
    "surface_input": "#1A1F29",
    "border": "#2C3340",
    "border_strong": "#6A7182",
    "rule_strong": "#EDE8DC",
    "text_primary": "#EDE8DC",
    "text_secondary": "#B9B4A8",
    "text_tertiary": "#9A958A",
    "brass": "#D9A856",
    "brass_line": "#B07D2B",
    "marker": "#3D3418",
    "positive": "#6CC496",
    "positive_subtle": "#12291D",
    "negative": "#F08A7E",
    "negative_subtle": "#2E1815",
    "caution": "#FDB022",
    "caution_subtle": "#33240A",
    "focus_ring": "#D9A856",
    "reference": "#4A5262",
    "grid": "#222833",
}

# Categorical chart series with no financial meaning. Deliberately contains
# no green or red, so those stay reserved for favourable/unfavourable values.
CHART_CATEGORICAL: list[str] = ["#1B2433", "#4F6D8F", "#2F7F7A", "#7A4E7E", "#8FA9C4"]
CHART_CATEGORICAL_DARK: list[str] = ["#C9CED8", "#7F9BBB", "#5FB0AA", "#B48AB8", "#A9BFD6"]
# Totals and the one series that carries the answer.
CHART_ACCENT: str = "#B07D2B"
CHART_ACCENT_DARK: str = "#D9A856"

SPACE: tuple[int, ...] = (4, 8, 12, 16, 24, 32, 48)
RADIUS = 6
FONT_UI = '"IBM Plex Sans", system-ui, sans-serif'
FONT_SERIF = 'Newsreader, Georgia, "Times New Roman", serif'
FONT_MONO = '"IBM Plex Mono", ui-monospace, monospace'

# Compatibility mapping for existing callers. Keys are the legacy names;
# values come from TOKENS.
COLORS: dict[str, str] = {
    "primary": TOKENS["primary"],
    "primary_mid": TOKENS["primary_hover"],
    "primary_light": TOKENS["focus_ring"],
    "sidebar_bg": TOKENS["surface_muted"],
    "success": TOKENS["positive"],
    "danger": TOKENS["negative"],
    "warning": TOKENS["caution"],
    "bg": TOKENS["surface_muted"],
    "card_bg": TOKENS["sheet"],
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
    "komplicerande faktorer. Samma skala används i alla moduler. Välj en "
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
    "men visar vad som faktiskt hände. Här bygger du budgetarna, och utfallet "
    "följs sedan upp i Standardkostnadsanalys."
)

# ---------------------------------------------------------------------------
# Global CSS
# ---------------------------------------------------------------------------

# Values interpolated into GLOBAL_CSS: every token plus the font stacks.
_FONT_VARS: dict[str, str] = {"font_ui": FONT_UI, "font_mono": FONT_MONO, "font_serif": FONT_SERIF}
_CSS_VARS: dict[str, str] = {**TOKENS, **_FONT_VARS}
_CSS_VARS_DARK: dict[str, str] = {**TOKENS_DARK, **_FONT_VARS}

# Selectors target the data-testid attributes of Streamlit 1.68;
# tests/test_design_tokens.py keeps them on an explicit allow-list.
_GLOBAL_CSS_TEMPLATE: str = (
    """
/* === Fonts ===
   Newsreader, IBM Plex Sans and IBM Plex Mono are self-hosted
   (static/fonts/) and registered for the whole document by theme.fontFaces
   in .streamlit/config.toml, so the eks- HTML below uses them directly. */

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

/* === Paper, ink and type === */
.stApp, div[data-testid="stAppViewContainer"] {
    background: %(canvas)s;
    color: %(text_primary)s;
}
.stApp, .stApp p, .stApp li, .stApp label {
    font-family: %(font_ui)s;
}
div[data-testid="stMainBlockContainer"] p,
div[data-testid="stMainBlockContainer"] li {
    font-size: 15px;
    line-height: 1.6;
}
.stApp h1, .stApp h2, .stApp h3, .stApp h4 {
    font-family: %(font_serif)s;
    color: %(text_primary)s;
    letter-spacing: -0.2px;
}
.stApp h2 { font-size: 24px; font-weight: 600; line-height: 1.2; }
.stApp h3 { font-size: 20px; font-weight: 600; line-height: 1.25; }
.stApp h4 { font-size: 18px; font-weight: 600; line-height: 1.3; }
div[data-testid="stCaptionContainer"] { color: %(text_secondary)s; }

/* === Layout ===
   Content is capped at 1,120 px and centred right of the sidebar. The
   Streamlit header is hidden on desktop, so the top padding is 32 px there;
   on mobile the header is visible and the theme value applies. */
div[data-testid="stMainBlockContainer"] {
    max-width: 1184px;
    padding-left: 32px;
    padding-right: 32px;
}
@media (min-width: 768px) {
    div[data-testid="stMainBlockContainer"] { padding-top: 32px; }
}

/* === Sidebar: the binder === */
section[data-testid="stSidebar"] {
    background: %(surface_muted)s;
    border-right: 1px solid %(border)s;
}
section[data-testid="stSidebar"] > div { background: %(surface_muted)s; }
@media (min-width: 1024px) {
    div[data-testid="stSidebarHeader"] { height: 24px; min-height: 24px; padding: 0; }
}
@media (min-width: 1024px) {
    section[data-testid="stSidebar"] {
        min-width: 256px !important;
        width: 256px !important;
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
/* Below 1,024 px the sidebar lives in Streamlit's drawer; the header must
   stay visible because it hosts the drawer control. */
@media (max-width: 1023.98px) {
    header[data-testid="stHeader"] {
        display: block !important;
        background: %(canvas)s;
    }
    div[data-testid="stToolbar"] { display: flex !important; }
    div[data-testid="stToolbarActions"],
    div[data-testid="stAppDeployButton"] { display: none !important; }
}
@media (max-width: 767.98px) {
    div[data-testid="stMainBlockContainer"] {
        padding-left: 16px;
        padding-right: 16px;
    }
}
.eks-sidebar-brand { padding: 8px 8px 12px 4px; }
.eks-brand-title {
    font-family: %(font_serif)s;
    font-size: 24px;
    font-weight: 600;
    color: %(text_primary)s;
    display: block;
    line-height: 1.2;
}
.eks-brand-sub {
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_secondary)s;
    display: block;
    margin-top: 4px;
}
.eks-sidebar-section-label {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: %(text_tertiary)s;
    padding: 8px 4px 0 4px;
    display: block;
}
.eks-sidebar-divider {
    border-top: 1px solid %(border)s;
    margin: 8px 16px 8px 4px;
}
/* Navigation items: two digit numbers in Plex Mono drawn before each
   label. Each link sits in a keyed container (.st-key-eks_nav_ plus the page key);
   the current page also sits inside .st-key-eks_nav_active. */
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a {
    min-height: 44px;
    margin: 0 -17px 0 0;
    padding: 0 16px;
    gap: 14px;
    border: 1px solid transparent;
    border-right: none;
    border-radius: 6px 0 0 6px;
    background: transparent;
}
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a span,
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a p {
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_primary)s;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
}
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a::before {
    font-family: %(font_mono)s;
    font-size: 12px;
    color: %(text_tertiary)s;
    flex: 0 0 auto;
}
section[data-testid="stSidebar"] div[data-testid="stPageLink"] a:hover {
    background: color-mix(in srgb, %(sheet)s 60%%, transparent);
}
.st-key-eks_nav_hem a::before { content: "00"; }
.st-key-eks_nav_kalkyl a::before { content: "01"; }
.st-key-eks_nav_investering a::before { content: "02"; }
.st-key-eks_nav_budget a::before { content: "03"; }
.st-key-eks_nav_standardkostnad a::before { content: "04"; }
.st-key-eks_nav_quiz a::before { content: "05"; }
.st-key-eks_nav_integritet a::before { content: "··"; }
.st-key-eks_nav_active div[data-testid="stPageLink"] a,
.st-key-eks_nav_active div[data-testid="stPageLink"] a:hover {
    background: %(sheet)s;
    border-color: %(border)s;
}
.st-key-eks_nav_active div[data-testid="stPageLink"] a span,
.st-key-eks_nav_active div[data-testid="stPageLink"] a p { font-weight: 600; }
.st-key-eks_nav_active div[data-testid="stPageLink"] a::before {
    color: %(brass)s;
    font-weight: 600;
}
/* Language and theme: compact segmented rows built on st.radio. */
section[data-testid="stSidebar"] div[data-testid="stRadio"] label[data-testid="stWidgetLabel"] p {
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: %(text_tertiary)s;
}
section[data-testid="stSidebar"] div[data-testid="stRadioGroup"] {
    display: inline-flex;
    gap: 2px;
    padding: 3px;
    border: 1px solid %(border)s;
    border-radius: 8px;
    background: %(surface_muted)s;
}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] {
    margin: 0;
    padding: 0 12px;
    min-height: 32px;
    border-radius: 6px;
    display: inline-flex;
    align-items: center;
}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] > div > div:first-child {
    display: none;
}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] {
    background: %(sheet)s;
    box-shadow: 0 1px 2px rgba(27,36,51,0.12);
}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"][data-selected="true"] p {
    font-weight: 600;
}
section[data-testid="stSidebar"] label[data-testid="stRadioOption"] p {
    font-size: 13px;
    color: %(text_primary)s;
}
.eks-company {
    padding: 8px 4px 4px 4px;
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
.eks-sidebar-foot {
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(text_tertiary)s;
    padding: 4px;
}

/* === Ledger fields (st.number_input) ===
   44 px high (48 on mobile), right aligned Plex Mono value, border_strong
   border, ink border plus a brass halo on focus. */
div[data-testid="stNumberInputContainer"] {
    min-height: 44px;
    border: 1px solid %(border_strong)s;
    border-radius: 4px;
    background: %(surface_input)s;
}
div[data-testid="stNumberInputContainer"]:focus-within {
    border-color: %(primary)s;
    box-shadow: 0 0 0 3px %(primary_subtle)s;
}
input[data-testid="stNumberInputField"] {
    font-family: %(font_mono)s;
    font-size: 15px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    text-align: right;
    color: %(text_primary)s;
    background: transparent;
    min-height: 42px;
}
button[data-testid="stNumberInputStepDown"],
button[data-testid="stNumberInputStepUp"] {
    min-width: 28px;
    color: %(text_tertiary)s;
}
div[data-baseweb="select"] > div,
div[data-baseweb="input"],
div[data-baseweb="textarea"] {
    border-color: %(border_strong)s;
    border-radius: 4px;
    min-height: 44px;
}
label[data-testid="stWidgetLabel"] p {
    font-size: 13px;
    color: %(text_primary)s;
}
/* Help icons keep their glyph but get a 24 x 24 px hit area. */
span[data-testid="stTooltipHoverTarget"] button {
    min-width: 24px;
    min-height: 24px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
}
/* Changed field: marker fill and brass border, faded out after 600 ms. */
.eks-field-changed div[data-testid="stNumberInputContainer"] {
    border-color: %(brass_line)s;
    background: %(marker)s;
    animation: eks-marker-fade 1200ms ease-out 600ms forwards;
}
.eks-field-note {
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(brass)s;
    margin-top: -8px;
}
.eks-field-error {
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(negative)s;
    margin-top: -8px;
}
.eks-amount-caption {
    font-family: %(font_mono)s;
    font-size: 12px;
    color: %(text_tertiary)s;
    margin-top: -10px;
    text-align: right;
    font-variant-numeric: tabular-nums;
}
@keyframes eks-marker-fade {
    to { background: %(surface_input)s; border-color: %(border_strong)s; }
}
@media (max-width: 767.98px) {
    div[data-testid="stNumberInputContainer"] { min-height: 48px; }
    input[data-testid="stNumberInputField"] { min-height: 46px; }
}

/* === Buttons === */
button[data-testid="stBaseButton-primary"] {
    background: %(primary)s;
    border: 1px solid %(primary)s;
    color: %(canvas)s;
    border-radius: 6px;
    min-height: 44px;
    font-weight: 500;
}
button[data-testid="stBaseButton-primary"]:hover {
    background: color-mix(in srgb, %(primary)s 92%%, white);
    border-color: color-mix(in srgb, %(primary)s 92%%, white);
    color: %(canvas)s;
}
button[data-testid="stBaseButton-primary"]:active {
    background: color-mix(in srgb, %(primary)s 96%%, black);
}
button[data-testid="stBaseButton-primary"]:disabled {
    background: %(surface_muted)s;
    border-color: %(border)s;
    color: %(text_tertiary)s;
}
button[data-testid="stBaseButton-secondary"],
div[data-testid="stPopover"] button[data-testid="stPopoverButton"],
div[data-testid="stDownloadButton"] button {
    border: 1px solid %(border)s;
    background: %(sheet)s;
    color: %(text_primary)s;
    border-radius: 6px;
    min-height: 44px;
}
button[data-testid="stBaseButton-secondary"]:hover,
div[data-testid="stPopover"] button[data-testid="stPopoverButton"]:hover,
div[data-testid="stDownloadButton"] button:hover {
    border-color: %(primary)s;
    background: %(surface_muted)s;
    color: %(text_primary)s;
}
button[data-testid="stBaseButton-tertiary"] { min-height: 44px; }
@media (max-width: 767.98px) {
    button[data-testid="stBaseButton-primary"],
    button[data-testid="stBaseButton-secondary"],
    div[data-testid="stDownloadButton"] button { min-height: 48px; }
}

/* === Method switch ===
   st.tabs drawn as a segmented control: 38 px items on surface_muted, the
   selected item white with a subtle shadow. Scrolls sideways on phones. */
div[data-testid="stTabs"] div[role="tablist"] {
    display: inline-flex;
    width: fit-content;
    max-width: 100%%;
    gap: 4px;
    padding: 4px;
    background: %(surface_muted)s;
    border-radius: 8px;
    border: none;
    overflow-x: auto;
    scrollbar-width: none;
    margin-bottom: 16px;
}
div[data-testid="stTabs"] div[role="tablist"]::after { display: none; }
div[data-testid="stTabs"] .react-aria-SelectionIndicator { display: none; }
div[data-testid="stTab"] {
    display: inline-flex;
    align-items: center;
    height: 38px;
    padding: 0 16px;
    border-radius: 6px;
    background: transparent;
    white-space: nowrap;
    flex: 0 0 auto;
}
div[data-testid="stTab"] p {
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
    white-space: nowrap;
}
div[data-testid="stTab"][aria-selected="true"] {
    background: %(sheet)s;
    box-shadow: 0 1px 2px rgba(27,36,51,0.12);
}
div[data-testid="stTab"][aria-selected="true"] p {
    color: %(text_primary)s;
    font-weight: 600;
}
div[data-testid="stTab"]:hover p { color: %(text_primary)s; }

/* === Sheets: bordered containers, expanders, popovers === */
div[data-testid="stVerticalBlockBorderWrapper"],
div[data-testid="stExpander"] details {
    background: %(sheet)s;
    border-color: %(border)s;
    border-radius: 6px;
}
div[data-testid="stExpander"] summary p {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
}
div[data-testid="stPopoverBody"] {
    box-shadow: 0 12px 32px rgba(27,36,51,0.06);
    border: 1px solid %(border)s;
}

/* === Page header === */
.eks-page-title {
    margin-bottom: 0;
}
.eks-eyebrow {
    font-family: %(font_mono)s;
    font-size: 12px;
    font-weight: 500;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: %(brass)s;
    margin-bottom: 8px;
}
.eks-page-title h1 {
    font-family: %(font_serif)s;
    font-size: 42px;
    line-height: 1.1;
    font-weight: 500;
    letter-spacing: -0.5px;
    color: %(text_primary)s;
    margin: 0 0 6px 0;
    padding: 0;
}
.eks-subtitle {
    font-family: %(font_ui)s;
    font-size: 15px;
    line-height: 1.6;
    color: %(text_secondary)s;
    max-width: 760px;
}
.st-key-eks_page_header {
    border-bottom: 1px solid %(rule_strong)s;
    padding-bottom: 20px;
    margin-bottom: 8px;
}
@media (max-width: 767.98px) {
    .eks-page-title h1 { font-size: 32px; }
    .st-key-eks_page_header { flex-direction: column; }
}
.eks-section-heading { margin: 24px 0 8px 0; }
.eks-section-heading h2 {
    font-family: %(font_serif)s;
    font-size: 24px;
    font-weight: 600;
    color: %(text_primary)s;
    margin: 2px 0 0 0;
}
.eks-chart-title {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    color: %(text_primary)s;
    margin: 4px 0 -8px;
    line-height: 1.35;
}

/* === Top bar: company chip and page actions === */
.st-key-eks_topbar { align-items: center; }
div[class*="st-key-eks_company_chip"] button[data-testid="stPopoverButton"] {
    border-radius: 20px;
    min-height: 40px;
    padding: 0 14px;
    border: 1px solid %(border)s;
    background: %(sheet)s;
}
div[class*="st-key-eks_company_chip"] button[data-testid="stPopoverButton"] p::before {
    content: "";
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 4px;
    background: %(brass_line)s;
    margin-right: 10px;
    vertical-align: 1px;
}
.eks-chip-desc {
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_secondary)s;
    line-height: 1.5;
}

/* === Underlag panel === */
.st-key-underlag,
div[class*="st-key-underlag_"] {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 24px;
}
@media (min-width: 1024px) {
    .st-key-underlag,
    div[class*="st-key-underlag_"] {
        position: sticky;
        top: 24px;
        align-self: flex-start;
    }
    div[data-testid="stHorizontalBlock"]:has(> div > div > .st-key-underlag),
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-underlag_"]) {
        align-items: flex-start;
    }
}
.eks-underlag-title {
    font-family: %(font_serif)s;
    font-size: 20px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-group-label {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: %(text_tertiary)s;
    margin: 8px 0 0 0;
}

/* === Huvudtal row ===
   Double rule above, hairline below, vertical hairlines between cells.
   Values never wrap inside a number: each cell is a size container and the
   value scales with its width. */
.eks-kpi-row {
    display: grid;
    grid-template-columns: repeat(var(--eks-cols, 3), minmax(0, 1fr));
    border-top: 3px double %(rule_strong)s;
    border-bottom: 1px solid %(border)s;
    margin: 4px 0 16px;
}
.eks-kpi-row > .eks-kpi + .eks-kpi { border-left: 1px solid %(border)s; }
.eks-kpi {
    container-type: inline-size;
    min-width: 0;
    padding: 18px 16px 16px;
    position: relative;
}
.eks-kpi-row > .eks-kpi:first-child { padding-left: 0; }
/* A single card outside a row still reads as a ledger cell. */
div[data-testid="stHtml"] > .eks-kpi:only-child {
    border-top: 3px double %(rule_strong)s;
    border-bottom: 1px solid %(border)s;
    padding-left: 0;
}
.eks-kpi-label {
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: %(text_secondary)s;
    margin-bottom: 4px;
    overflow-wrap: break-word;
    hyphens: auto;
}
.eks-kpi-value {
    font-family: %(font_serif)s;
    font-size: clamp(22px, 15cqi, 40px);
    font-weight: 500;
    color: %(text_primary)s;
    line-height: 1.15;
    font-variant-numeric: tabular-nums lining-nums;
    white-space: nowrap;
    overflow: hidden;
    text-overflow: ellipsis;
    border-radius: 3px;
    animation: eks-figure-flash 600ms ease-out;
}
.eks-kpi--hero .eks-kpi-value { font-size: clamp(24px, 16cqi, 44px); }
.eks-kpi--sm .eks-kpi-value   { font-size: clamp(18px, 11cqi, 26px); }
.eks-kpi-unit {
    font-size: 0.45em;
    font-weight: 400;
    color: %(text_secondary)s;
}
.eks-kpi-status, .eks-kpi-delta {
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
    color: %(text_secondary)s;
    margin-top: 4px;
}
.eks-kpi.tone-positive .eks-kpi-status { color: %(positive)s; font-weight: 600; }
.eks-kpi.tone-negative .eks-kpi-status { color: %(negative)s; font-weight: 600; }
.eks-kpi.tone-caution .eks-kpi-status  { color: %(caution)s; font-weight: 600; }
.eks-kpi-delta.delta-up   { color: %(positive)s; }
.eks-kpi-delta.delta-down { color: %(negative)s; }
.eks-kpi-delta.delta-flat { color: %(text_secondary)s; }
@keyframes eks-figure-flash {
    from { background: %(marker)s; }
    to { background: transparent; }
}
/* Investering components: KPI grid. Wraps instead of squeezing cells. */
.eks-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
    border-top: 3px double %(rule_strong)s;
    border-bottom: 1px solid %(border)s;
}
.eks-kpi-grid > .eks-kpi { border-left: 1px solid %(border)s; margin-left: -1px; }
@media (max-width: 767.98px) {
    .eks-kpi-row { grid-template-columns: repeat(3, minmax(0, 1fr)); }
    .eks-kpi-row > .eks-kpi:first-child {
        grid-column: 1 / -1;
        border-bottom: 1px solid %(border)s;
    }
    .eks-kpi-row > .eks-kpi:first-child .eks-kpi-value { font-size: 44px; }
    .eks-kpi-row > .eks-kpi:nth-child(2) { border-left: none; padding-left: 0; }
    .eks-kpi-row > .eks-kpi:not(:first-child) .eks-kpi-value { font-size: 20px; }
    .eks-kpi-row > .eks-kpi { padding: 12px 8px 12px 8px; }
}

/* Inside a huvudtal cell the status is a note line, not a pill. */
.eks-kpi-status .eks-pill {
    background: none;
    padding: 0;
    min-height: 0;
    font-size: 13px;
    white-space: normal;
    align-items: baseline;
}
/* === Module footer === */
.st-key-eks_modnav {
    border-top: 1px solid %(rule_strong)s;
    margin-top: 40px;
    padding-top: 12px;
}
.st-key-eks_modnav div[data-testid="stPageLink"] a p,
.st-key-eks_modnav div[data-testid="stPageLink"] a span {
    font-family: %(font_serif)s;
    font-size: 19px;
    font-weight: 600;
    color: %(text_primary)s;
}

/* === Status pill and variance chip: glyph + word, never colour alone === */
.eks-pill {
    display: inline-flex;
    align-items: center;
    gap: 6px;
    min-height: 28px;
    padding: 0 10px;
    border-radius: 14px;
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 600;
    line-height: 1.3;
    white-space: nowrap;
    background: %(surface_muted)s;
    color: %(text_secondary)s;
}
.eks-pill--positive { background: %(positive_subtle)s; color: %(positive)s; }
.eks-pill--negative { background: %(negative_subtle)s; color: %(negative)s; }
.eks-pill--caution  { background: %(caution_subtle)s; color: %(caution)s; }
.eks-pill .eks-mono { font-family: %(font_mono)s; font-variant-numeric: tabular-nums; }

/* === Calculation tape === */
.eks-tape {
    position: relative;
    margin: 0 0 24px;
    background-color: %(sheet)s;
    background-image: repeating-linear-gradient(%(sheet)s 0 31px, %(grid)s 31px 32px);
    background-position: 0 54px;
    border: 1px solid %(border)s;
    border-radius: 4px;
    padding: 20px 22px 26px;
    box-shadow: 0 12px 32px rgba(27,36,51,0.06);
}
.eks-tape figcaption {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    height: 34px;
    color: %(text_primary)s;
}
.eks-tape-group {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: %(text_tertiary)s;
    line-height: 32px;
}
.eks-tape ol {
    list-style: none;
    margin: 0;
    padding: 0;
    font-family: %(font_mono)s;
    font-size: 13.5px;
    line-height: 32px;
    font-variant-numeric: tabular-nums;
    color: %(text_primary)s;
}
.eks-tape li {
    display: flex;
    align-items: baseline;
    gap: 4px;
    margin: 0;
    padding: 0;
    min-height: 32px;
}
.eks-tape-op { width: 20px; flex: 0 0 20px; color: %(text_tertiary)s; }
.eks-tape-label {
    flex: 1 1 auto;
    min-width: 0;
    overflow-wrap: anywhere;
    line-height: 32px;
}
.eks-tape-value { white-space: nowrap; }
.eks-tape-subtotal { border-top: 1px solid %(rule_strong)s; font-weight: 500; }
.eks-tape-subtotal .eks-tape-op,
.eks-tape-total .eks-tape-op { color: %(text_primary)s; }
.eks-tape-total {
    border-top: 1px solid %(rule_strong)s;
    border-bottom: 3px double %(rule_strong)s;
    font-weight: 500;
    background: %(marker)s;
}
.eks-tape-negative .eks-tape-value { color: %(negative)s; }
.eks-tape-unknown .eks-tape-value {
    color: %(brass)s;
    font-weight: 600;
    border-bottom: 1px dashed %(brass_line)s;
}
.eks-tape-caption {
    font-family: %(font_ui)s;
    font-size: 12px;
    line-height: 1.5;
    color: %(text_secondary)s;
    margin-top: 10px;
}
.eks-tape .eks-stamp {
    position: absolute;
    right: 18px;
    bottom: -14px;
    background: %(canvas)s;
}

/* === Stamp === */
.eks-stamp {
    display: inline-block;
    transform: rotate(-6deg);
    border: 2px solid %(brass)s;
    color: %(brass)s;
    border-radius: 4px;
    padding: 3px 10px;
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 2px;
    text-transform: uppercase;
    white-space: nowrap;
    animation: eks-stamp-in 180ms cubic-bezier(0.2, 0.8, 0.2, 1);
}
.eks-stamp--diff { border-color: %(negative)s; color: %(negative)s; }
@keyframes eks-stamp-in {
    from { transform: rotate(-6deg) scale(1.15); opacity: 0.4; }
    to { transform: rotate(-6deg) scale(1); opacity: 1; }
}
.eks-stamp-line {
    display: flex;
    align-items: center;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 8px 16px;
    padding: 4px 0 16px;
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
}

/* === Ledger and statement tables ===
   Header text in the label style with an ink underline; numeric cells
   right aligned in Plex Mono and never wrapped; subtotal: single rule
   above; total (tfoot): single rule above, double rule below. */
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
    color: %(text_primary)s;
}
.eks-statement caption {
    caption-side: top;
    text-align: left;
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    color: %(text_primary)s;
    padding: 0 0 8px;
}
.eks-statement th,
.eks-statement td {
    padding: 9px 12px;
    line-height: 1.4;
    text-align: left;
    font-weight: 400;
    border-bottom: 1px solid %(grid)s;
    vertical-align: baseline;
}
.eks-statement th:first-child, .eks-statement td:first-child { padding-left: 0; }
.eks-statement th:last-child, .eks-statement td:last-child { padding-right: 0; }
.eks-statement thead th {
    font-size: 12px;
    font-weight: 600;
    letter-spacing: 0.6px;
    text-transform: uppercase;
    color: %(text_secondary)s;
    border-bottom: 1px solid %(rule_strong)s;
}
.eks-statement .eks-num,
.eks-statement td.eks-num {
    text-align: right;
    white-space: nowrap;
    font-family: %(font_mono)s;
    font-variant-numeric: tabular-nums;
}
.eks-statement thead th.eks-num { font-family: %(font_ui)s; }
.eks-statement tbody th {
    padding-left: calc(var(--eks-indent, 0) * 16px);
}
.eks-statement-subtotal th,
.eks-statement-subtotal td {
    font-weight: 600;
    border-top: 1px solid %(rule_strong)s;
}
.eks-statement-total th,
.eks-statement-total td,
.eks-statement tfoot th,
.eks-statement tfoot td {
    font-weight: 600;
    border-top: 1px solid %(rule_strong)s;
    border-bottom: 3px double %(rule_strong)s;
}
.eks-statement-section th {
    padding-top: 16px;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: %(text_tertiary)s;
}
.eks-statement .eks-marker { background: %(marker)s; }
.eks-statement .eks-ib { color: %(text_tertiary)s; }
.eks-table-meta {
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_tertiary)s;
}
@media (max-width: 639.98px) {
    .eks-statement { min-width: 480px; }
}
/* Budget step 1 cost fields: two per row, one per row when narrow. */
.st-key-eks_bud_costs > div { flex: 1 1 130px !important; min-width: 0; }

/* === T account === */
.eks-taccount {
    display: flex;
    flex-wrap: wrap;
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 16px 20px 8px;
}
.eks-taccount-side { flex: 1 1 280px; min-width: 0; padding: 0 16px; }
.eks-taccount-side:first-child { padding-left: 0; }
.eks-taccount-side + .eks-taccount-side { border-left: 3px solid %(rule_strong)s; padding-right: 0; }
.eks-taccount-title {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    margin: 0 0 6px;
    color: %(text_primary)s;
}
.eks-taccount .eks-statement { margin: 0; }
.eks-taccount-diff {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    flex-wrap: wrap;
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
    padding: 12px 0 4px;
}
.eks-taccount-diff .eks-mono {
    font-family: %(font_mono)s;
    font-variant-numeric: tabular-nums;
    color: %(text_primary)s;
}
.eks-taccount-wrap { container-type: inline-size; }
.eks-taccount .eks-statement { font-size: 13px; }
@container (max-width: 699.98px) {
    .eks-taccount { flex-direction: column; }
    .eks-taccount-side + .eks-taccount-side {
        border-left: none;
        border-top: 3px solid %(rule_strong)s;
        padding: 12px 0 0;
        margin-top: 12px;
    }
    .eks-taccount-side { padding: 0; flex: 1 1 auto; }
}

/* === Carried values card === */
.eks-carried {
    background: %(sheet)s;
    border: 1px dashed %(brass_line)s;
    border-radius: 6px;
    padding: 14px 18px;
    margin: 0 0 16px;
}
.eks-carried-title {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    margin-bottom: 6px;
}
.eks-carried ul { list-style: none; margin: 0; padding: 0; }
.eks-carried li {
    display: flex;
    flex-wrap: wrap;
    gap: 4px 12px;
    align-items: baseline;
    padding: 6px 0;
    border-top: 1px solid %(grid)s;
    font-family: %(font_ui)s;
    font-size: 14px;
}
.eks-carried li:first-child { border-top: none; }
.eks-carried-label { flex: 1 1 160px; }
.eks-carried-value {
    font-family: %(font_mono)s;
    font-variant-numeric: tabular-nums;
    background: %(marker)s;
    padding: 0 6px;
    border-radius: 3px;
    white-space: nowrap;
}
.eks-carried-source { flex: 1 1 100%%; font-size: 12px; color: %(text_secondary)s; }

/* === Callout: tinted background, dark text in every tone === */
.eks-callout {
    font-family: %(font_ui)s;
    font-size: 15px;
    line-height: 1.6;
    color: %(text_primary)s;
    background: %(surface_muted)s;
    border-radius: 6px;
    padding: 14px 18px;
    margin: 0 0 16px;
}
.eks-callout--positive { background: %(positive_subtle)s; }
.eks-callout--negative { background: %(negative_subtle)s; }
.eks-callout--caution  { background: %(caution_subtle)s; }
.eks-callout--info     { background: %(primary_subtle)s; }
.eks-callout-title { font-weight: 600; margin-right: 4px; }
.eks-callout-glyph { margin-right: 6px; font-weight: 600; }
.eks-callout--positive .eks-callout-glyph { color: %(positive)s; }
.eks-callout--negative .eks-callout-glyph { color: %(negative)s; }
.eks-callout--caution .eks-callout-glyph  { color: %(caution)s; }
/* summary_box is a neutral callout. */
.eks-summary {
    font-family: %(font_ui)s;
    font-size: 15px;
    color: %(text_primary)s;
    background: %(surface_muted)s;
    padding: 14px 18px;
    margin-bottom: 24px;
    border-radius: 6px;
    line-height: 1.6;
}
/* Streamlit's own alerts on results get the same tinted, dark text look. */
div[data-testid="stAlertContainer"] { border-radius: 6px; }
div[data-testid="stAlertContainer"] p { color: %(text_primary)s; }

/* === Stacked bar (price split) === */
.eks-stack { display: flex; height: 40px; border-radius: 3px; overflow: hidden; margin: 8px 0 12px; }
.eks-stack > span { display: block; height: 100%%; }
.eks-legend { list-style: none; margin: 0; padding: 0; display: grid; gap: 4px; }
.eks-legend li {
    display: flex;
    gap: 8px;
    align-items: center;
    font-family: %(font_ui)s;
    font-size: 13px;
    color: %(text_primary)s;
}
.eks-legend i { width: 10px; height: 10px; flex: 0 0 10px; }
.eks-legend b {
    margin-left: auto;
    font-family: %(font_mono)s;
    font-weight: 500;
    font-variant-numeric: tabular-nums;
}
.eks-interpret {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 16px;
    font-family: %(font_ui)s;
    font-size: 14px;
    line-height: 1.55;
    color: %(text_primary)s;
    margin-top: 12px;
}
.eks-interpret-title { font-weight: 600; margin-bottom: 4px; }

/* === Status stepper (Budget) === */
div ol.eks-stepper {
    list-style: none;
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: 0;
    margin: 8px 0 20px 0;
    padding: 0;
    border: 1px solid %(border)s;
    border-radius: 6px;
    background: %(surface_muted)s;
    overflow: hidden;
}
ol.eks-stepper > li.eks-stepper-item {
    display: flex;
    align-items: flex-start;
    gap: 10px;
    min-width: 0;
    margin: 0;
    padding: 12px 14px;
    border-left: 1px solid %(border)s;
}
ol.eks-stepper > li.eks-stepper-item:first-child { border-left: none; }
.eks-stepper-item.is-current {
    background: %(sheet)s;
    box-shadow: inset 0 -3px 0 %(brass_line)s;
}
.eks-stepper-num {
    flex: 0 0 auto;
    font-family: %(font_mono)s;
    font-size: 12px;
    font-weight: 500;
    color: %(brass)s;
    padding-top: 2px;
}
.eks-stepper-body { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.eks-stepper-title {
    font-family: %(font_ui)s;
    font-size: 14px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-stepper-status {
    font-family: %(font_mono)s;
    font-size: 12.5px;
    font-variant-numeric: tabular-nums;
    color: %(text_secondary)s;
}
.eks-stepper-item.tone-positive .eks-stepper-status { color: %(positive)s; }
.eks-stepper-item.tone-negative .eks-stepper-status { color: %(negative)s; }
.eks-stepper-item.tone-caution  .eks-stepper-status { color: %(caution)s; }
.eks-stepper-glyph { margin-right: 4px; }
/* Stepper as real controls: one keyed row of buttons. */
.st-key-eks_stepper {
    gap: 0 !important;
    border: 1px solid %(border)s;
    border-radius: 6px;
    background: %(surface_muted)s;
    overflow: hidden;
}
.st-key-eks_stepper > div { flex: 1 1 150px !important; min-width: 0; }
.st-key-eks_stepper button {
    width: 100%%;
    min-height: 64px;
    border: none !important;
    border-left: 1px solid %(border)s !important;
    border-radius: 0 !important;
    background: transparent !important;
    justify-content: flex-start;
    text-align: left;
    padding: 10px 14px;
}
.st-key-eks_stepper > div:first-child button { border-left: none !important; }
.st-key-eks_stepper button p { font-size: 13px; line-height: 1.4; white-space: pre-line; }
.st-key-eks_stepper button[data-testid="stBaseButton-primary"] {
    background: %(sheet)s !important;
    color: %(text_primary)s !important;
    box-shadow: inset 0 -3px 0 %(brass_line)s;
}
.st-key-eks_stepper button[data-testid="stBaseButton-primary"] p { font-weight: 600; }

/* === Pipeline steps (legacy) === */
.eks-pipeline {
    display: flex;
    align-items: center;
    justify-content: center;
    gap: 0;
    margin: 24px 0;
    flex-wrap: wrap;
}
.eks-pipeline-step {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    min-width: 140px;
    padding: 14px 20px;
    text-align: center;
}
.eks-step-num {
    font-family: %(font_mono)s;
    font-size: 11px;
    color: %(brass)s;
    display: block;
    margin-bottom: 4px;
}
.eks-step-label {
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 600;
    color: %(text_primary)s;
}
.eks-pipeline-arrow { font-size: 18px; color: %(brass)s; padding: 0 8px; }

/* === Stat strip (quiet inline row) === */
.eks-stat-strip { display: flex; flex-wrap: wrap; gap: 8px 40px; margin: 0 0 24px 0; padding: 0 4px; }
.eks-stat-cell { min-width: 0; }
.eks-stat-value {
    font-family: %(font_serif)s;
    font-size: 20px;
    font-weight: 500;
    font-variant-numeric: tabular-nums lining-nums;
    color: %(text_primary)s;
    display: inline;
    margin-right: 8px;
}
.eks-stat-label { font-family: %(font_ui)s; font-size: 12px; color: %(text_tertiary)s; display: inline; }

/* === Investering components: probability meter === */
.eks-meter {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 18px 20px;
    margin: 8px 0 16px;
}
.eks-meter-head { display: flex; align-items: baseline; flex-wrap: wrap; gap: 4px 12px; }
.eks-meter-value {
    font-family: %(font_serif)s;
    font-size: 40px;
    font-weight: 500;
    line-height: 1.1;
    font-variant-numeric: tabular-nums lining-nums;
    white-space: nowrap;
    color: %(text_primary)s;
}
.eks-meter-track {
    height: 8px;
    border-radius: 999px;
    background: %(surface_muted)s;
    overflow: hidden;
    margin: 12px 0 8px;
}
.eks-meter-fill { height: 100%%; border-radius: 999px; }
.eks-meter--positive .eks-meter-fill { background: %(positive)s; }
.eks-meter--caution .eks-meter-fill  { background: %(caution)s; }
.eks-meter--negative .eks-meter-fill { background: %(negative)s; }
.eks-meter-label { font-family: %(font_ui)s; font-size: 13px; color: %(text_secondary)s; }

/* === Investering components: base values (carried from another tab) === */
.eks-base-values { display: flex; flex-wrap: wrap; gap: 6px 24px; margin: 0; }
.eks-base-values > div { min-width: 0; }
.eks-base-values dt {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: %(text_tertiary)s;
}
.eks-base-values dd {
    margin: 2px 0 0;
    font-family: %(font_mono)s;
    font-size: 15px;
    font-variant-numeric: tabular-nums;
    white-space: nowrap;
    color: %(text_primary)s;
    background: %(marker)s;
    padding: 0 6px;
    border-radius: 3px;
    display: inline-block;
}

/* === Landing page === */
.eks-hero { margin: 8px 0 24px; }
.eks-hero h1 {
    font-family: %(font_serif)s;
    font-size: 54px;
    line-height: 1.06;
    font-weight: 500;
    letter-spacing: -0.8px;
    color: %(text_primary)s;
    margin: 8px 0 16px 0;
    padding: 0;
}
.eks-lead {
    font-family: %(font_ui)s;
    font-size: 17px;
    line-height: 1.6;
    color: %(text_secondary)s;
    max-width: 620px;
}
@media (max-width: 767.98px) {
    .eks-hero h1 { font-size: 36px; }
}
.eks-proof {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    border-top: 3px double %(rule_strong)s;
    border-bottom: 1px solid %(border)s;
    margin: 32px 0;
}
.eks-proof > div { padding: 16px; border-left: 1px solid %(border)s; min-width: 0; }
.eks-proof > div:first-child { border-left: none; padding-left: 0; }
.eks-proof b {
    display: block;
    font-family: %(font_serif)s;
    font-size: 32px;
    font-weight: 500;
    font-variant-numeric: tabular-nums lining-nums;
    color: %(text_primary)s;
}
.eks-proof span { font-family: %(font_ui)s; font-size: 13px; color: %(text_secondary)s; }
@media (max-width: 767.98px) {
    .eks-proof { grid-template-columns: repeat(2, minmax(0, 1fr)); }
    .eks-proof > div:nth-child(3) { border-left: none; padding-left: 0; }
    .eks-proof > div:nth-child(n+3) { border-top: 1px solid %(border)s; }
}
.eks-cycle { position: relative; margin: 8px 0 8px; }
.eks-cycle-grid {
    display: grid;
    grid-template-columns: repeat(4, minmax(0, 1fr));
    gap: 16px;
}
@media (max-width: 899.98px) { .eks-cycle-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 539.98px) { .eks-cycle-grid { grid-template-columns: minmax(0, 1fr); } }
a.eks-card, div.eks-card {
    display: flex;
    flex-direction: column;
    gap: 8px;
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 20px;
    text-decoration: none;
    color: %(text_primary)s;
    min-height: 100%%;
    box-sizing: border-box;
}
a.eks-card:hover { border-color: %(primary)s; }
a.eks-card:hover .eks-card-title { color: %(brass)s; }
.eks-card-role {
    font-family: %(font_mono)s;
    font-size: 12px;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: %(brass)s;
    display: block;
}
.eks-card-title {
    font-family: %(font_serif)s;
    font-size: 22px;
    font-weight: 600;
    color: %(text_primary)s;
    margin: 0;
    line-height: 1.25;
    overflow-wrap: break-word;
}
.eks-card-desc {
    font-family: %(font_ui)s;
    font-size: 14px;
    line-height: 1.55;
    color: %(text_secondary)s;
    margin: 0;
    overflow-wrap: break-word;
}
.eks-card-link { font-family: %(font_ui)s; font-size: 13px; font-weight: 600; margin-top: auto; }
.eks-return {
    margin: 12px 0 0;
    padding: 12px 16px 0;
    border-top: 1px dashed %(brass_line)s;
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
    position: relative;
}
.eks-return::before {
    content: "↺";
    color: %(brass)s;
    margin-right: 8px;
    font-weight: 600;
}
.eks-card--ink {
    background: %(rule_strong)s !important;
    border-color: %(rule_strong)s !important;
}
.eks-card--ink .eks-card-title, .eks-card--ink .eks-card-desc, .eks-card--ink .eks-card-link {
    color: %(canvas)s;
}
.eks-card--ink .eks-card-role { color: %(brass_line)s; }
/* Home: keyed containers are the cards, the page link sits inside. */
div[class*="st-key-eks_mc_"] {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 20px;
    gap: 10px;
    height: 100%%;
    min-height: 188px;
}
div[class*="st-key-eks_mc_"]:hover { border-color: %(primary)s; }
div[class*="st-key-eks_mc_"] .eks-card { border: none; padding: 0; background: transparent; min-height: 0; }
div[class*="st-key-eks_mc_"] div[data-testid="stPageLink"] a { padding-left: 0; }
div[class*="st-key-eks_mc_"] div[data-testid="stPageLink"] p { font-weight: 600; font-size: 14px; }
div.st-key-eks_mc_quiz { background: %(rule_strong)s; border-color: %(rule_strong)s; }
.st-key-eks_mc_quiz .eks-card { background: transparent !important; }
div.st-key-eks_mc_quiz div[data-testid="stPageLink"] a {
    background: %(canvas)s;
    border-radius: 6px;
    padding: 0 18px;
    min-height: 44px;
    width: fit-content;
}
div.st-key-eks_mc_quiz div[data-testid="stPageLink"] p { color: %(text_primary)s; }
.st-key-eks_hero_cta div[data-testid="stPageLink"] a {
    min-height: 48px;
    padding: 0 22px;
    border-radius: 6px;
    border: 1px solid %(primary)s;
}
.st-key-eks_hero_cta div[data-testid="stPageLink"] p { font-size: 15px; font-weight: 500; }
.st-key-eks_hero_cta > div:first-child div[data-testid="stPageLink"] a { background: %(primary)s; }
.st-key-eks_hero_cta > div:first-child div[data-testid="stPageLink"] p { color: %(canvas)s; }
.st-key-eks_hero_cta > div:first-child div[data-testid="stPageLink"] a:hover {
    background: color-mix(in srgb, %(primary)s 92%%, white);
}
.st-key-eks_hero_cta div[data-testid="stPageLink"] a:hover { background: %(surface_muted)s; }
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
.eks-steps li::marker { font-family: %(font_mono)s; color: %(brass)s; }

/* === Module footer: previous and next === */
.eks-modnav {
    display: flex;
    justify-content: space-between;
    gap: 16px;
    flex-wrap: wrap;
    border-top: 1px solid %(rule_strong)s;
    margin-top: 40px;
    padding-top: 16px;
}
.eks-modnav a {
    display: flex;
    flex-direction: column;
    gap: 2px;
    min-height: 44px;
    text-decoration: none;
    color: %(text_primary)s;
    font-family: %(font_serif)s;
    font-size: 20px;
    font-weight: 600;
}
.eks-modnav a span {
    font-family: %(font_mono)s;
    font-size: 12px;
    font-weight: 500;
    color: %(brass)s;
    letter-spacing: 1px;
}
.eks-modnav a:hover { color: %(brass)s; }
.eks-modnav a.eks-next { text-align: right; margin-left: auto; }

/* === Inline info tooltip (hover badge) === */
.eks-tip {
    position: relative;
    display: inline-flex;
    align-items: center;
    gap: 8px;
    margin: 0 0 20px 0;
    font-family: %(font_ui)s;
    font-size: 13px;
    font-weight: 600;
    color: %(text_secondary)s;
    cursor: help;
    min-height: 24px;
}
.eks-tip-badge {
    font-family: %(font_mono)s;
    font-size: 11.5px;
    font-weight: 600;
    color: %(primary)s;
    background: %(sheet)s;
    border: 1px solid %(border_strong)s;
    border-radius: 999px;
    width: 18px;
    height: 18px;
    display: inline-flex;
    align-items: center;
    justify-content: center;
    flex: 0 0 auto;
    outline: 3px solid transparent;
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
    background: %(rule_strong)s;
    color: %(canvas)s;
    font-size: 13px;
    font-weight: 400;
    line-height: 1.6;
    padding: 12px 15px;
    border-radius: 6px;
    box-shadow: 0 12px 32px rgba(27,36,51,0.06);
    transition: opacity 0.15s ease;
    pointer-events: none;
}
.eks-tip:hover .eks-tip-text,
.eks-tip:focus-within .eks-tip-text { visibility: visible; opacity: 1; }

/* === Footer === */
.eks-footer {
    display: flex;
    flex-wrap: wrap;
    gap: 6px 16px;
    justify-content: center;
    align-items: center;
    padding: 20px 0 8px 0;
    margin-top: 32px;
    border-top: 1px solid %(border)s;
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(text_tertiary)s;
}
.eks-footer a { color: %(text_secondary)s; }
.eks-footer-label {
    font-family: %(font_ui)s;
    font-size: 12px;
    color: %(text_tertiary)s;
}
.eks-footer-version {
    font-family: %(font_mono)s;
    font-size: 12px;
    color: %(text_tertiary)s;
}

/* === Explanation status messages === */
.eks-offline-badge {
    font-family: %(font_ui)s;
    font-size: 12px;
    font-weight: 600;
    color: %(text_primary)s;
    background: %(caution_subtle)s;
    padding: 4px 12px;
    border-radius: 4px;
    display: inline-block;
    margin-bottom: 8px;
}
.eks-grounding-warn {
    font-family: %(font_ui)s;
    font-size: 13px;
    line-height: 1.5;
    color: %(text_primary)s;
    background: %(caution_subtle)s;
    padding: 6px 12px;
    border-radius: 6px;
    display: inline-block;
    margin-top: 8px;
}

/* === Company card (page_blocks.render_scenario_info) === */
.eks-company-card { font-family: %(font_ui)s; padding-top: 4px; }
.eks-company-card .eks-company-name {
    font-family: %(font_serif)s;
    font-size: 18px;
    font-weight: 600;
    color: %(text_primary)s;
    margin-bottom: 2px;
}
.eks-company-card .eks-company-desc {
    font-size: 13px;
    line-height: 1.5;
    color: %(text_secondary)s;
    -webkit-line-clamp: unset;
}
.eks-company-eyebrow {
    font-family: %(font_mono)s;
    font-size: 11px;
    letter-spacing: 1px;
    text-transform: uppercase;
    color: %(brass)s;
    margin-bottom: 2px;
}
.eks-company-facts {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(190px, 1fr));
    gap: 10px 20px;
    margin: 10px 0 0;
}
.eks-company-facts div { min-width: 0; }
.eks-company-facts dt { font-size: 11px; font-weight: 600; color: %(text_secondary)s; margin: 0; }
.eks-company-facts dd {
    font-size: 13px;
    line-height: 1.45;
    color: %(text_primary)s;
    margin: 2px 0 0;
    overflow-wrap: anywhere;
}
.eks-company-project { font-size: 13px; line-height: 1.5; color: %(text_secondary)s; margin-top: 10px; }

/* === Table with in-cell bars (utils.tables.bar_table_html) === */
.eks-bartable .tone-positive { color: %(positive)s; }
.eks-bartable .tone-negative { color: %(negative)s; }
.eks-bartable-barcol { width: 28%%; min-width: 96px; }
.eks-bartable-bar { display: block; height: 7px; border-radius: 2px; margin: 2px 0; }
.eks-bartable-ib { background: %(reference)s; }
.eks-bartable-ub { background: %(primary)s; }

/* === Formula chain (legacy markup, kept for old callers) === */
.eks-chain { font-family: %(font_ui)s; margin: 4px 0 16px; }
.eks-chain-caption { font-size: 12px; color: %(text_secondary)s; }

/* === Kunskapstest (quiz card) === */
.eks-quiz-card {
    background: %(sheet)s;
    border: 1px solid %(border)s;
    border-radius: 6px;
    padding: 24px;
    margin: 16px 0;
}
.eks-quiz-badges { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 16px; }
.eks-quiz-badge {
    font-family: %(font_mono)s;
    font-size: 11px;
    letter-spacing: 0.8px;
    color: %(brass)s;
    background: %(surface_muted)s;
    border: 1px solid %(border)s;
    padding: 4px 12px;
    border-radius: 20px;
    text-transform: uppercase;
}
.eks-quiz-badge.diff-latt, .eks-quiz-badge.diff-medel, .eks-quiz-badge.diff-svar {
    color: %(text_primary)s;
}
.eks-quiz-scenario {
    font-family: %(font_ui)s;
    font-size: 14px;
    color: %(text_secondary)s;
    background: %(surface_muted)s;
    padding: 12px 16px;
    border-radius: 4px;
    margin-bottom: 16px;
    line-height: 1.55;
}
.eks-quiz-question {
    font-family: %(font_serif)s;
    font-size: 22px;
    font-weight: 500;
    color: %(text_primary)s;
    line-height: 1.35;
    margin-bottom: 16px;
}
.eks-quiz-given {
    background: %(surface_muted)s;
    border-radius: 4px;
    padding: 12px 16px;
    margin-bottom: 16px;
}
.eks-quiz-given-title {
    font-family: %(font_ui)s;
    font-size: 11px;
    font-weight: 600;
    letter-spacing: 1.2px;
    text-transform: uppercase;
    color: %(text_tertiary)s;
    margin-bottom: 8px;
}
.eks-quiz-given ul {
    margin: 0;
    padding-left: 18px;
    font-family: %(font_mono)s;
    font-variant-numeric: tabular-nums;
    font-size: 13.5px;
    color: %(text_primary)s;
}
.eks-quiz-given li { margin: 2px 0; }
.eks-quiz-chip {
    display: inline-block;
    font-family: %(font_mono)s;
    font-variant-numeric: tabular-nums;
    font-size: 11px;
    color: %(text_tertiary)s;
    background: %(surface_muted)s;
    border: 1px solid %(border)s;
    padding: 2px 8px;
    border-radius: 20px;
}
/* Answer options as full width selectable cards, at least 48 px high. */
.st-key-quiz_answers div[data-testid="stRadioGroup"] { display: grid; gap: 8px; width: 100%%; }
.st-key-quiz_answers label[data-testid="stRadioOption"] {
    width: 100%%;
    min-height: 48px;
    padding: 10px 14px;
    margin: 0;
    background: %(sheet)s;
    border: 1px solid %(border_strong)s;
    border-radius: 6px;
    align-items: center;
}
.st-key-quiz_answers label[data-testid="stRadioOption"][data-selected="true"] {
    border-color: %(primary)s;
    box-shadow: 0 0 0 3px %(primary_subtle)s;
}

/* === Mobile order: verdict first ===
   On phones the Rapport column comes before the Underlag column. */
@media (max-width: 767.98px) {
    div[data-testid="stHorizontalBlock"]:has(div[class*="st-key-underlag"]) {
        flex-direction: column-reverse;
    }
}

/* iOS Safari links long digit groups as phone numbers; figures stay text. */
a[href^="tel:"] {
    color: inherit !important;
    text-decoration: none !important;
    pointer-events: none;
}

/* === Accessibility === */
.eks-tip:focus-visible,
div[data-testid="stPageLink"] a:focus-visible,
[class^="eks-"][tabindex]:focus-visible,
[class*=" eks-"][tabindex]:focus-visible,
a[class^="eks-"]:focus-visible,
.eks-modnav a:focus-visible,
button:focus-visible,
input:focus-visible,
div[data-testid="stTab"]:focus-visible {
    outline: 3px solid %(focus_ring)s;
    outline-offset: 2px;
    border-radius: 3px;
}
.eks-sr-only {
    position: absolute;
    width: 1px;
    height: 1px;
    padding: 0;
    margin: -1px;
    overflow: hidden;
    clip: rect(0, 0, 0, 0);
    white-space: nowrap;
    border: 0;
}
@media (prefers-reduced-motion: reduce) {
    .eks-tip-text { transition: none; }
    .eks-kpi-value, .eks-stamp { animation: none; }
    .eks-field-changed div[data-testid="stNumberInputContainer"] { animation: none; }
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
        "if (!document.querySelector('meta[name=format-detection]')) {"
        "  var m = document.createElement('meta');"
        "  m.name = 'format-detection'; m.content = 'telephone=no';"
        "  document.head.appendChild(m);"
        "}"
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
    # Visible negatives use the typographic minus (U+2212); the title
    # attribute keeps the plain value so page text search still finds it.
    if num.startswith("-") and num != "-":
        num = "−" + num[1:]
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
    st.html(kpi_row_html(cards, sizes))


def kpi_row_html(cards: list[str], sizes: Sequence[float] | None = None) -> str:
    """The huvudtal row: double rule above, hairline below, hairlines between.

    Wrapped in ``aria-live="polite"`` so a screen reader hears a changed
    result. ``sizes`` are relative column widths (fr units).
    """
    if sizes is not None and len(sizes) != len(cards):
        raise ValueError("sizes must have one entry per card")
    if sizes is not None:
        cols = " ".join(f"minmax(0, {float(s):g}fr)" for s in sizes)
        style = f"grid-template-columns: {cols}"
    else:
        style = f"--eks-cols: {max(len(cards), 1)}"
    label = html.escape(t("Huvudtal"), quote=True)
    return (
        f'<div class="eks-kpi-row" style="{style}" role="group" aria-label="{label}" '
        f'aria-live="polite">{"".join(cards)}</div>'
    )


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


_STEP_STATE_WORDS: dict[str, tuple[str, str]] = {
    "positive": ("✓", "Klar"),
    "neutral": ("✓", "Klar"),
    "negative": ("✕", "Kontrollera"),
    "caution": ("!", "Kontrollera"),
}


def stepper_controls(
    items: list[dict[str, str]], state_key: str, *, key: str = "eks_stepper"
) -> int:
    """The status stepper as real controls; returns the current step (1 based).

    One button per step: number and state ("1 ✓ Klar", "3 · Pågår"), the
    title and the one line status figure. A click stores the step in
    ``st.session_state[state_key]``. The current step is the primary
    button, drawn white with a brass underline by the CSS.
    """
    current = int(st.session_state.get(state_key, 1) or 1)
    current = min(max(current, 1), max(len(items), 1))

    def _go(step: int) -> None:
        st.session_state[state_key] = step

    row = st.container(horizontal=True, gap=None, key=key)
    for i, item in enumerate(items, start=1):
        tone = item.get("tone", "neutral")
        if i == current:
            state = f"· {t('Pågår')}"
        else:
            glyph, word = _STEP_STATE_WORDS.get(tone, _STEP_STATE_WORDS["neutral"])
            state = f"{glyph} {t(word)}"
        label = f"{i} {state}\n{item.get('title', '')}\n{item.get('status', '')}"
        row.button(
            label,
            key=f"{key}_{i}",
            type="primary" if i == current else "secondary",
            on_click=_go,
            args=(i,),
            help=t("Steg {0}: {1}, {2}", i, item.get("title", ""), item.get("status", "")),
        )
    return current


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
    """Neutral callout with a contextual summary (tinted, dark text)."""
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
    """Page footer: product name, version, release date and links."""
    label = t("Uppdaterad {0}", updated) if updated else "Ekonomistyrning"
    links = (
        f'<a href="Integritet" target="_self">{html.escape(t("Integritet"))}</a>'
        f'<a href="{REPO_URL}/blob/main/docs/METHODOLOGY.md" target="_blank" '
        f'rel="noopener">{html.escape(t("Metod"))}</a>'
        f'<span>{html.escape(t("Alla exempelföretag är fiktiva"))}</span>'
    )
    return (
        f'<div class="eks-footer">'
        f'<span class="eks-footer-label">Ekonomistyrning · {label}</span>'
        f'<span class="eks-footer-version">v{version}</span>'
        f"{links}"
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
# Huvudboken components: tape, ledger table, T account, stamp, chips
# ---------------------------------------------------------------------------

TapeKind = str  # "item" | "subtotal" | "total"
_TAPE_KINDS = ("item", "subtotal", "total")


def _stamp_markup(text: str, tone: str) -> str:
    cls = "eks-stamp eks-stamp--diff" if tone == "diff" else "eks-stamp"
    label = html.escape(text, quote=True)
    return f'<span class="{cls}" role="img" aria-label="{label}">{html.escape(text.upper())}</span>'


def stamp(text: str, tone: str = "ok") -> str:
    """Reconciliation stamp ("AVSTÄMT", "I BALANS", "DIFFERENS 1 200 KR").

    Brass when the check passes; ``tone="diff"`` draws it in the negative
    colour. Show at most one per view, and only where the app reconciles.
    """
    return _stamp_markup(text, tone)


def calc_tape(
    rows: Sequence[tuple[str, str, str, str]],
    stamp: str | None = None,
    *,
    title: str | None = None,
    caption: str = "",
    stamp_tone: str = "ok",
) -> str:
    """Calculation tape: step by step sums in the style of an adding machine.

    Each row is ``(op, label, value, kind)``: ``op`` is "+", "−", "×", "="
    or ""; ``kind`` is "item", "subtotal" (single rule above) or "total"
    (single rule above, double rule below, marker fill). A row whose kind
    starts with "group:" is a small uppercase group label instead. All text
    is escaped. ``stamp`` adds a reconciliation stamp at the bottom right.
    """
    heading = title if title is not None else t("Kalkylremsa")
    items: list[str] = []
    for op, label, value, kind in rows:
        if kind.startswith("group"):
            items.append(f'<li class="eks-tape-group">{html.escape(label)}</li>')
            continue
        base, _, flag = kind.partition("-")
        base = base if base in _TAPE_KINDS else "item"
        cls = f"eks-tape-{base}" + (f" eks-tape-{flag}" if flag in ("negative", "unknown") else "")
        op_text = html.escape(op) if op else "&nbsp;"
        items.append(
            f'<li class="{cls}"><span class="eks-tape-op" aria-hidden="true">{op_text}</span>'
            f'<span class="eks-tape-label">{html.escape(label)}</span>'
            f'<span class="eks-tape-value">{html.escape(value)}</span></li>'
        )
    stamp_html = _stamp_markup(stamp, stamp_tone) if stamp else ""
    caption_html = f'<div class="eks-tape-caption">{html.escape(caption)}</div>' if caption else ""
    return (
        f'<figure class="eks-tape" aria-label="{html.escape(heading, quote=True)}">'
        f"<figcaption>{html.escape(heading)}</figcaption>"
        f'<ol>{"".join(items)}</ol>{caption_html}{stamp_html}</figure>'
    )


class SafeHTML(str):
    """Component HTML built by this module (a chip), inserted without escaping."""


def _ledger_cell(value: object) -> str:
    if value is None or value == "":
        return '<td class="eks-num"></td>'
    if isinstance(value, SafeHTML):
        return f'<td class="eks-num">{value}</td>'
    return f'<td class="eks-num">{html.escape(str(value))}</td>'


def ledger_table(
    columns: Sequence[str],
    rows: Sequence[Sequence[object]],
    subtotal_rows: Sequence[int] = (),
    total_row: Sequence[object] | None = None,
    caption: str = "",
    *,
    marked: Sequence[tuple[int, int]] = (),
    meta: str = "",
    hide_caption: bool = False,
) -> str:
    """Read only financial table with ledger rules.

    ``columns`` are the header texts (label column first). Each row is the
    row label followed by pre-formatted cell texts. Rows whose index is in
    ``subtotal_rows`` get a single rule above; ``total_row`` goes in a
    ``tfoot`` with a single rule above and a double rule below. ``marked``
    lists (row, column) cells to highlight with the marker (values carried
    from another step); column 1 is the first value column. All text is
    escaped.
    """
    head = "".join(
        f'<th scope="col"{" class=\"eks-num\"" if i else ""}>{html.escape(c)}</th>'
        for i, c in enumerate(columns)
    )
    marks = set(marked)
    body: list[str] = []
    for r, row in enumerate(rows):
        label, *cells = row
        tds = []
        for c, value in enumerate(cells, start=1):
            td = _ledger_cell(value)
            if (r, c) in marks:
                td = td.replace('class="eks-num"', 'class="eks-num eks-marker"', 1)
            tds.append(td)
        cls = ' class="eks-statement-subtotal"' if r in subtotal_rows else ""
        body.append(f'<tr{cls}><th scope="row">{html.escape(str(label))}</th>{"".join(tds)}</tr>')
    foot = ""
    if total_row is not None:
        label, *cells = total_row
        foot = (
            f'<tfoot><tr><th scope="row">{html.escape(str(label))}</th>'
            f'{"".join(_ledger_cell(v) for v in cells)}</tr></tfoot>'
        )
    cap_cls = ' class="eks-sr-only"' if hide_caption else ""
    cap = f"<caption{cap_cls}>{html.escape(caption)}</caption>" if caption else ""
    meta_html = f'<div class="eks-table-meta">{html.escape(meta)}</div>' if meta else ""
    region = html.escape(caption or t("Finansiell rapport"), quote=True)
    return (
        f'{meta_html}<div class="eks-statement-wrap" role="region" aria-label="{region}" tabindex="0">'
        f'<table class="eks-statement">{cap}<thead><tr>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody>{foot}</table></div>'
    )


def t_account(
    left_title: str,
    left_rows: Sequence[Sequence[object]],
    right_title: str,
    right_rows: Sequence[Sequence[object]],
    columns: Sequence[str],
    left_total: Sequence[object],
    right_total: Sequence[object],
    *,
    difference: float | None = None,
    difference_text: str = "",
    left_marked: Sequence[tuple[int, int]] = (),
    right_marked: Sequence[tuple[int, int]] = (),
    stamp_html: str = "",
) -> str:
    """T account: two ledger tables side by side that must agree.

    A 3 px ink centre line separates the sides; the shorter side is padded
    with empty rows so the totals share one baseline. Each table has a
    visually hidden caption. ``difference`` (kronor) adds a line under the
    account, with a check mark when it is 0 kr; ``difference_text`` is its
    formatted amount. ``stamp_html`` (see :func:`stamp`) goes on that line.
    """
    n = max(len(left_rows), len(right_rows))
    blank = [""] * len(columns)
    pad_l = list(left_rows) + [blank] * (n - len(left_rows))
    pad_r = list(right_rows) + [blank] * (n - len(right_rows))
    side = '<div class="eks-taccount-side"><div class="eks-taccount-title" aria-hidden="true">{0}</div>{1}</div>'
    left = side.format(
        html.escape(left_title),
        ledger_table(columns, pad_l, total_row=left_total, caption=left_title,
                     marked=left_marked, hide_caption=True),
    )
    right = side.format(
        html.escape(right_title),
        ledger_table(columns, pad_r, total_row=right_total, caption=right_title,
                     marked=right_marked, hide_caption=True),
    )
    diff_html = ""
    if difference is not None or stamp_html:
        ok = difference is not None and abs(difference) < 0.5
        glyph = '<span aria-hidden="true">✓</span> ' if ok else ""
        diff_html = (
            '<div class="eks-taccount-diff">'
            f'<span>{glyph}{html.escape(t("Differens"))} '
            f'<span class="eks-mono">{html.escape(difference_text)}</span></span>'
            f"{stamp_html}</div>"
        )
    return f'<div class="eks-taccount-wrap"><div class="eks-taccount">{left}{right}</div>{diff_html}</div>'


def variance_chip(amount: float, direction: str | None = None, *, decimals: int = 0) -> str:
    """Variance chip: always amount, glyph and word.

    "+23 400 kr ▲ Ofördelaktig", "−4 840 kr ▼ Fördelaktig" or "0 kr Ingen
    avvikelse". A cost variance (actual minus standard) above zero is
    unfavourable. ``direction`` overrides the reading: "favourable" or
    "unfavourable".
    """
    from utils.formatting import format_signed_sek, variance_status

    word, tone = variance_status(amount)
    if direction == "favourable" and amount != 0:
        word, tone = "Fördelaktig", "positive"
    elif direction == "unfavourable" and amount != 0:
        word, tone = "Ofördelaktig", "negative"
    if round(amount, decimals) == 0:
        text, glyph = "0 kr", ""
    else:
        text = format_signed_sek(amount, decimals)
        glyph = "▲" if amount > 0 else "▼"
    glyph_html = f'<span aria-hidden="true">{glyph}</span>' if glyph else ""
    return SafeHTML(
        f'<span class="eks-pill eks-pill--{tone}">'
        f'<span class="eks-mono">{html.escape(text)}</span>{glyph_html}{html.escape(t(word))}</span>'
    )


_CALLOUT_GLYPHS = {"positive": "✓", "negative": "✕", "caution": "!", "info": "i", "neutral": ""}


def callout(tone: str, title: str, body: str) -> str:
    """Result callout: tinted background, dark text, bold lead phrase.

    ``tone`` is 'positive' | 'negative' | 'caution' | 'info' | 'neutral'.
    Title and body are escaped. Never red text on red.
    """
    tone = tone if tone in _CALLOUT_GLYPHS else "neutral"
    glyph = _CALLOUT_GLYPHS[tone]
    glyph_html = f'<span class="eks-callout-glyph" aria-hidden="true">{glyph}</span>' if glyph else ""
    title_html = f'<span class="eks-callout-title">{html.escape(title)}</span>' if title else ""
    role = ' role="status"'
    return f'<div class="eks-callout eks-callout--{tone}"{role}>{glyph_html}{title_html}{html.escape(body)}</div>'


def stacked_bar(parts: Sequence[tuple[str, float, str]], *, label: str) -> str:
    """One stacked bar with a one column legend (shares in percent).

    ``parts`` are (name, amount, colour). ``label`` is the bar's spoken
    summary. Shares are computed from the amounts.
    """
    from utils.formatting import format_percent

    total = sum(max(v, 0.0) for _, v, _ in parts) or 1.0
    bar = "".join(
        f'<span style="width:{max(v, 0.0) / total * 100:.2f}%;background:{c}"></span>'
        for _, v, c in parts
    )
    legend = "".join(
        f'<li><i style="background:{c}" aria-hidden="true"></i>{html.escape(n)}'
        f"<b>{html.escape(format_percent(max(v, 0.0) / total))}</b></li>"
        for n, v, c in parts
    )
    return (
        f'<div class="eks-stack" role="img" aria-label="{html.escape(label, quote=True)}">{bar}</div>'
        f'<ul class="eks-legend">{legend}</ul>'
    )


def carried_values_html(items: Sequence[tuple[str, str, str]], title: str | None = None) -> str:
    """Card "Hämtat från tidigare steg": value, source step and destination.

    ``items`` are (label, formatted value, "Från steg 1, till Kassa").
    """
    heading = title if title is not None else t("Hämtat från tidigare steg")
    rows = "".join(
        f'<li><span class="eks-carried-label">{html.escape(label)}</span>'
        f'<span class="eks-carried-value">{html.escape(value)}</span>'
        f'<span class="eks-carried-source">{html.escape(source)}</span></li>'
        for label, value, source in items
    )
    return f'<div class="eks-carried"><div class="eks-carried-title">{html.escape(heading)}</div><ul>{rows}</ul></div>'


# Module cycle for the footer links: (key, number, label, page file).
MODULES: tuple[tuple[str, str, str, str], ...] = (
    ("kalkyl", "01", "Kalkylering", "pages/1_Kalkyl.py"),
    ("investering", "02", "Investering", "pages/2_Investering.py"),
    ("budget", "03", "Budget", "pages/3_Budget.py"),
    ("standardkostnad", "04", "Avvikelseanalys", "pages/4_Standardkostnadsanalys.py"),
    ("quiz", "05", "Kunskapstest", "pages/5_Kunskapstest.py"),
)


def module_footer(current: str) -> None:
    """Previous and next links to the neighbouring modules in the cycle."""
    keys = [m[0] for m in MODULES]
    if current not in keys:
        return
    i = keys.index(current)
    prev_m = MODULES[i - 1] if i > 0 else None
    next_m = MODULES[i + 1] if i < len(MODULES) - 1 else MODULES[0]
    row = st.container(horizontal=True, horizontal_alignment="distribute", key="eks_modnav")
    with row:
        if prev_m is not None:
            st.page_link(prev_m[3], label=f"← {prev_m[1]} · {t(prev_m[2])}")
        if next_m is not None:
            st.page_link(next_m[3], label=f"{next_m[1]} · {t(next_m[2])} →")


def amount_caption(value: float, unit: str = "kr") -> str:
    """'= 1 000 000 kr' under an input of 10 000 or more (Swedish format)."""
    from utils.formatting import format_number

    decimals = 0 if float(value).is_integer() else 2
    return f"= {format_number(value, decimals)} {unit}"


def show_amount_caption(value: float, unit: str = "kr", threshold: float = 10_000) -> None:
    """Render :func:`amount_caption` under an input when the value is large."""
    if abs(value) >= threshold:
        st.html(f'<div class="eks-amount-caption" aria-hidden="true">{html.escape(amount_caption(value, unit))}</div>')


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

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


# Binder navigation: (key, label, page file). The two digit numbers are
# drawn by the CSS (.st-key-eks_nav_<key> a::before); a hairline separates
# the cycle from the test.
_NAV_ITEMS: tuple[tuple[str, str, str], ...] = (
    ("hem", "Översikt", "pages/0_Hem.py"),
    ("kalkyl", "Kalkylering", "pages/1_Kalkyl.py"),
    ("investering", "Investering", "pages/2_Investering.py"),
    ("budget", "Budget", "pages/3_Budget.py"),
    ("standardkostnad", "Avvikelseanalys", "pages/4_Standardkostnadsanalys.py"),
    ("quiz", "Kunskapstest", "pages/5_Kunskapstest.py"),
)


def _nav_link(key: str, label: str, path: str, active: bool) -> None:
    with st.container(key=f"eks_nav_{key}", gap=None):
        if active:
            # Streamlit's own current-page styling cannot be targeted from
            # CSS; this wrapper carries the .st-key-eks_nav_active hook.
            with st.container(key="eks_nav_active", gap=None):
                st.page_link(path, label=t(label), help=t(label), width="stretch")
        else:
            st.page_link(path, label=t(label), help=t(label), width="stretch")


def render_sidebar(active_page: str) -> None:
    """Render the binder sidebar: brand, numbered navigation, settings.

    Order: brand, 00 to 04 (the cycle), a hairline, 05 Kunskapstest, the
    current company, then language and theme as two compact segmented rows
    and a link to the privacy page.

    Args:
        active_page: One of 'hem', 'kalkyl', 'investering', 'budget',
                     'standardkostnad', 'quiz', 'integritet'. Marks the
                     current page link with the ``eks_nav_active`` hook.
    """
    with st.sidebar:
        set_document_lang()
        st.html(
            '<div class="eks-sidebar-brand">'
            '<span class="eks-brand-title">Ekonomistyrning</span>'
            f'<span class="eks-brand-sub">{html.escape(t("Övningsmiljö med dina egna siffror"))}</span>'
            "</div>"
        )
        with st.container(key="eks_nav", gap=None):
            for key, label, path in _NAV_ITEMS:
                if key == "quiz":
                    st.html('<div class="eks-sidebar-divider" role="separator"></div>')
                _nav_link(key, label, path, key == active_page)

        _render_current_scenario_banner()

        st.html('<div class="eks-sidebar-divider" role="separator"></div>')
        _render_language_switch()
        _render_theme_switch()
        _nav_link("integritet", "Integritet", "pages/6_Integritet.py", active_page == "integritet")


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


# ---------------------------------------------------------------------------
# Underlag panel and changed values
# ---------------------------------------------------------------------------


def underlag_head(title: str = "Underlag") -> DeltaGenerator:
    """Title row of an Underlag panel; returns the slot for "Återställ".

    Call it first inside ``st.container(key="underlag_<prefix>")``. The
    returned content-width slot sits at the right of the title, for a
    tertiary reset button.
    """
    row = st.container(horizontal=True, vertical_alignment="center", gap="small")
    with row:
        st.html(f'<div class="eks-underlag-title">{html.escape(t(title))}</div>')
    return row.container(width="content")


def _prev_key(name: str) -> str:
    return f"_eks_prev_{name}"


def changed_note(label: str, name: str, value: float, unit: str = "kr", decimals: int = 0) -> None:
    """Mark a field the student just changed: marker fill and a note.

    Compares ``value`` with the value of the previous run (kept under a
    private session key) and, when it changed, draws "Ändrad från 800 kr"
    under the field and gives the field with this ``label`` the marker
    fill, which fades out after 600 ms. Shown until the next rerun.
    """
    from utils.formatting import format_number

    key = _prev_key(name)
    prev = st.session_state.get(key)
    st.session_state[key] = value
    if prev is None or abs(float(prev) - float(value)) < 1e-9:
        return
    shown = format_number(float(prev), decimals if float(prev) != int(prev) else 0)
    safe = label.replace("\\", "\\\\").replace('"', '\\"')
    tk = TOKENS_DARK if get_theme() == "dark" else TOKENS
    st.html(
        "<style>"
        f'div[data-testid="stNumberInputContainer"]:has(input[aria-label="{safe}"]) {{'
        f"border-color: {tk['brass_line']}; background: {tk['marker']};"
        "animation: eks-marker-fade 1200ms ease-out 600ms forwards; }"
        "@media (prefers-reduced-motion: reduce) {"
        f'div[data-testid="stNumberInputContainer"]:has(input[aria-label="{safe}"]) {{ animation: none; }} }}'
        "</style>"
    )
    st.html(
        f'<div class="eks-field-note" role="status">'
        f'{html.escape(t("Ändrad från {0}", f"{shown}{chr(0xA0)}{unit}"))}</div>'
    )


def change_since_last(name: str, value: float, decimals: int = 2) -> str | None:
    """'+75,00 kr mot förra värdet' when a result changed since the last run."""
    from utils.formatting import format_signed_sek

    key = _prev_key(f"kpi_{name}")
    prev = st.session_state.get(key)
    st.session_state[key] = value
    if prev is None or abs(float(prev) - float(value)) < 0.005:
        return None
    return t("{0} mot förra värdet", format_signed_sek(float(value) - float(prev), decimals))

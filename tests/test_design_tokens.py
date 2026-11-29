"""Design tokens: WCAG contrast and palette rules."""
from __future__ import annotations

import pytest

from utils import charts
from utils.ui import CHART_CATEGORICAL, TOKENS, TOKENS_DARK


def _channel(c: int) -> float:
    s = c / 255
    return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def _contrast(fg: str, bg: str) -> float:
    l1, l2 = sorted((_luminance(fg), _luminance(bg)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


def test_contrast_helper_matches_known_values():
    assert _contrast("#000000", "#FFFFFF") == pytest.approx(21.0)
    assert _contrast("#FFFFFF", "#FFFFFF") == pytest.approx(1.0)


@pytest.mark.parametrize(
    "token",
    [
        "text_primary",
        "text_secondary",
        "text_tertiary",
        "positive",
        "negative",
        "caution",
        "primary",
    ],
)
def test_text_tokens_meet_aa_on_white(token):
    assert _contrast(TOKENS[token], "#FFFFFF") >= 4.5


def test_text_secondary_meets_aa_on_surface_muted():
    assert _contrast(TOKENS["text_secondary"], TOKENS["surface_muted"]) >= 4.5


def test_categorical_palette_has_no_semantic_colours():
    upper = {c.upper() for c in CHART_CATEGORICAL}
    assert TOKENS["positive"].upper() not in upper
    assert TOKENS["negative"].upper() not in upper


def test_charts_colors_keeps_compatibility_keys():
    assert set(charts.COLORS) >= {
        "primary",
        "primary_light",
        "success",
        "danger",
        "warning",
        "neutral",
        "neutral_light",
        "background",
    }


def test_charts_colors_derive_from_tokens():
    assert charts.COLORS["success"] == TOKENS["positive"]
    assert charts.COLORS["danger"] == TOKENS["negative"]
    assert charts.COLORS["warning"] == TOKENS["caution"]
    assert charts.PALETTE == CHART_CATEGORICAL


def _load_streamlit_config() -> dict:
    import tomllib
    from pathlib import Path

    path = Path(__file__).resolve().parent.parent / ".streamlit" / "config.toml"
    with path.open("rb") as fh:
        return tomllib.load(fh)


def test_streamlit_theme_matches_tokens():
    theme = _load_streamlit_config()["theme"]
    assert theme["primaryColor"].upper() == TOKENS["primary"].upper()
    assert theme["backgroundColor"].upper() == TOKENS["canvas"].upper()
    assert theme["textColor"].upper() == TOKENS["text_primary"].upper()
    assert theme["borderColor"].upper() == TOKENS["border"].upper()
    assert theme["secondaryBackgroundColor"].upper() == TOKENS["surface_input"].upper()
    assert [c.upper() for c in theme["chartCategoricalColors"]] == [
        c.upper() for c in CHART_CATEGORICAL
    ]


def test_streamlit_theme_font_faces_point_at_bundled_files():
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    faces = _load_streamlit_config()["theme"]["fontFaces"]
    assert {f["family"] for f in faces} == {"Inter", "IBM Plex Mono"}
    for face in faces:
        assert face["url"].startswith("app/static/fonts/")
        assert (root / face["url"].removeprefix("app/")).is_file()


# Every data-testid that GLOBAL_CSS targets, verified against Streamlit 1.67.
# Entries marked as fallbacks match nothing in 1.67 but are kept as harmless
# guards for other versions. A new selector must be checked in the running
# app and added here deliberately.
KNOWN_TESTIDS: frozenset[str] = frozenset(
    {
        "stHeader",
        "stDecoration",  # fallback
        "stToolbar",
        "stToolbarActions",
        "stAppDeployButton",
        "stSidebarNav",
        "stSidebar",
        "stSidebarCollapseButton",
        "stSidebarCollapsedControl",  # fallback
        "collapsedControl",  # fallback
        "stMainBlockContainer",
        "stPageLink",
    }
)


def test_css_selectors_allowlist():
    import re

    from utils.ui import GLOBAL_CSS

    used = set(re.findall(r'data-testid="([^"]+)"', GLOBAL_CSS))
    assert used, "GLOBAL_CSS should target Streamlit elements"
    assert used <= KNOWN_TESTIDS, f"unverified selectors: {sorted(used - KNOWN_TESTIDS)}"


@pytest.mark.parametrize("bg", ["canvas", "surface_muted", "surface_input"])
@pytest.mark.parametrize(
    "token",
    ["text_primary", "text_secondary", "text_tertiary", "positive", "negative", "caution", "primary"],
)
def test_dark_text_tokens_meet_aa(token, bg):
    assert _contrast(TOKENS_DARK[token], TOKENS_DARK[bg]) >= 4.5


def test_dark_tokens_have_same_keys_as_light():
    assert set(TOKENS_DARK) == set(TOKENS)


def test_streamlit_dark_theme_matches_dark_tokens():
    dark = _load_streamlit_config()["theme"]["dark"]
    assert dark["primaryColor"].upper() == TOKENS_DARK["primary"].upper()
    assert dark["backgroundColor"].upper() == TOKENS_DARK["canvas"].upper()
    assert dark["textColor"].upper() == TOKENS_DARK["text_primary"].upper()
    assert dark["secondaryBackgroundColor"].upper() == TOKENS_DARK["surface_input"].upper()


def test_dark_css_uses_dark_tokens_and_is_not_tied_to_the_os():
    from utils.ui import GLOBAL_CSS, GLOBAL_CSS_DARK

    assert TOKENS_DARK["canvas"] in GLOBAL_CSS_DARK
    # The OS preference must not switch the app's styling: dark CSS is
    # added only when the theme chosen in the sidebar is shown.
    assert "prefers-color-scheme" not in GLOBAL_CSS
    assert TOKENS_DARK["canvas"] not in GLOBAL_CSS


def _theme_page():
    import streamlit as st

    from utils.ui import _render_theme_switch

    with st.sidebar:
        _render_theme_switch()


def _scripts(at) -> str:
    return " ".join(str(getattr(e.proto, "body", "")) for e in at.get("html"))


def test_theme_switch_defaults_to_light_without_reloading():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_theme_page).run()
    assert not at.exception
    radio = next(r for r in at.sidebar.radio if r.label == "Tema / Theme")
    assert radio.value == "light"
    assert radio.options == ["Ljust", "Mörkt"]
    body = _scripts(at)
    assert "var item = 'Light'" in body
    assert "stMainMenuItem-theme-" in body
    assert "reload" not in body
    assert "tema" not in at.query_params


def test_choosing_dark_switches_streamlit_and_sets_the_url():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_theme_page).run()
    next(r for r in at.sidebar.radio if r.label == "Tema / Theme").set_value("dark").run()
    assert "var item = 'Dark'" in _scripts(at)
    assert at.query_params["tema"] == "morkt"

    next(r for r in at.sidebar.radio if r.label == "Tema / Theme").set_value("light").run()
    assert "var item = 'Light'" in _scripts(at)
    assert "tema" not in at.query_params


def test_dark_choice_is_read_from_the_url():
    from streamlit.testing.v1 import AppTest

    at = AppTest.from_function(_theme_page)
    at.query_params["tema"] = "morkt"
    at.run()
    assert next(r for r in at.sidebar.radio if r.label == "Tema / Theme").value == "dark"


def test_inject_css_and_charts_follow_the_chosen_theme():
    from unittest.mock import patch

    import plotly.graph_objects as go

    from utils import ui

    for chosen in ("light", "dark"):
        with patch.object(ui, "get_theme", return_value=chosen), patch.object(ui.st, "html") as html:
            ui.inject_css()
            fig = charts.apply_layout(go.Figure())
        css = html.call_args.args[0]
        assert (TOKENS_DARK["canvas"] in css) is (chosen == "dark")
        expected = TOKENS_DARK["canvas"] if chosen == "dark" else TOKENS["canvas"]
        assert fig.layout.paper_bgcolor == expected


def test_apply_layout_falls_back_to_light_outside_streamlit():
    import plotly.graph_objects as go

    fig = charts.apply_layout(go.Figure())
    assert fig.layout.paper_bgcolor == TOKENS["canvas"]


def test_document_lang_script_uses_current_language():
    from streamlit.testing.v1 import AppTest

    def app():
        from utils.ui import set_document_lang

        set_document_lang()

    at = AppTest.from_function(app).run()
    assert not at.exception


def test_theme_choice_survives_moving_to_another_page():
    """Streamlit drops widget state on a page change; the choice must not."""
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    app = Path(__file__).resolve().parents[1] / "streamlit_app.py"
    at = AppTest.from_file(str(app), default_timeout=60).run()
    theme = next(r for r in at.sidebar.radio if r.label == "Tema / Theme")
    theme.set_value("dark").run()
    at.switch_page("pages/1_Kalkyl.py").run()
    assert not at.exception
    theme = next(r for r in at.sidebar.radio if r.label == "Tema / Theme")
    assert theme.value == "dark"

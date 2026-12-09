"""Quiz diagrams: every generated question gets one, built from its numbers."""
from __future__ import annotations

import json
import random

import pytest

from utils.quiz_generator import TEMPLATES, generate_question
from utils.quiz_visuals import visual_chain_html, visual_chart

_CASES = [
    (cluster, template, diff)
    for cluster, templates in TEMPLATES.items()
    for template, diffs in templates
    for diff in diffs
]


def _hidden_values(visual: dict) -> list[str]:
    return [tok[2] for _, tokens in visual["chain"] for tok in tokens if tok[0] == "box" and tok[4]]


@pytest.mark.parametrize(
    "cluster,template,diff", _CASES, ids=[f"{t.__name__}-{d}" for _, t, d in _CASES]
)
def test_every_template_has_a_working_visual(cluster, template, diff):
    for seed in range(5):
        data = template(random.Random(seed), diff)
        visual = data["visual"]
        json.dumps(visual)  # stays serialisable with the question
        # Exactly one box is the answer, styled as a total (or negative).
        answers = [
            tok for _, tokens in visual["chain"] for tok in tokens
            if tok[0] == "box" and tok[4] and tok[3] in ("total", "negative")
        ]
        assert len(answers) == 1, answers
        hidden = _hidden_values(visual)
        assert hidden
        question_view = visual_chain_html(visual, reveal=False)
        solution_view = visual_chain_html(visual, reveal=True)
        for value in hidden:
            if value:
                assert value in solution_view
        assert "?" in question_view and "eks-chain-unknown" in question_view
        assert visual_chart(visual) is not None


def test_question_view_does_not_show_the_answer():
    for seed in range(20):
        q = generate_question("kalkyl", "medel", "numerisk", random.Random(seed))
        hidden = set(_hidden_values(q["visual"]))
        out = visual_chain_html(q["visual"], reveal=False)
        given = {
            tok[2] for _, tokens in q["visual"]["chain"] for tok in tokens
            if tok[0] == "box" and not tok[4]
        }
        for value in hidden - given:
            assert f">{value}<" not in out


def test_generated_questions_carry_the_visual():
    q = generate_question("investering", "svar", "flerval", random.Random(3))
    assert q["visual"]["chart"]["kind"] in ("timeline", "stacked")


def test_questions_without_a_visual_render_nothing():
    assert visual_chain_html(None, reveal=True) == ""
    assert visual_chart({}) is None
    assert visual_chart({"chart": {"kind": "okänd"}}) is None


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

from pathlib import Path  # noqa: E402

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

_PAGE = str(Path(__file__).resolve().parent.parent / "pages/5_Kunskapstest.py")


def _html(at: AppTest) -> str:
    return " ".join(getattr(el.proto, "body", "") for el in at.get("html"))


def test_quiz_page_shows_question_diagram_then_solution(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)
    at = AppTest.from_file(_PAGE, default_timeout=120)
    at.run()
    at.selectbox[2].set_value("numerisk")
    at.button[0].click().run()
    assert not at.exception, [e.message for e in at.exception]
    q = at.session_state["quiz_current"]
    assert "visual" in q
    body = _html(at)
    assert "eks-chain-box eks-chain-unknown" in body
    at.number_input(key="quiz_answer_num").set_value(float(q["ratt_svar"])).run()
    at.button(key="quiz_submit").click().run()
    assert not at.exception, [e.message for e in at.exception]
    body = _html(at)
    assert "eks-chain-box eks-chain-unknown" not in body
    assert "eks-chain-box eks-chain-total" in body or "eks-chain-box eks-chain-negative" in body
    assert len(at.get("plotly_chart")) >= 1

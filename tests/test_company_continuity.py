"""Company profiles and the shared company that follows the student.

A company generated in one module becomes the current company, and every
other module loads it without a click. Each company carries a profile
(industry, offer, customers, size, cost structure) shown as "Om företaget".
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from utils import scenarios as sc
from utils.scenarios import (
    PROFILE_KEYS,
    describe_profile,
    generate_scenario,
    normalize_profile,
    scenario_revenue,
)

st = pytest.importorskip("streamlit")
from streamlit.testing.v1 import AppTest  # noqa: E402

_MODULES = (
    "kalkyl_sjalvkostnad",
    "kalkyl_bidrag",
    "kalkyl_abc",
    "investering",
    "budget",
    "standardkost",
)
_ROOT = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------------------
# Profiles
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("module", _MODULES)
def test_every_offline_company_has_a_complete_profile(module):
    scenario = generate_scenario(module, "medel", use_llm=False)
    profile = normalize_profile(scenario["foretag_profil"])
    assert profile is not None
    assert set(profile) == set(PROFILE_KEYS)


@pytest.mark.parametrize("module", ("budget", "kalkyl_bidrag"))
def test_profile_revenue_matches_the_module_numbers(module):
    scenario = generate_scenario(module, "medel", use_llm=False)
    revenue = scenario_revenue(module, scenario)
    assert scenario["foretag_profil"]["omsattning_mkr"] == pytest.approx(
        revenue / 1_000_000, abs=0.05
    )


def test_normalize_profile_rejects_missing_or_empty_fields():
    good = {
        "bransch": "Tjänster", "erbjudande": "Städning", "kunder": "Bostadsrättsföreningar",
        "anstallda": "12", "omsattning_mkr": 7.25, "kostnadsstruktur": "Mest fasta",
    }
    cleaned = normalize_profile(good)
    assert cleaned["anstallda"] == 12 and cleaned["omsattning_mkr"] == 7.2
    for key in PROFILE_KEYS:
        broken = dict(good)
        broken[key] = ""
        assert normalize_profile(broken) is None
    assert normalize_profile({**good, "anstallda": 0}) is None
    assert normalize_profile("not a dict") is None


def test_describe_profile_names_offer_customers_and_size():
    profile = {
        "bransch": "Tjänster", "erbjudande": "Städning", "kunder": "Bostadsrättsföreningar",
        "anstallda": 12, "omsattning_mkr": 7.0, "kostnadsstruktur": "Mest fasta",
    }
    text = describe_profile("Test AB", profile)
    assert "Test AB säljer städning till bostadsrättsföreningar" in text
    assert "12 anställda" in text and "7 mkr" in text


def test_llm_company_without_profile_is_rejected(monkeypatch):
    fake = dict(sc._fallback_base("budget"))
    fake["foretag_namn"] = "Utan Profil AB"
    monkeypatch.setattr(sc, "cached_chat", lambda *a, **kw: json.dumps(fake))
    result = generate_scenario("budget", "medel")
    assert result["foretag_namn"] != "Utan Profil AB"
    assert normalize_profile(result["foretag_profil"]) is not None


def test_llm_company_with_profile_is_kept(monkeypatch):
    fake = dict(sc._fallback_base("budget"))
    fake["foretag_namn"] = "Med Profil AB"
    fake["foretag_profil"] = {
        "bransch": "Handel", "erbjudande": "Cyklar", "kunder": "Privatpersoner",
        "anstallda": 8, "omsattning_mkr": 12, "kostnadsstruktur": "Mest rörliga",
    }
    monkeypatch.setattr(sc, "cached_chat", lambda *a, **kw: json.dumps(fake))
    result = generate_scenario("budget", "medel")
    assert result["foretag_namn"] == "Med Profil AB"
    assert result["foretag_profil"]["erbjudande"] == "Cyklar"


def test_prompt_asks_for_the_profile():
    from utils.prompts import build_scenario_generation_prompt

    system, user = build_scenario_generation_prompt("standardkost", "medel")
    assert '"foretag_profil"' in user
    for key in PROFILE_KEYS:
        assert f'"{key}"' in user
    assert "foretag_profil ska alltid fyllas i" in system


# ---------------------------------------------------------------------------
# Following a company into another module
# ---------------------------------------------------------------------------


def _company(module: str = "budget") -> dict:
    scenario = generate_scenario(module, "medel", use_llm=False)
    info = sc.set_current_scenario(module, scenario, "medel")
    return info


def test_published_company_has_uid_and_profile():
    first, second = _company(), _company()
    assert first["uid"] and first["uid"] != second["uid"]
    assert normalize_profile(first["profil"]) is not None


@pytest.mark.parametrize("module", _MODULES)
def test_followed_company_keeps_name_and_profile(module):
    company = _company()
    scenario = generate_scenario(module, "medel", company=company, use_llm=False)
    assert scenario["foretag_namn"] == company["foretag_namn"]
    assert scenario["foretag_profil"] == company["profil"]


def test_followed_company_scales_budget_and_bidrag_to_its_revenue():
    company = _company("kalkyl_bidrag")
    target = company["profil"]["omsattning_mkr"] * 1_000_000
    for module in ("budget", "kalkyl_bidrag"):
        scenario = generate_scenario(module, "svar", company=company, use_llm=False)
        assert scenario_revenue(module, scenario) == pytest.approx(target, rel=0.02)


def test_offline_follow_never_calls_the_llm(monkeypatch):
    def boom(*a, **kw):  # pragma: no cover - must not run
        raise AssertionError("LLM called")

    monkeypatch.setattr(sc, "cached_chat", boom)
    generate_scenario("investering", "medel", company=_company(), use_llm=False)


# ---------------------------------------------------------------------------
# Pages
# ---------------------------------------------------------------------------


@pytest.fixture
def offline(monkeypatch):
    monkeypatch.setenv("HF_TOKEN", "")
    monkeypatch.setattr(st, "page_link", lambda *a, **k: None)


def _page(path: str) -> AppTest:
    return AppTest.from_file(str(_ROOT / path), default_timeout=120)


def _current(company_module: str = "budget") -> dict:
    scenario = generate_scenario(company_module, "medel", use_llm=False)
    info = {
        "foretag_namn": scenario["foretag_namn"],
        "beskrivning": scenario["bransch_beskrivning"],
        "profil": scenario["foretag_profil"],
        "source_module": company_module,
        "source_label": "Budget",
        "difficulty": "medel",
        "uid": "abc123",
    }
    return info


@pytest.mark.usefixtures("offline")
def test_kalkyl_follows_the_current_company_in_every_tab():
    at = _page("pages/1_Kalkyl.py")
    company = _current()
    at.session_state["current_scenario"] = company
    at.run()
    assert not at.exception, [e.message for e in at.exception]
    for prefix in ("sj", "bid", "abc"):
        info = at.session_state[f"{prefix}_scenario_info"]
        assert info["foretag_namn"] == company["foretag_namn"]
        assert at.session_state[f"{prefix}_company_uid"] == "abc123"
    # Following does not publish a new company.
    assert at.session_state["current_scenario"]["uid"] == "abc123"
    body = "".join(str(h.proto) for h in at.get("html"))
    assert "Om företaget" in body


@pytest.mark.usefixtures("offline")
def test_followed_values_survive_edits_until_a_new_company():
    at = _page("pages/3_Budget.py")
    company = _current()
    at.session_state["current_scenario"] = company
    at.run()
    assert at.session_state["bud_forsaljning"] == pytest.approx(
        company["profil"]["omsattning_mkr"] * 1_000_000, rel=0.02
    )
    at.number_input(key="inp_forsaljning").set_value(1_234_000.0).run()
    at.run()
    assert at.session_state["bud_forsaljning"] == pytest.approx(1_234_000.0)

    # A new company somewhere else replaces the edit on the next visit.
    at.session_state["current_scenario"] = {**_current(), "uid": "new456"}
    at.run()
    assert at.session_state["bud_company_uid"] == "new456"
    assert at.session_state["bud_forsaljning"] != pytest.approx(1_234_000.0)


@pytest.mark.usefixtures("offline")
def test_generating_publishes_a_new_current_company():
    at = _page("pages/4_Standardkostnadsanalys.py")
    at.run()
    at.button(key="sk_gen_scenario").click().run()
    assert not at.exception, [e.message for e in at.exception]
    current = at.session_state["current_scenario"]
    assert current["source_module"] == "standardkost"
    assert at.session_state["sk_company_uid"] == current["uid"]
    assert normalize_profile(current["profil"]) is not None


def test_generate_scenario_with_source_reports_the_llm(monkeypatch):
    from utils.scenarios import generate_scenario_with_source

    fake = dict(sc._fallback_base("budget"))
    fake["foretag_namn"] = "Med Profil AB"
    fake["foretag_profil"] = {
        "bransch": "Handel", "erbjudande": "Cyklar", "kunder": "Privatpersoner",
        "anstallda": 8, "omsattning_mkr": 12, "kostnadsstruktur": "Mest rörliga",
    }
    prompts: list[str] = []

    def fake_chat(system, user, **kw):
        prompts.append(user)
        return json.dumps(fake)

    monkeypatch.setattr(sc, "cached_chat", fake_chat)
    first, from_llm = generate_scenario_with_source("budget", "medel")
    generate_scenario_with_source("budget", "medel")
    assert from_llm is True and first["foretag_namn"] == "Med Profil AB"
    # A new variation per click, so the cache never repeats the last company.
    assert prompts[0] != prompts[1]


def test_generate_scenario_with_source_reports_the_fallback(monkeypatch):
    from utils.llm import LLMUnavailableError
    from utils.scenarios import generate_scenario_with_source

    def down(*a, **kw):
        raise LLMUnavailableError("nere")

    monkeypatch.setattr(sc, "cached_chat", down)
    scenario, from_llm = generate_scenario_with_source("investering", "medel")
    assert from_llm is False
    assert scenario["foretag_namn"]

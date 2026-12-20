"""LLM driven scenario generation for the five modules.

Scenarios are no longer hard coded fictional
companies. Each call to ``generate_scenario`` builds a fresh prompt for
``utils.prompts.build_scenario_generation_prompt`` and forwards it to
``utils.llm.cached_chat``. The returned JSON is parsed and validated
against the expected keys for the requested module.

If the LLM is unavailable, the JSON cannot be parsed, or the response is
missing required keys, a deterministic Swedish placeholder dict is
returned so the calling page can always populate its inputs.
"""
from __future__ import annotations

import json
import logging
import math
import random
import uuid
from typing import Any

from utils.llm import LLMUnavailableError, cached_chat
from utils.prompts import (
    SUPPORTED_SCENARIO_DIFFICULTIES,
    SUPPORTED_SCENARIO_MODULES,
    build_scenario_generation_prompt,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Per module key contracts (used by validation and fallback)
# ---------------------------------------------------------------------------

_REQUIRED_KEYS: dict[str, tuple[str, ...]] = {
    "kalkyl_sjalvkostnad": (
        "foretag_namn",
        "bransch_beskrivning",
        "direkt_material",
        "direkt_lon",
        "mo_pct",
        "to_pct",
        "ao_pct",
        "fo_pct",
        "volym",
    ),
    "kalkyl_bidrag": (
        "foretag_namn",
        "bransch_beskrivning",
        "pris_per_styck",
        "rorlig_kostnad_per_styck",
        "fasta_kostnader",
        "volym",
    ),
    "kalkyl_abc": (
        "foretag_namn",
        "bransch_beskrivning",
        "activities",
        "products",
    ),
    "investering": (
        "foretag_namn",
        "projekt_beskrivning",
        "grundinvestering",
        "arliga_kassaflon",
        "kalkylranta",
        "livslangd",
    ),
    "budget": (
        "foretag_namn",
        "bransch_beskrivning",
        "intakter",
        "kostnader",
        "balansposter",
    ),
    "standardkost": (
        "foretag_namn",
        "bransch_beskrivning",
        "kostnadsslag",
        "standard_volym",
        "standard_pris",
        "standard_forbrukning",
        "verklig_volym",
        "verkligt_pris",
        "verklig_forbrukning",
    ),
}


# ---------------------------------------------------------------------------
# Fallback templates (plausible Swedish placeholder data)
# ---------------------------------------------------------------------------

def _fallback_base(module: str) -> dict[str, Any]:
    """Return the base placeholder scenario for ``module``.

    Used as the seed for :func:`_fallback_for`, which adds per-call
    variation. Names are generic placeholders so no static company names
    from the legacy set leak through.
    """
    if module == "kalkyl_sjalvkostnad":
        return {
            "foretag_namn": "Exempelföretag AB",
            "bransch_beskrivning": (
                "Mindre svenskt tillverkningsföretag som producerar "
                "komponenter på beställning."
            ),
            "direkt_material": 750.0,
            "direkt_lon": 300.0,
            "mo_pct": 20.0,
            "to_pct": 70.0,
            "ao_pct": 10.0,
            "fo_pct": 7.0,
            "volym": 4_000.0,
        }
    if module == "kalkyl_bidrag":
        return {
            "foretag_namn": "Exempelföretag AB",
            "bransch_beskrivning": (
                "Svensk handelsverksamhet med en produktkategori och "
                "rörliga inköps- och distributionskostnader."
            ),
            "pris_per_styck": 500.0,
            "rorlig_kostnad_per_styck": 280.0,
            "fasta_kostnader": 3_500_000.0,
            "volym": 25_000.0,
        }
    if module == "kalkyl_abc":
        return {
            "foretag_namn": "Exempelföretag AB",
            "bransch_beskrivning": (
                "Svensk tjänsteleverantör med två tjänsteslag och tre "
                "interna aktiviteter."
            ),
            "activities": [
                {
                    "name": "Förberedelse",
                    "total_cost": 2_000_000.0,
                    "cost_driver": "timmar",
                    "total_driver_volume": 700.0,
                },
                {
                    "name": "Utförande",
                    "total_cost": 3_000_000.0,
                    "cost_driver": "dagar",
                    "total_driver_volume": 300.0,
                },
                {
                    "name": "Avslut",
                    "total_cost": 1_000_000.0,
                    "cost_driver": "sidor",
                    "total_driver_volume": 1_800.0,
                },
            ],
            "products": [
                {
                    "name": "Standardtjänst",
                    "direct_cost": 1_500_000.0,
                    "driver_consumption": {
                        "Förberedelse": 280.0,
                        "Utförande": 100.0,
                        "Avslut": 700.0,
                    },
                    "units": 12.0,
                },
                {
                    "name": "Specialuppdrag",
                    "direct_cost": 1_800_000.0,
                    "driver_consumption": {
                        "Förberedelse": 420.0,
                        "Utförande": 200.0,
                        "Avslut": 1_100.0,
                    },
                    "units": 4.0,
                },
            ],
        }
    if module == "investering":
        return {
            "foretag_namn": "Exempelföretag AB",
            "projekt_beskrivning": (
                "Investering i ny produktionsutrustning för effektivare "
                "tillverkning."
            ),
            "grundinvestering": 1_000_000.0,
            "arliga_kassaflon": [250_000.0, 280_000.0, 300_000.0, 320_000.0, 340_000.0],
            "kalkylranta": 0.10,
            "livslangd": 5,
        }
    if module == "budget":
        return {
            "foretag_namn": "Exempelföretag AB",
            "bransch_beskrivning": (
                "Mindre svenskt tjänsteföretag med stabil försäljning och "
                "moderata kostnader."
            ),
            "intakter": {"Försäljning": 12_000_000.0},
            "kostnader": {
                "Rörliga kostnader": 4_800_000.0,
                "Personalkostnader": 3_200_000.0,
                "Lokalkostnader": 800_000.0,
                "Avskrivningar": 600_000.0,
                "Övriga kostnader": 400_000.0,
                "Finansiella kostnader": 200_000.0,
            },
            "balansposter": {
                "Anläggningstillgångar": 3_000_000.0,
                "Lager": 500_000.0,
                "Kundfordringar": 800_000.0,
                "Likvida medel": 500_000.0,
                "Eget kapital": 3_200_000.0,
                "Långsiktiga skulder": 1_200_000.0,
                "Leverantörsskulder": 400_000.0,
            },
        }
    if module == "standardkost":
        return {
            "foretag_namn": "Exempelföretag AB",
            "bransch_beskrivning": (
                "Mindre svensk tillverkare som följer upp standardkostnad "
                "för en central insatsvara."
            ),
            "kostnadsslag": "Direkt material",
            "standard_volym": 1_000.0,
            "standard_pris": 50.0,
            "standard_forbrukning": 2.0,
            "verklig_volym": 1_100.0,
            "verkligt_pris": 55.0,
            "verklig_forbrukning": 2.1,
        }
    # Unknown module: return an empty dict, callers should validate
    return {}


# ---------------------------------------------------------------------------
# Per-call variation
#
# Without variation every offline scenario for a given module is identical,
# so the student sees the same company and numbers regardless of which
# "company" was generated. The helpers below scale the monetary base by one
# shared factor (preserving all internal ratios, so the scenario stays valid)
# and nudge the rate-style fields, while picking a fresh company name.
# ---------------------------------------------------------------------------

# Fields that are rates/shares, not monetary amounts. They are nudged
# slightly rather than scaled by the shared monetary factor.
_RATE_KEYS = frozenset({"mo_pct", "to_pct", "ao_pct", "fo_pct", "kalkylranta", "skattesats"})

# String fields that must never be scaled or replaced by the numeric walker.
_TEXT_KEYS = frozenset(
    {"foretag_namn", "bransch_beskrivning", "projekt_beskrivning",
     "name", "cost_driver", "kostnadsslag"}
)

# ---------------------------------------------------------------------------
# Company profiles
#
# Every generated company carries a ``foretag_profil`` so the student can
# see what kind of business it is: industry, what it sells and to whom,
# size and cost structure. The offline generator draws from the pool below;
# the LLM must return the same keys (see ``PROFILE_KEYS``).
# ---------------------------------------------------------------------------

PROFILE_KEYS: tuple[str, ...] = (
    "bransch",
    "erbjudande",
    "kunder",
    "anstallda",
    "omsattning_mkr",
    "kostnadsstruktur",
)

# (name, bransch, erbjudande, kunder, omsättning per anställd i mkr,
#  kostnadsstruktur, base omsättning i mkr)
_COMPANY_POOL: tuple[tuple[str, str, str, str, float, str, float], ...] = (
    (
        "Nordvik Industri AB", "Tillverkning, verkstadsindustri",
        "Svarvade och frästa metallkomponenter i korta serier",
        "Maskintillverkare och underleverantörer i Sverige",
        1.6, "Mest rörliga kostnader: material och direkt lön", 9.0,
    ),
    (
        "Sävsjö Komponenter AB", "Tillverkning, trä och möbler",
        "Möbelkomponenter i massivträ och skivmaterial",
        "Möbeltillverkare i Småland och Norden",
        1.8, "Mest rörliga kostnader: virke, beslag och lön", 11.0,
    ),
    (
        "Lindgren & Partner AB", "Tjänster, redovisning och rådgivning",
        "Löpande bokföring, bokslut och skatterådgivning",
        "Små och medelstora företag i regionen",
        1.1, "Mest fasta kostnader: personal och lokaler", 6.0,
    ),
    (
        "Kustkraft Produktion AB", "Tillverkning, energiteknik",
        "Styrskåp och elcentraler till vind- och solparker",
        "Energibolag och installationsfirmor",
        2.2, "Blandad: dyra komponenter och en stor fast verkstad", 14.0,
    ),
    (
        "Mälardalens Verkstad AB", "Tillverkning, plåtbearbetning",
        "Laserskurna och bockade plåtdetaljer",
        "Fordons- och byggindustrin i Mälardalen",
        1.7, "Mest rörliga kostnader: plåt och maskintid", 12.0,
    ),
    (
        "Bergslagens Tillverkning AB", "Tillverkning, gjuteri",
        "Gjutna detaljer i aluminium och järn",
        "Pump-, ventil- och fordonstillverkare",
        1.9, "Blandad: energi och material rörliga, ugnar och lokaler fasta", 16.0,
    ),
    (
        "Vänern Logistik AB", "Handel och logistik",
        "Lagerhållning, plock och utleverans åt e-handlare",
        "Svenska e-handelsföretag",
        2.4, "Blandad: frakt rörlig, lager och personal fasta", 10.0,
    ),
    (
        "Sundström Tjänster AB", "Tjänster, fastighetsservice",
        "Städning och fastighetsskötsel",
        "Bostadsrättsföreningar och fastighetsbolag",
        0.8, "Mest fasta kostnader: personal och fordon", 5.0,
    ),
    (
        "Aurora Teknik AB", "Tillverkning, elektronik",
        "Kretskort och mätinstrument för industrin",
        "Industriföretag i Norden och Tyskland",
        2.6, "Blandad: dyra komponenter, utveckling och test fasta", 18.0,
    ),
    (
        "Granlund & Söner AB", "Handel, byggvaror",
        "Byggvaror och verktyg i två butiker",
        "Hantverkare och privatpersoner",
        3.0, "Mest rörliga kostnader: inköp av varor", 13.0,
    ),
)


def _pool_profile(entry: tuple, omsattning_mkr: float) -> dict[str, Any]:
    """Profile dict for one pool entry at a given revenue."""
    _name, bransch, erbjudande, kunder, per_anstalld, struktur, _base = entry
    return {
        "bransch": bransch,
        "erbjudande": erbjudande,
        "kunder": kunder,
        "anstallda": max(2, int(round(omsattning_mkr / per_anstalld))),
        "omsattning_mkr": round(omsattning_mkr, 1),
        "kostnadsstruktur": struktur,
    }


def normalize_profile(profile: Any) -> dict[str, Any] | None:
    """Return a cleaned profile, or None when a field is missing or empty."""
    if not isinstance(profile, dict):
        return None
    out: dict[str, Any] = {}
    for key in ("bransch", "erbjudande", "kunder", "kostnadsstruktur"):
        text = str(profile.get(key, "")).strip()
        if not text:
            return None
        out[key] = text
    try:
        anstallda = int(round(float(profile["anstallda"])))
        omsattning = float(profile["omsattning_mkr"])
    except (KeyError, TypeError, ValueError):
        return None
    if anstallda < 1 or omsattning <= 0:
        return None
    out["anstallda"] = anstallda
    out["omsattning_mkr"] = round(omsattning, 1)
    return out


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:]


def describe_profile(name: str, profile: dict[str, Any]) -> str:
    """Two plain sentences describing the company."""
    mkr = f"{profile['omsattning_mkr']:.1f}".replace(".0", "").replace(".", ",")
    return (
        f"{name} säljer {_lower_first(profile['erbjudande'])} till "
        f"{_lower_first(profile['kunder'])}. "
        f"Företaget har cirka {profile['anstallda']} anställda och omsätter "
        f"cirka {mkr} mkr per år."
    )


def scenario_revenue(module: str, scenario: dict[str, Any]) -> float | None:
    """Annual revenue in kronor implied by a module's numbers, if any."""
    try:
        if module == "budget":
            return float((scenario.get("intakter") or {})["Försäljning"])
        if module == "kalkyl_bidrag":
            return float(scenario["pris_per_styck"]) * float(scenario["volym"])
    except (KeyError, TypeError, ValueError):
        return None
    return None


# Difficulty-driven monetary scaling. Each tier picks its factor uniformly
# from its own range so a "lätt" company looks markedly smaller than a "svår"
# company even when both fall back to the offline templates.
_DIFFICULTY_FACTOR_RANGES: dict[str, tuple[float, float]] = {
    "latt": (0.45, 0.85),
    "medel": (0.85, 1.35),
    "svar": (1.30, 2.40),
}

# Rate nudging widens with difficulty so "svår" scenarios introduce more
# stress on ratios (e.g. higher overhead pålägg, sharper kalkylränta).
_DIFFICULTY_RATE_RANGES: dict[str, tuple[float, float]] = {
    "latt": (0.92, 1.08),
    "medel": (0.85, 1.20),
    "svar": (0.70, 1.55),
}


def _vary_number(
    key: str | None,
    value: float,
    factor: float,
    rng: random.Random,
    rate_range: tuple[float, float] = (0.85, 1.15),
) -> float:
    """Vary a single numeric leaf, keeping the result plausible."""
    if key in _RATE_KEYS:
        nudged = value * rng.uniform(*rate_range)
        return round(nudged, 4) if abs(value) < 1 else round(nudged, 1)
    scaled = value * factor
    if isinstance(value, bool):  # pragma: no cover - defensive
        return value
    if isinstance(value, int):
        return max(1, int(round(scaled)))
    if abs(scaled) >= 1000:
        return float(round(scaled, -2))  # nearest hundred for tidy kronor
    return round(scaled, 2)


def _vary(
    obj: Any,
    factor: float,
    rng: random.Random,
    rate_range: tuple[float, float],
    key: str | None = None,
) -> Any:
    """Recursively scale numeric values while leaving text fields untouched."""
    if isinstance(obj, dict):
        return {k: _vary(v, factor, rng, rate_range, k) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_vary(v, factor, rng, rate_range, key) for v in obj]
    if isinstance(obj, bool):
        return obj
    if isinstance(obj, (int, float)):
        if key in _TEXT_KEYS:
            return obj
        return _vary_number(key, obj, factor, rng, rate_range)
    return obj


def _apply_variation(
    module: str,
    base: dict[str, Any],
    difficulty: str = "medel",
    company: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a varied copy of ``base`` with a fresh company identity.

    ``difficulty`` selects the monetary scaling and rate nudge windows so
    a "lätt" fallback is visibly smaller and rounder than a "svår" one.
    When ``company`` is given (cross-module continuity), its name, profile
    and description override the random identity, and modules whose
    numbers imply a revenue are scaled to the company's revenue.
    """
    if not base:
        return base
    rng = random.Random()  # unseeded: a genuinely different draw each call
    factor_range = _DIFFICULTY_FACTOR_RANGES.get(
        difficulty, _DIFFICULTY_FACTOR_RANGES["medel"]
    )
    rate_range = _DIFFICULTY_RATE_RANGES.get(
        difficulty, _DIFFICULTY_RATE_RANGES["medel"]
    )
    factor = rng.uniform(*factor_range)
    adopted = normalize_profile((company or {}).get("profil"))
    base_revenue = scenario_revenue(module, base)
    if adopted and base_revenue:
        target = adopted["omsattning_mkr"] * 1_000_000
        # Budget revenue scales linearly with the factor; in the bidrag
        # case price and volume both scale, so revenue grows with its square.
        factor = target / base_revenue
        if module == "kalkyl_bidrag":
            factor = factor ** 0.5
    varied = _vary(base, factor, rng, rate_range)

    entry = rng.choice(_COMPANY_POOL)
    varied["foretag_namn"] = entry[0]
    revenue = scenario_revenue(module, varied)
    omsattning = revenue / 1_000_000 if revenue else entry[6] * factor
    varied["foretag_profil"] = _pool_profile(entry, omsattning)
    if module != "investering":
        varied["bransch_beskrivning"] = describe_profile(entry[0], varied["foretag_profil"])
    _apply_company_identity(varied, company)
    return varied


def _apply_company_identity(
    scenario: dict[str, Any], company: dict[str, Any] | None
) -> None:
    """Force the adopted company's identity onto ``scenario`` in place.

    Guards continuity even when the LLM ignores the prompt instruction to
    keep the exact name.
    """
    if not company:
        return
    name = str(company.get("foretag_namn", "")).strip()
    if name:
        scenario["foretag_namn"] = name
    desc = str(company.get("beskrivning", "")).strip()
    if desc and "bransch_beskrivning" in scenario:
        scenario["bransch_beskrivning"] = desc
    profile = normalize_profile(company.get("profil"))
    if profile:
        scenario["foretag_profil"] = profile


def _fallback_for(
    module: str,
    difficulty: str = "medel",
    company: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Return a placeholder scenario for ``module`` with per-call variation.

    Used when the LLM is unavailable, returns invalid JSON, or returns a
    JSON object missing required keys. ``difficulty`` selects the scaling
    window so the fallback for "lätt" looks materially different from
    "svår" instead of all three sharing the same factor range.
    """
    return _apply_variation(module, _fallback_base(module), difficulty, company)


# ---------------------------------------------------------------------------
# JSON extraction helper
# ---------------------------------------------------------------------------

def _extract_json_object(raw: str) -> dict[str, Any]:
    """Parse a JSON object from ``raw`` text.

    Tolerates leading or trailing markdown fencing by trimming to the
    outermost braces before delegating to ``json.loads``. Raises
    ``ValueError`` when no valid object can be parsed.
    """
    if not raw:
        raise ValueError("Tom respons")
    text = raw.strip()
    # Strip ```json fences if present
    if text.startswith("```"):
        text = text.strip("`")
        # remove optional 'json' tag at start
        if text.lower().startswith("json"):
            text = text[4:]
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1 or end <= start:
        raise ValueError("Ingen JSON-objekt hittad")
    candidate = text[start : end + 1]
    parsed = json.loads(candidate)
    if not isinstance(parsed, dict):
        raise ValueError("JSON-roten är inte ett objekt")
    return parsed


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# Amounts the pages enter in "kr/styck" fields. A model sometimes returns
# the total for the whole volume instead (5 200 000 kr of material "per
# unit"), which made every result absurd.
_PER_UNIT_KEYS: dict[str, tuple[str, ...]] = {
    "kalkyl_sjalvkostnad": ("direkt_material", "direkt_lon"),
    "kalkyl_bidrag": ("pris_per_styck", "rorlig_kostnad_per_styck"),
}
# Above this a "per unit" amount is treated as a total for the volume.
PER_UNIT_MAX_KR = 100_000.0


def normalize_per_unit_amounts(module: str, scenario: dict[str, Any]) -> bool:
    """Check and repair per unit amounts in a generated scenario, in place.

    An amount above ``PER_UNIT_MAX_KR`` with a volume above one is read as a
    total and divided by the volume. Returns False when the amounts are
    still not plausible (negative, not numbers, or too large), so the
    caller can fall back to an offline scenario.
    """
    keys = _PER_UNIT_KEYS.get(module)
    if not keys:
        return True
    try:
        volym = float(scenario["volym"])
        values = {k: float(scenario[k]) for k in keys}
    except (KeyError, TypeError, ValueError):
        return False
    if not math.isfinite(volym) or volym < 1:
        return False
    if any(not math.isfinite(v) or v < 0 for v in values.values()):
        return False
    if volym > 1 and any(v > PER_UNIT_MAX_KR for v in values.values()):
        values = {k: round(v / volym, 2) for k, v in values.items()}
    if any(v > PER_UNIT_MAX_KR for v in values.values()):
        return False
    scenario.update(values)
    return True


def list_modules_for_scenarios() -> list[str]:
    """Return the supported module identifiers for scenario generation."""
    return list(SUPPORTED_SCENARIO_MODULES)


def generate_scenario(
    module: str,
    difficulty: str = "medel",
    company: dict[str, Any] | None = None,
    *,
    use_llm: bool = True,
) -> dict[str, Any]:
    """Generate a fresh fiktivt svenskt företag scenario via the LLM.

    Args:
        module: One of the values returned by ``list_modules_for_scenarios``.
        difficulty: One of "latt", "medel", "svar". Invalid difficulties
            fall back to "medel".
        company: Optional already-chosen company ({"foretag_namn",
            "beskrivning", "profil"}) for cross-module continuity. The
            returned scenario always carries this exact name and profile.
        use_llm: False skips the LLM and builds the numbers offline, which
            is instant and free. Used when a company follows the student
            into another module.

    Returns:
        Dict with the keys required for ``module`` (see ``_REQUIRED_KEYS``).
        On any failure (LLM unavailable, invalid JSON, missing keys), a
        deterministic fallback dict is returned instead. Every scenario
        carries a ``foretag_profil`` (see ``PROFILE_KEYS``).
    """
    scenario, _from_llm = generate_scenario_with_source(
        module, difficulty, company, use_llm=use_llm
    )
    return scenario


def generate_scenario_with_source(
    module: str,
    difficulty: str = "medel",
    company: dict[str, Any] | None = None,
    *,
    use_llm: bool = True,
) -> tuple[dict[str, Any], bool]:
    """As :func:`generate_scenario`, plus whether the LLM wrote the scenario.

    The second value is False whenever the deterministic fallback was used,
    so the page can tell the student that the company was built offline.
    Every request gets a new variation number, so a new click never gets
    the previous company back from the cache in utils.llm.cached_chat.
    """
    if module not in _REQUIRED_KEYS:
        raise ValueError(f"Ogiltig modul: {module}")
    if difficulty not in SUPPORTED_SCENARIO_DIFFICULTIES:
        difficulty = "medel"
    if not use_llm:
        return _fallback_for(module, difficulty, company), False

    try:
        system_prompt, user_prompt = build_scenario_generation_prompt(
            module, difficulty, company=company, variation=random.randrange(1_000_000)
        )
        raw = cached_chat(system_prompt, user_prompt, temperature=0.7)
        parsed = _extract_json_object(raw)
    except LLMUnavailableError as exc:
        logger.warning("Scenario for %s built offline, LLM unavailable: %s", module, exc)
        return _fallback_for(module, difficulty, company), False
    except (ValueError, json.JSONDecodeError) as exc:
        logger.warning("Scenario for %s built offline, unreadable JSON: %s", module, exc)
        return _fallback_for(module, difficulty, company), False
    except Exception:
        # Defensive: never let a scenario generator failure crash a page
        logger.exception("Scenario for %s built offline after an error", module)
        return _fallback_for(module, difficulty, company), False

    required = _REQUIRED_KEYS[module]
    missing = [key for key in required if key not in parsed]
    if missing:
        logger.warning("Scenario for %s built offline, keys missing: %s", module, missing)
        return _fallback_for(module, difficulty, company), False
    if not normalize_per_unit_amounts(module, parsed):
        logger.warning("Scenario for %s built offline, implausible per unit amounts", module)
        return _fallback_for(module, difficulty, company), False
    profile = normalize_profile(parsed.get("foretag_profil"))
    if profile is None and not company:
        # A company without a profile leaves the student guessing what it
        # does, so it is not accepted.
        logger.warning("Scenario for %s built offline, no company profile", module)
        return _fallback_for(module, difficulty, company), False
    if profile is not None:
        parsed["foretag_profil"] = profile
    _apply_company_identity(parsed, company)
    return parsed, True


# ---------------------------------------------------------------------------
# Global "current company" tracker
#
# Every page used to keep its own ``<page>_scenario_info`` so the company
# generated in Kalkyl never carried over to Investering or Budget. The
# helpers below sit on top of those per-page stores so any page can publish
# its just-generated company as the app-wide current scenario, and the
# sidebar can surface it for cross-page continuity.
# ---------------------------------------------------------------------------

CURRENT_SCENARIO_KEY = "current_scenario"

_MODULE_LABELS: dict[str, str] = {
    "kalkyl_sjalvkostnad": "Självkostnadskalkyl",
    "kalkyl_bidrag": "Bidragskalkyl",
    "kalkyl_abc": "ABC-kalkyl",
    "investering": "Investeringsbedömning",
    "budget": "Budget",
    "standardkost": "Standardkostnadsanalys",
}


def _description_from_scenario(scenario: dict[str, Any]) -> str:
    """Extract the human-readable description from any module scenario."""
    for key in ("bransch_beskrivning", "projekt_beskrivning"):
        text = str(scenario.get(key, "")).strip()
        if text:
            return text
    return ""


def set_current_scenario(
    module: str, scenario: dict[str, Any], difficulty: str
) -> dict[str, Any]:
    """Publish ``scenario`` as the app-wide current company.

    Writes a compact dict (name, description, profile, source module,
    difficulty and a fresh ``uid``) to
    ``st.session_state[CURRENT_SCENARIO_KEY]`` so the sidebar and other
    pages can show which company the student is currently exploring. Silent
    no-op when Streamlit is not available (e.g. under pytest without the
    runtime).
    """
    profile = normalize_profile(scenario.get("foretag_profil"))
    name = str(scenario.get("foretag_namn", "")).strip() or "Exempelföretag"
    description = _description_from_scenario(scenario)
    if profile and module == "investering":
        # The investering text describes the project, not the company.
        description = describe_profile(name, profile)
    info = {
        "foretag_namn": name,
        "beskrivning": description,
        "profil": profile,
        "source_module": module,
        "source_label": _MODULE_LABELS.get(module, module),
        "difficulty": difficulty,
        # A fresh id per published company: modules compare it with the
        # id they last loaded to know when to follow a new company.
        "uid": uuid.uuid4().hex,
    }
    try:
        import streamlit as st  # local import keeps module test-friendly

        st.session_state[CURRENT_SCENARIO_KEY] = info
    except (ImportError, AttributeError, RuntimeError):
        pass
    return info


def get_current_scenario() -> dict[str, Any] | None:
    """Return the app-wide current company info, or None when unset."""
    try:
        import streamlit as st

        value = st.session_state.get(CURRENT_SCENARIO_KEY)
    except (ImportError, AttributeError, RuntimeError):
        return None
    if isinstance(value, dict) and value.get("foretag_namn"):
        return value
    return None


def clear_current_scenario() -> None:
    """Remove the app-wide current company info if present."""
    try:
        import streamlit as st

        st.session_state.pop(CURRENT_SCENARIO_KEY, None)
    except (ImportError, AttributeError, RuntimeError):
        pass


# ---------------------------------------------------------------------------
# Legacy validator kept for backward compatibility with tests that import
# ``validate_generated_scenario`` from this module. New code should rely on
# ``generate_scenario``'s built in validation instead.
# ---------------------------------------------------------------------------

def validate_generated_scenario(scenario_dict: dict, calc_type: str) -> bool:
    """Run a quick sanity check on a kalkyl scenario via the calculator.

    Kept for callers that still use the older helper. Returns
    True if the calculator produces finite, non zero output for the
    supplied inputs.
    """
    try:
        from utils.kalkyl import abc_calc, contribution_calc, self_cost_palagg

        if calc_type == "sjalvkostnad":
            result = self_cost_palagg(**scenario_dict)
            return result["sjalvkostnad_per_styck"] > 0
        if calc_type == "bidrag":
            result = contribution_calc(**scenario_dict)
            return result["tackningsbidrag_per_styck"] != 0
        if calc_type == "abc":
            df = abc_calc(**scenario_dict)
            return not df.isnull().any().any() and (df["total_kostnad"] > 0).all()
        return False
    except Exception:
        return False

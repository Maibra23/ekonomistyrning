"""Write one REA browser scenario per page into qa/rea/.

Each scenario waits for the main block container, waits 3 s, clicks through
every tab or step of the page and captures a screenshot and the
accessibility tree after each step, plus console and page error events.
The start URL and viewport are filled in by run_scenarios.py.

    python qa/rea/make_scenarios.py
"""
from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent

# page -> (url path, steps). A step is (step_id, locator) and is clicked.
PAGES: dict[str, tuple[str, list[tuple[str, dict]]]] = {
    "hem": ("Hem", []),
    "kalkyl": (
        "Kalkyl",
        [
            ("tab_bidrag", {"kind": "role", "role": "tab", "name": "Bidragskalkyl"}),
            ("tab_abc", {"kind": "role", "role": "tab", "name": "ABC-kalkyl"}),
        ],
    ),
    "investering": (
        "Investering",
        [
            ("tab_kanslighet", {"kind": "role", "role": "tab", "name": "Känslighetsanalys"}),
            ("tab_inflation", {"kind": "role", "role": "tab", "name": "Inflation och skatt"}),
            ("tab_montecarlo", {"kind": "role", "role": "tab", "name": "Monte Carlo"}),
            ("tab_jamforelse", {"kind": "role", "role": "tab", "name": "Jämförelse"}),
        ],
    ),
    # Since v1.0 the stepper buttons are the steps (one shown at a time).
    "budget": (
        "Budget",
        [
            (f"steg{n}", {"kind": "css", "selector": f".st-key-eks_stepper_{n} button:visible >> nth=0"})
            for n in (2, 3, 4, 5)
        ],
    ),
    "standardkostnad": (
        "Standardkostnadsanalys",
        [
            ("tab_fasta", {"kind": "role", "role": "tab", "name": "Fasta omkostnader"}),
            ("tab_samman", {"kind": "role", "role": "tab", "name": "Sammanställning"}),
            ("tab_regression", {"kind": "role", "role": "tab", "name": "Fast eller rörlig? (regression)"}),
            ("tab_styrdiagram", {"kind": "role", "role": "tab", "name": "Utreda eller inte? (styrdiagram)"}),
        ],
    ),
    "kunskapstest": (
        "Kunskapstest",
        [
            ("generera", {"kind": "css", "selector": "button:has-text('Generera fråga')"}),
        ],
    ),
}


def scenario(path: str, steps: list[tuple[str, dict]]) -> dict:
    actions: list[dict] = [
        {
            "step_id": "wait_main",
            "action": "wait_for",
            "locator": {"kind": "css", "selector": "[data-testid='stMainBlockContainer']"},
            "state": "visible",
            "timeout_ms": 120000,
        },
        {"step_id": "settle", "action": "wait_for_timeout", "duration_ms": 3000},
    ]
    for step_id, locator in steps:
        actions.append(
            {"step_id": step_id, "action": "click", "locator": locator, "timeout_ms": 20000}
        )
        actions.append(
            {"step_id": f"{step_id}_settle", "action": "wait_for_timeout", "duration_ms": 2500}
        )
    return {
        "path": path,
        "actions": actions,
        "capture": {
            "after_each_step": ["screenshot", "accessibility"],
            "at_end": ["screenshot", "accessibility", "url"],
            "events": ["console", "page-errors"],
        },
    }


if __name__ == "__main__":
    for name, (path, steps) in PAGES.items():
        out = HERE / f"{name}.json"
        out.write_text(json.dumps(scenario(path, steps), indent=2, ensure_ascii=False), "utf-8")
        print(out)

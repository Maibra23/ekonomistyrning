"""The app must never show textbook chapter references.

Scans every source file the app ships (pages, utils, data, the entry
point) for chapter citations such as "kapitel 10.4" or "Kap. 17".
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CHAPTER_REF = re.compile(r"\b(?:kapitel|kap\.|ch\.|chapter)\s*\d", re.IGNORECASE)
SHIPPED = sorted(
    [ROOT / "streamlit_app.py", *(ROOT / "pages").glob("*.py"), *(ROOT / "utils").glob("*.py"),
     *(ROOT / "data").glob("*.json")]
)
# The humanizer holds the pattern that strips chapter references from model
# output, so it necessarily describes them.
EXEMPT = {ROOT / "utils" / "humanizer.py"}


@pytest.mark.parametrize("path", [p for p in SHIPPED if p not in EXEMPT], ids=lambda p: p.name)
def test_no_chapter_references_in_shipped_files(path: Path) -> None:
    hits = [
        f"{i}: {line.strip()}"
        for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if CHAPTER_REF.search(line)
    ]
    assert hits == []

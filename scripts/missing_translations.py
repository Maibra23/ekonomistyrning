"""Print every literal passed to t() that has no entry in utils/i18n_en.py.

    python scripts/missing_translations.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tests.test_i18n import LITERALS  # noqa: E402
from utils.i18n_en import EN  # noqa: E402

missing = sorted({key for _, _, key in LITERALS if key not in EN})
sys.stdout.reconfigure(encoding="utf-8")
print(json.dumps({k: "" for k in missing}, ensure_ascii=False, indent=2))

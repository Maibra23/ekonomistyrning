"""Append English translations to utils/i18n_en.py.

    python scripts/add_translations.py path/to/entries.json

The JSON maps Swedish source text to English. Keys already in EN are
skipped, so the script can be rerun safely. New entries go in a block at
the end of the dict.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "utils" / "i18n_en.py"


def main() -> None:
    entries: dict[str, str] = json.loads(Path(sys.argv[1]).read_text("utf-8"))
    sys.path.insert(0, str(TARGET.parent.parent))
    from utils.i18n_en import EN

    new = {k: v for k, v in entries.items() if k not in EN}
    if not new:
        print("nothing to add")
        return
    text = TARGET.read_text("utf-8").rstrip()
    assert text.endswith("}"), "unexpected end of i18n_en.py"
    lines = "".join(f"    {json.dumps(k, ensure_ascii=False)}: {json.dumps(v, ensure_ascii=False)},\n" for k, v in new.items())
    TARGET.write_text(text[:-1] + lines + "}\n", "utf-8")
    print(f"added {len(new)}")


if __name__ == "__main__":
    main()

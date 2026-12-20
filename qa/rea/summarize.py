"""Summarise REA capture files in qa/out/ and export their screenshots.

    python qa/rea/summarize.py before        # prints a Markdown table

For every <page>_<viewport>_<label>.json it counts console errors, page
errors and unnamed form controls in the accessibility trees, and writes the
screenshot of every step to qa/out/png/<page>_<viewport>_<label>_<step>.png.
"""
from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

OUT = Path(__file__).parent.parent / "out"
PNG = OUT / "png"
# A control line in Playwright's aria snapshot without a quoted name.
UNNAMED = re.compile(r"^\s*- (textbox|spinbutton|combobox|button|checkbox|radio|slider|switch|tab)(\s*\[[^\]]*\])?:?\s*$")


def summarize(path: Path) -> dict:
    data = json.loads(path.read_text("utf-8"))
    result = data.get("normalized_result") or {}
    events = (result.get("events") or {}).get("items", [])
    console = [e for e in events if e.get("kind") == "console" and e.get("level") == "error"]
    page_errors = [e for e in events if e.get("kind") in ("page-error", "page_error", "pageerror")]
    unnamed: set[str] = set()
    failed: list[str] = []
    PNG.mkdir(exist_ok=True)
    for step in result.get("steps", []):
        if step.get("status") != "completed":
            failed.append(f"{step.get('step_id')}: {str(step.get('error'))[:120]}")
        arts = step.get("artifacts") or {}
        shot = (arts.get("screenshot") or {}).get("value") or {}
        if shot.get("data_base64"):
            (PNG / f"{path.stem}_{step['step_id']}.png").write_bytes(base64.b64decode(shot["data_base64"]))
        tree = ((arts.get("accessibility") or {}).get("value") or {}).get("text", "")
        for line in tree.splitlines():
            if UNNAMED.match(line):
                unnamed.add(line.strip())
    return {
        "console": sorted({e.get("text", "")[:140] for e in console}),
        "page_errors": sorted({str(e.get("text") or e.get("message"))[:140] for e in page_errors}),
        "unnamed": sorted(unnamed),
        "failed": failed,
    }


def main() -> None:
    label = sys.argv[1] if len(sys.argv) > 1 else "before"
    print("| Page | Viewport | Console errors | Page errors | Unnamed controls | Failed steps |")
    print("| --- | --- | --- | --- | --- | --- |")
    details: list[str] = []
    for path in sorted(OUT.glob(f"*_{label}.json")):
        page, viewport = path.stem.split("_")[:2]
        s = summarize(path)
        print(f"| {page} | {viewport} | {len(s['console'])} | {len(s['page_errors'])} | "
              f"{len(s['unnamed'])} | {len(s['failed'])} |")
        for key in ("console", "page_errors", "unnamed", "failed"):
            for item in s[key]:
                details.append(f"- {page} {viewport} {key}: {item}")
    print()
    print("\n".join(details))


if __name__ == "__main__":
    main()

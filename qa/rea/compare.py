"""Compare every before/after scenario pair with REA and summarise the result.

    python qa/rea/compare.py before after

Writes the full comparison to qa/out/<page>_<viewport>_compare.json and
prints one Markdown row per pair with the number of differences per
artifact kind.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

OUT = Path(__file__).parent.parent / "out"


def normalized(path: Path, tmp: Path) -> Path:
    data = json.loads(path.read_text("utf-8"))
    tmp.write_text(json.dumps(data.get("normalized_result", data)), "utf-8")
    return tmp


def kinds(result: dict) -> Counter:
    """Changed artifacts per kind across all aligned steps."""
    counts: Counter = Counter()
    for step in (result.get("normalized_result") or {}).get("steps", []):
        for diff in step.get("artifact_diffs", []):
            if diff.get("status") == "changed":
                counts[str(diff.get("artifact"))] += 1
    return counts


def main() -> None:
    before_label, after_label = sys.argv[1], sys.argv[2]
    rea = "rea.cmd" if os.name == "nt" else "rea"
    print("| Page | Viewport | Status | Differences by artifact |")
    print("| --- | --- | --- | --- |")
    for before in sorted(OUT.glob(f"*_{before_label}.json")):
        page, viewport = before.stem.split("_")[:2]
        after = OUT / f"{page}_{viewport}_{after_label}.json"
        if not after.exists():
            continue
        b = normalized(before, OUT / "_b.json")
        a = normalized(after, OUT / "_a.json")
        res = subprocess.run([rea, "compare-web-captures", str(b), str(a), "--json"],
                             capture_output=True, text=True, encoding="utf-8")
        target = OUT / f"{page}_{viewport}_compare.json"
        target.write_text(res.stdout or res.stderr, "utf-8")
        try:
            parsed = json.loads(res.stdout)
            nr = parsed.get("normalized_result") or {}
            align = nr.get("alignment") or {}
            status = f"{nr.get('overall_status')}, {align.get('status')} ({align.get('aligned_steps')} steps)"
        except json.JSONDecodeError:
            parsed, status = {}, f"error {res.returncode}"
        summary = ", ".join(f"{k} {v}" for k, v in sorted(kinds(parsed).items())) or "no changes"
        print(f"| {page} | {viewport} | {status} | {summary} |")
    for tmp in ("_a.json", "_b.json"):
        (OUT / tmp).unlink(missing_ok=True)


if __name__ == "__main__":
    main()

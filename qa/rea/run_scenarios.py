"""Run every REA browser scenario in qa/rea/ at two viewports.

    python qa/rea/run_scenarios.py before                     # local app
    python qa/rea/run_scenarios.py live --base https://<app>.streamlit.app/~/+

Output goes to qa/out/<page>_<viewport>_<label>.json (git ignored). Needs the
``rea`` CLI on PATH and a Chromium build (CHROME env var, else Playwright's).
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
OUT = HERE.parent / "out"
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}


def chrome_path() -> str:
    if os.environ.get("CHROME"):
        return os.environ["CHROME"]
    home = Path.home()
    hits = sorted(glob.glob(str(home / "AppData/Local/ms-playwright/chromium-*/chrome-win64/chrome.exe")))
    hits += sorted(glob.glob(str(home / ".cache/ms-playwright/chromium-*/chrome-linux*/chrome")))
    if not hits:
        sys.exit("No Chromium found; set CHROME")
    return hits[-1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("label")
    parser.add_argument("--base", default="http://127.0.0.1:8501")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    OUT.mkdir(exist_ok=True)
    rea = "rea.cmd" if os.name == "nt" else "rea"
    for file in sorted(HERE.glob("*.json")):
        name = file.stem
        if args.only and name not in args.only.split(","):
            continue
        spec = json.loads(file.read_text("utf-8"))
        for vp, (w, h) in VIEWPORTS.items():
            payload = {
                "browser": {"mode": "launch", "executable_path": chrome_path()},
                "start_url": {"url": f"{args.base.rstrip('/')}/{spec['path']}"},
                "environment": {
                    "viewport": {"width": w, "height": h, "device_scale_factor": 1},
                    "locale": "sv-SE",
                    "timezone": "Europe/Stockholm",
                },
                "actions": spec["actions"],
                "capture": spec["capture"],
                "command_timeout_ms": 60000,
            }
            tmp = OUT / f"_{name}_{vp}.input.json"
            tmp.write_text(json.dumps(payload), "utf-8")
            target = OUT / f"{name}_{vp}_{args.label}.json"
            print(f"{name} {vp} -> {target.name}", flush=True)
            res = subprocess.run(
                [rea, "capture-browser-scenario", str(tmp), "--detail", "complete", "--json"],
                capture_output=True, text=True, encoding="utf-8",
            )
            target.write_text(res.stdout or res.stderr, "utf-8")
            tmp.unlink()
            if res.returncode:
                print(f"  exit {res.returncode}: {(res.stderr or '')[:300]}")


if __name__ == "__main__":
    main()

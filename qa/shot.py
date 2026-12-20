"""Screenshot one page of the local app.

    python qa/shot.py Kalkyl out.png [--width 1440] [--height 900] [--dark] [--full]
                      [--click "role=tab:Bidragskalkyl"]
"""
from __future__ import annotations

import argparse

from playwright.sync_api import sync_playwright

parser = argparse.ArgumentParser()
parser.add_argument("path")
parser.add_argument("out")
parser.add_argument("--width", type=int, default=1440)
parser.add_argument("--height", type=int, default=900)
parser.add_argument("--dark", action="store_true")
parser.add_argument("--full", action="store_true")
parser.add_argument("--click", action="append", default=[])
parser.add_argument("--base", default="http://127.0.0.1:8501")
args = parser.parse_args()

url = f"{args.base}/{args.path}" + ("?tema=morkt" if args.dark else "")
with sync_playwright() as pw:
    browser = pw.chromium.launch()
    page = browser.new_page(viewport={"width": args.width, "height": args.height})
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.wait_for_selector("[data-testid='stMainBlockContainer']", timeout=90000)
    page.wait_for_timeout(4000)
    for spec in args.click:
        kind, _, rest = spec.partition("=")
        if kind == "role":
            role, _, name = rest.partition(":")
            page.get_by_role(role, name=name).first.click()
        else:
            page.locator(rest).first.click()
        page.wait_for_timeout(2500)
    exc = page.locator("[data-testid='stException']").count()
    page.screenshot(path=args.out, full_page=args.full)
    print(f"saved {args.out}; exceptions on page: {exc}; page errors: {len(errors)}")
    browser.close()

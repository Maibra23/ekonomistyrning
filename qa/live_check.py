"""Open every page of the live app with Playwright and record what loads.

REA's scenario capture stops at Streamlit Community Cloud's cross-origin
login hop, so the live checks use Playwright directly:

    python qa/live_check.py https://<app>.streamlit.app before

For each page and viewport it wakes the app if needed, waits for
``stMainBlockContainer`` (in the page or the app iframe), saves a screenshot
to qa/out/png/live_<page>_<viewport>_<label>.png and prints console errors.
"""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGES = ["Hem", "Kalkyl", "Investering", "Budget", "Standardkostnadsanalys", "Kunskapstest"]
VIEWPORTS = {"desktop": (1440, 900), "mobile": (390, 844)}
MAIN = "[data-testid='stMainBlockContainer']"
OUT = Path(__file__).parent / "out" / "png"


def wait_for_app(page, timeout_s: int = 120) -> bool:
    for _ in range(timeout_s):
        wake = page.get_by_role("button", name="get this app back up", exact=False)
        if wake.count() and wake.first.is_visible():
            wake.first.click()
        for frame in page.frames:
            try:
                if frame.locator(MAIN).count():
                    return True
            except Exception:
                pass
        page.wait_for_timeout(1000)
    return False


def main() -> None:
    base, label = sys.argv[1].rstrip("/"), sys.argv[2]
    OUT.mkdir(parents=True, exist_ok=True)
    print("| Page | Viewport | Loaded | Console errors | Page errors |")
    print("| --- | --- | --- | --- | --- |")
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for vp, (w, h) in VIEWPORTS.items():
            for name in PAGES:
                ctx = browser.new_context(viewport={"width": w, "height": h}, locale="sv-SE")
                page = ctx.new_page()
                console: list[str] = []
                errors: list[str] = []
                page.on("console", lambda m, c=console: c.append(m.text) if m.type == "error" else None)
                page.on("pageerror", lambda e, c=errors: c.append(str(e)))
                page.goto(f"{base}/{name}", wait_until="domcontentloaded", timeout=90000)
                ok = wait_for_app(page)
                page.wait_for_timeout(4000)
                page.screenshot(path=str(OUT / f"live_{name.lower()}_{vp}_{label}.png"), full_page=True)
                print(f"| {name} | {vp} | {'yes' if ok else 'NO'} | {len(console)} | {len(errors)} |")
                for msg in sorted(set(console))[:5]:
                    print(f"|  | | console: {msg[:120]} | | |")
                ctx.close()
        browser.close()


if __name__ == "__main__":
    main()

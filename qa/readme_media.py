"""Screenshots and the demo GIF for README.md (app on 127.0.0.1:8501).

    python qa/readme_media.py

Writes docs/images/{startsida,kalkylering,investering,budget}.png and
docs/images/demo.gif: direct material is raised from 850 to 935 kr and the
change flows through the marker, the huvudtal and the tape.
"""
from __future__ import annotations

from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

BASE = "http://127.0.0.1:8501"
IMAGES = Path(__file__).resolve().parent.parent / "docs" / "images"
MAIN = "[data-testid='stMainBlockContainer']"


def open_page(page, path: str) -> None:
    page.goto(f"{BASE}/{path}")
    page.wait_for_selector(MAIN, timeout=90_000)
    page.wait_for_timeout(4_000)


def shot(page, name: str, clip: dict | None = None) -> None:
    page.screenshot(path=str(IMAGES / name), clip=clip)


def frame(page, clip: dict) -> Image.Image:
    img = Image.open(BytesIO(page.screenshot(clip=clip))).convert("RGB")
    return img.resize((img.width * 2 // 3, img.height * 2 // 3), Image.LANCZOS)


def main() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        page = browser.new_page(viewport={"width": 1440, "height": 900}, locale="sv-SE")

        open_page(page, "Hem")
        shot(page, "startsida.png")
        open_page(page, "Investering")
        shot(page, "investering.png")
        open_page(page, "Budget")
        page.locator(".st-key-eks_stepper_3 button:visible >> nth=0").click()
        page.wait_for_timeout(3_000)
        page.mouse.move(5, 5)
        page.locator(".eks-taccount").first.scroll_into_view_if_needed()
        page.wait_for_timeout(800)
        shot(page, "budget.png")

        open_page(page, "Kalkyl")
        shot(page, "kalkylering.png")

        # Demo: change direct material and watch the result follow.
        clip = {"x": 256, "y": 0, "width": 1184, "height": 900}
        frames: list[Image.Image] = []
        durations: list[int] = []
        frames.append(frame(page, clip))
        durations.append(3_500)
        field = page.get_by_role("spinbutton", name="Direkt material (kr/styck)")
        field.click()
        field.fill("935")
        frames.append(frame(page, clip))
        durations.append(1_500)
        field.press("Enter")
        page.wait_for_timeout(900)
        for _ in range(6):
            frames.append(frame(page, clip))
            durations.append(500)
            page.wait_for_timeout(300)
        page.wait_for_timeout(1_500)
        frames.append(frame(page, clip))
        durations.append(6_000)
        page.locator(".eks-tape").first.scroll_into_view_if_needed()
        page.wait_for_timeout(1_000)
        frames.append(frame(page, clip))
        durations.append(6_000)
        browser.close()

    palette = [f.quantize(colors=128, method=Image.Quantize.MEDIANCUT) for f in frames]
    palette[0].save(
        IMAGES / "demo.gif", save_all=True, append_images=palette[1:],
        duration=durations, loop=0, optimize=True,
    )
    print(f"demo.gif {sum(durations) / 1000:.1f} s, {len(frames)} frames")


if __name__ == "__main__":
    main()

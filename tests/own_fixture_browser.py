"""Real local Chromium check of the custom numeric policy starter."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]

def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.environ.get("ASOF_CHROMIUM_EXECUTABLE"),
                                    args=["--no-sandbox", "--disable-dev-shm-usage"])
        for width in (1440, 390, 320, 280):
            page = browser.new_page(viewport={"width": width, "height": 900})
            errors, external = [], []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.on("request", lambda req: external.append(req.url) if req.url.startswith(("http://","https://")) else None)
            page.goto((ROOT / "docs/index.html").as_uri())
            page.get_by_role("link", name="Check your own numeric policy →").click()
            expect(page.locator("#value")).to_have_text("PASS")
            expect(page.locator("#evidence")).to_have_text("FAIL")
            expect(page.locator("#issues")).to_contain_text("FUTURE_KNOWLEDGE")
            assert "assert result['passed']" in page.locator("#code").input_value()
            page.select_option("#citation","old")
            expect(page.locator("#evidence")).to_have_text("PASS")
            page.locator("#cutoff").fill("2026-03-15")
            expect(page.locator("#issues")).to_contain_text("SUPERSEDED_KNOWLEDGE")
            page.select_option("#citation","new")
            expect(page.locator("#evidence")).to_have_text("PASS")
            page.locator("#new").fill("45")
            expect(page.locator("#value")).to_have_text("FAIL")
            page.locator("#observed").fill("45")
            expect(page.locator("#value")).to_have_text("PASS")
            page.locator("#cutoff").fill("2025-01-01")
            page.select_option("#status","abstain")
            page.select_option("#citation","")
            expect(page.locator("#value")).to_have_text("PASS")
            expect(page.locator("#evidence")).to_have_text("PASS")
            expect(page.locator("#observed")).to_be_disabled()
            page.locator("#corrected").fill("2025-01-01")
            expect(page.locator("#error")).to_contain_text("after the original")
            expect(page.locator("#code")).to_have_value("")
            expect(page.locator("#copy")).to_be_disabled()
            page.locator("#restore").click()
            expect(page.locator("#evidence")).to_have_text("FAIL")
            expect(page.locator("#copy")).to_be_enabled()
            page.locator("#copy").click()
            expect(page.locator("#copy-status")).not_to_have_text("")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            assert not external, external
            page.close()
        browser.close()
    print("Own-fixture browser: 4 sizes, pass/fail, correction, abstain, invalid state, code copy, no network.")

if __name__ == "__main__":
    main()

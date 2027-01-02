"""Real local Chromium check of the custom numeric or text policy starter."""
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
            page.get_by_role("link", name="Check your own AI answer →").click()
            expect(page.locator("#value")).to_have_text("PASS")
            expect(page.locator("#evidence")).to_have_text("FAIL")
            expect(page.locator("#issues")).to_contain_text("FUTURE_KNOWLEDGE")
            assert "raise SystemExit(0 if result['passed'] else 1)" in page.locator("#code").input_value()
            if width == 1440:
                # The demo's default citation is wrong: an optimized runtime
                # must still return failure rather than strip a Python assert.
                with page.expect_download() as default_info:
                    page.locator("#download").click()
                default_file = default_info.value
                import json, subprocess, sys
                default_run = subprocess.run(
                    [sys.executable, "-O", str(default_file.path())], cwd=ROOT,
                    text=True, capture_output=True, env={**os.environ, "PYTHONPATH": str(ROOT)})
                assert default_run.returncode == 1
                assert json.loads(default_run.stdout)["passed"] is False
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
            expect(page.locator("#download")).to_be_disabled()
            page.locator("#restore").click()
            expect(page.locator("#evidence")).to_have_text("FAIL")
            expect(page.locator("#copy")).to_be_enabled()
            page.locator("#copy").click()
            expect(page.locator("#copy-status")).not_to_have_text("")
            page.locator("#text-example").click()
            expect(page.locator("#kind")).to_have_value("text")
            expect(page.locator("#value")).to_have_text("PASS")
            expect(page.locator("#evidence")).to_have_text("FAIL")
            page.select_option("#citation","old")
            expect(page.locator("#evidence")).to_have_text("PASS")
            page.locator("#observed").fill("standard")
            expect(page.locator("#value")).to_have_text("FAIL")
            value = '  Café 🚀 "quoted" <test>  '
            for field in ("#old", "#new", "#observed"):
                page.locator(field).fill(value)
            expect(page.locator("#value")).to_have_text("PASS")
            expect(page.locator("#evidence")).to_have_text("PASS")
            expect(page.locator("#expected")).to_contain_text('Café 🚀')
            with page.expect_download() as info:
                page.locator("#download").click()
            download = info.value
            assert download.suggested_filename == "asof-policy-test.py"
            code = Path(download.path()).read_text(encoding="utf-8")
            assert code == page.locator("#code").input_value()
            assert code.isascii()
            # Run the actual downloaded bytes in the canonical Python grader.
            import json, subprocess, sys
            result = json.loads(subprocess.check_output([sys.executable, str(download.path())],
                                                        cwd=ROOT, text=True,
                                                        env={**os.environ, "PYTHONPATH": str(ROOT)}))
            assert result["passed"] and result["expected"]["value"] == value
            page.locator("#old").fill(" ")
            expect(page.locator("#error")).to_contain_text("nonblank")
            expect(page.locator("#download")).to_be_disabled()
            page.locator("#restore").click()
            expect(page.locator("#kind")).to_have_value("number")
            expect(page.locator("#evidence")).to_have_text("FAIL")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            assert not errors, errors
            assert not external, external
            page.close()
        browser.close()
    print("Own-fixture browser: 4 sizes, numeric/text pass/fail, correction, abstain, invalid states, copy/download, no network.")

if __name__ == "__main__":
    main()

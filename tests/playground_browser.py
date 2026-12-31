"""Optional actual Chromium DOM, responsive and share-state smoke (no network)."""
import json
import os
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]
URL = (ROOT / "docs/index.html").as_uri()


def main():
    with sync_playwright() as p:
        browser = p.chromium.launch(
            executable_path=os.environ.get("ASOF_CHROMIUM_EXECUTABLE"),
            args=["--no-sandbox", "--disable-dev-shm-usage"])
        errors, external = [], []
        try:
            for width, height in ((1440, 900), (390, 844), (320, 700)):
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on("pageerror", lambda error: errors.append(str(error)))
                page.on("request", lambda req: external.append(req.url)
                        if req.url.startswith(("http://", "https://")) else None)
                page.goto(URL)
                data = json.loads(page.locator("#fixture-data").text_content())["datasets"]
                for i, d in enumerate(data):
                    page.select_option("#dataset", str(i))
                    for j, c in enumerate(d["cases"]):
                        page.select_option("#scenario", str(j))
                        for mode, totals in d["context_metrics"].items():
                            page.select_option("#context-mode", mode)
                            assert page.locator("#metric-fixed").inner_text() == f'{d["after"]["passed"]}/{d["after"]["total"]}'
                            assert page.locator("#context-strict").inner_text() == f'{totals["strict_passed"]}/{totals["total"]}'
                            assert page.locator("#context-knowledge").inner_text() == (
                                "Knowledge: PASS" if c["contexts"][mode]["context_knowledge_ok"] else "Knowledge: FAIL")
                            fragment = urlencode(dict(dataset=d["key"], case=c["case_id"], context=mode))
                            assert page.url.endswith("#" + fragment), page.url
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (
                                width, i, j, mode)
                # Opening a saved link must reproduce the exact selected state.
                saved = page.url
                page.reload()
                assert page.url == saved
                assert page.locator("#dataset").input_value() == "1"
                assert page.locator("#scenario").input_value() == str(len(data[1]["cases"])-1)
                assert page.locator("#context-mode").input_value() == "future"
                page.evaluate("location.hash='dataset=invalid&case=invalid&context=__proto__'")
                page.wait_for_function("document.querySelector('#context-mode').value === 'latest'")
                assert page.locator("#dataset").input_value() == "0"
                assert page.locator("#scenario").input_value() == "0"
                assert page.locator("#metric-fixed").inner_text() == "36/36"
                if os.environ.get("ASOF_SCREENSHOT_DIR"):
                    page.screenshot(path=str(Path(os.environ["ASOF_SCREENSHOT_DIR"]) / f"asof-{width}.png"),
                                    full_page=True)
                page.goto((ROOT / "docs/memory.html").as_uri())
                memory = json.loads(page.locator("#memory-data").text_content())
                assert page.locator("#case").input_value() == "5"
                assert page.locator("#observed").inner_text() == "Pro"
                assert page.locator("#evidence-check").inner_text() == "Revision: FAIL"
                for j, c in enumerate(memory["cases"]):
                    page.select_option("#case", str(j))
                    for mode in memory["modes"]:
                        key = mode["key"]
                        page.select_option("#mode", key)
                        row = c["modes"][key]
                        for strong in (False, True):
                            page.locator("#fact-policy").set_checked(strong)
                            active = row["eligible"] if strong else row
                            summary = mode["eligible_summary"] if strong else mode["summary"]
                            assert page.locator("#overall").inner_text() == ("Overall: PASS" if active["passed"] else "Overall: FAIL")
                            assert page.locator("#context-check").inner_text() == ("No future evidence: PASS" if row["context_knowledge_ok"] else "No future evidence: FAIL")
                            assert page.locator("#total-strict").inner_text() == f'{summary["passed"]}/8'
                            if strong:
                                assert page.locator("#fact-check").inner_text() == ("Only eligible revisions: PASS" if active["context_fact_eligibility_ok"] else "Only eligible revisions: FAIL")
                            else:
                                assert page.locator("#fact-check").is_hidden()
                            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (width, j, key, strong)
                saved_memory = page.url
                page.reload()
                assert page.url == saved_memory
                assert page.locator("#case").input_value() == "7"
                assert page.locator("#mode").input_value() == "future-context"
                assert page.locator("#fact-policy").is_checked()
                page.goto((ROOT / "docs/memory.html").as_uri() + "#case=bad&mode=__proto__")
                expect(page.locator("#case")).to_have_value("5")
                expect(page.locator("#mode")).to_have_value("latest-only")
                expect(page.locator("#fact-policy")).not_to_be_checked()
                # Older shared fragments without a policy still use original known gate.
                page.goto((ROOT / "docs/memory.html").as_uri() + "#case=5&mode=known-history")
                expect(page.locator("#mode")).to_have_value("known-history")
                expect(page.locator("#overall")).to_have_text("Overall: PASS")
                expect(page.locator("#total-strict")).to_have_text("8/8")
                page.locator("#fact-policy").check()
                expect(page.locator("#overall")).to_have_text("Overall: FAIL")
                expect(page.locator("#total-strict")).to_have_text("1/8")
                page.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
    print("Chromium: 312 fixture/policy states, 3 viewport widths, reload, invalid fragments, no network requests.")


if __name__ == "__main__":
    main()

"""Optional actual Chromium DOM, responsive and share-state smoke (no network)."""
import json
import os
from pathlib import Path
from urllib.parse import urlencode

from playwright.sync_api import sync_playwright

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
                page.close()
            assert not errors, errors
            assert not external, external
        finally:
            browser.close()
    print("Chromium: 72 fixture states, 3 viewport widths, reload, invalid fragments, no network requests.")


if __name__ == "__main__":
    main()

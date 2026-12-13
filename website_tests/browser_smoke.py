"""Exercise the static site in a real Chrome session with only loopback requests."""

import json
from functools import partial
from itertools import product
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread

import arnio as ar
import pandas as pd
from playwright.sync_api import expect, sync_playwright

site = Path(__file__).resolve().parents[1] / "website"
handler = partial(SimpleHTTPRequestHandler, directory=str(site))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    browser = pw.chromium.launch(executable_path=which("google-chrome") or which("chromium"))
    page = browser.new_page(viewport={"width": 1600, "height": 960})
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        for path in sorted(site.glob("*.html")):
            page.goto(f"{origin}/{path.name}")
            expect(page.locator("h1")).to_have_count(1)
            expect(page.locator("main")).to_be_visible()

        page.goto(origin + "/docs.html")
        search = page.locator("#docs-search")
        page.keyboard.press("Control+k")
        expect(search).to_be_focused()
        search.fill("preview_keys")
        option = page.get_by_role("option").first
        expect(option).to_have_attribute("href", "api.html#keys")
        search.press("ArrowDown")
        expect(option).to_have_attribute("aria-selected", "true")
        search.press("Enter")
        page.wait_for_url("**/api.html#keys", timeout=5000)
        search.fill("Quick start")
        search.press("ArrowUp")
        search.press("Escape")
        expect(search).to_have_attribute("aria-expanded", "false")
        search.fill("Quick start")
        page.get_by_role("option").first.click()
        page.wait_for_url("**/docs.html#quickstart", timeout=5000)
        snippet = page.locator('[data-example="published-validate"]')
        snippet.locator("..").locator(".copy-btn").click(timeout=5000)
        expect(snippet.locator("..").locator(".copy-btn")).to_have_text("Copied!")
        copied = page.evaluate("navigator.clipboard.readText()")
        assert copied == snippet.text_content()
        assert 'orders = pd.DataFrame({"quantity": [2, -1, 4]})' in copied

        # Every state in the static exploration must agree with the installed API.
        page.goto(origin + "/docs.html#preview")
        demo = page.locator("#clean-demo")
        expect(demo).to_be_visible()
        ids = [" AC7", "ac7", "B2", "B2"]
        frame = pd.DataFrame({"id": ids})
        actions = ["strip_whitespace", "normalize_case", "drop_duplicates"]
        for state in product((False, True), repeat=4):
            for i, checked in enumerate(state):
                demo.get_by_role("checkbox").nth(i).set_checked(checked, timeout=5000)
            steps = [action for i, action in enumerate(actions) if state[i]]
            plan = ar.preview(frame, steps, key="id" if state[3] else None)
            counts = plan.summary()
            expect(demo.locator("#demo-decision")).to_have_text(counts["recommendation"])
            conflicts = counts["collision_events"] if state[3] else "unchecked"
            expect(demo.locator("#demo-counts")).to_have_text(
                f"Cell edits {counts['cell_edits']} · Key collisions {conflicts} · Rows removed {counts['rows_removed']}"
            )
            retained = ar.clean(frame, [step for step in steps if step != "drop_duplicates"])
            proposed = [json.dumps(value) for value in retained["id"]]
            assert demo.locator("tbody td:nth-child(3)").all_text_contents() == proposed
            assert demo.locator("tbody td:last-child").all_text_contents() == [
                "Remove" if i in plan.removed_positions else "Keep" for i in range(len(ids))
            ]
            code = demo.locator("#demo-code").text_content()
            assert f'steps = {json.dumps(steps, separators=(",", ":"))}' in code
            assert ('key="id"' in code) == state[3]
        print("All 16 interactive examples agree with the installed Arnio build.")

        page.set_viewport_size({"width": 390, "height": 844})
        expect(demo.get_by_role("checkbox").first).to_be_visible()
        demo.get_by_role("checkbox").nth(1).uncheck(timeout=5000)
        expect(demo.locator("#demo-decision")).to_have_text("REVIEW")
        bounds = demo.bounding_box()
        assert bounds and bounds["x"] >= 0 and bounds["x"] + bounds["width"] <= 391, bounds
        demo.locator(".copy-btn").click(timeout=5000)
        expect(demo.locator(".copy-btn")).to_have_text("Copied!")
        assert page.evaluate("navigator.clipboard.readText()") == demo.locator("#demo-code").text_content()
        page.goto(origin + "/index.html")
        page.locator(".nav-hamburger").click(timeout=5000)
        expect(page.locator("#mobile-navigation")).to_be_visible()
        page.locator('#mobile-navigation a[href="docs.html"]').click(timeout=5000)
        page.wait_for_url("**/docs.html", timeout=5000)
        assert not errors, errors
        print("All pages loaded. Search, links, clipboard and mobile navigation passed.")
    finally:
        browser.close()
        server.shutdown()

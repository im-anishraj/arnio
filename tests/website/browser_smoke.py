"""Exercise the static site in a real Chrome session with only loopback requests."""

import json
import os
import re
import subprocess
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import product
from pathlib import Path
from shutil import which
from threading import Thread

import pandas as pd
from playwright.sync_api import expect, sync_playwright

import arnio as ar

site = Path(__file__).resolve().parents[2] / "website"
handler = partial(SimpleHTTPRequestHandler, directory=str(site))
with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server, sync_playwright() as pw:
    Thread(target=server.serve_forever, daemon=True).start()
    origin = f"http://127.0.0.1:{server.server_port}"
    chrome = os.environ.get("CHROME_BIN") or which("google-chrome") or which("chromium")
    browser = pw.chromium.launch(executable_path=chrome)
    page = browser.new_page(viewport={"width": 1600, "height": 960})
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=origin)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(origin + "/") else r.abort())
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    try:
        page.emulate_media(color_scheme="dark")
        for path in sorted(site.glob("*.html")):
            page.goto(f"{origin}/{path.name}")
            expect(page.locator("h1")).to_have_count(1)
            expect(page.locator("main")).to_be_visible()
            expect(page.locator("html")).to_have_css("color-scheme", re.compile(r"^(only light|light only)$"))
            expect(page.locator("html")).to_have_css("background-color", "rgb(255, 255, 255)")
            expect(page.locator(".theme-toggle")).to_have_count(0)
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.fonts.check('16px Geist')"), path.name
            for width in (320, 390, 768, 1024, 1600):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth"
                ), (path.name, width)
                if path.name == "index.html":
                    expect(page.locator(".hero h1")).to_have_css("text-align", "center")
                    expect(page.locator(".data-wave canvas")).to_be_visible()
                    actions = page.locator(".hero-actions").bounding_box()
                    center = page.evaluate("document.documentElement.clientWidth / 2")
                    assert actions and abs(actions["x"] + actions["width"] / 2 - center) < 1

        page.emulate_media(reduced_motion="no-preference")
        page.goto(origin + "/index.html")
        page.locator(".announcement button").click()
        expect(page.locator(".announcement")).to_have_count(0)
        for preference in ("no-preference", "reduce"):
            page.emulate_media(reduced_motion=preference)
            expect(page.locator(".data-wave canvas")).to_be_visible()
            expect(page.locator(".hero canvas")).to_have_count(1)
            expect(page.locator("#pixel-blast, .motion-control, .data-wave i")).to_have_count(0)
            # The blocks move inside the canvas. The canvas itself stays fixed.
            moving = page.locator(".data-wave canvas").evaluate(
                """async canvas => {
                    const nextFrame = () => new Promise(requestAnimationFrame);
                    await nextFrame();
                    await nextFrame();
                    const before = canvas.toDataURL();
                    for (let i = 0; i < 8; i++) await nextFrame();
                    return before !== canvas.toDataURL();
                }"""
            )
            assert moving == (preference == "no-preference"), preference

        expect(page.locator(".site-loader")).to_have_count(0)
        expect(page.locator(".tour")).to_have_css("transform", "matrix(1, 0, 0, 1, 0, 0)")
        play = page.locator(".tour-play")
        tour = page.locator(".tour-window")
        play.click()
        expect(tour).to_have_attribute("data-step", "1")
        expect(play).to_contain_text("Pause")
        play.click()
        expect(play).to_contain_text("Resume")
        for step in ("2", "3", "0"):
            page.locator(".tour-next").click()
            expect(tour).to_have_attribute("data-step", step)
        expect(play).to_contain_text("Play demo")
        page.get_by_role("button", name="Next example").click()
        expect(page.locator("#clean")).to_be_visible()
        page.get_by_role("button", name="Previous example").click()
        expect(page.locator("#validate")).to_be_visible()
        page.locator("#tab-validate").click()
        expect(page.locator("#validate h2")).to_be_in_viewport()
        page.locator("#toggle-qty").click()
        expect(page.locator("#qty-result")).to_have_text("All 3 rows passed")
        page.locator("#validate .copy-btn").click()
        expect(page.locator("#validate .copy-btn")).to_have_text("Copied!")
        fixed = page.evaluate("navigator.clipboard.readText()")
        assert "[2, 1, 4]" in fixed and "# True" in fixed
        page.locator("#toggle-qty").click()
        expect(page.locator("#qty-result")).to_contain_text("failed")
        page.get_by_role("spinbutton", name="Service 1").fill("0")
        expect(page.locator("#qty-result")).to_contain_text("Rows 1, 2 failed")
        page.get_by_role("spinbutton", name="Service 2").fill("2.5")
        expect(page.locator("#validate .copy-btn")).to_be_disabled()
        page.locator("#toggle-qty").click()
        expect(page.locator("#validate .copy-btn")).to_be_enabled()
        expect(page.locator("#validate code")).to_contain_text("[2, -1, 4]")
        page.locator("#tab-validate").press("ArrowRight")
        expect(page.locator("#clean h2")).to_be_in_viewport()
        clean = page.locator('#clean [data-example="published-clean"]')
        clean.locator("..").locator(".copy-btn").click()
        expect(clean.locator("..").locator(".copy-btn")).to_have_text("Copied!")
        copied = page.evaluate("navigator.clipboard.readText()")
        assert "# ['Ada', 'Lin']" in copied
        assert copied.replace("\r\n", "\n") == clean.text_content()
        page.locator("#tab-clean").press("End")
        expect(page.locator("#preview")).to_be_visible()
        page.locator("#tab-preview").press("Home")
        expect(page.locator("#validate")).to_be_visible()
        print("Hero motion preferences and keyboard example selection passed.")

        page.emulate_media(reduced_motion="no-preference")
        prompt = (site / "install-prompt.txt").read_text(encoding="utf-8").strip()
        for path in ("index.html", "agents.html"):
            page.goto(f"{origin}/{path}")
            button = page.locator("[data-copy-prompt]")
            button.click()
            expect(button).to_have_text("Prompt copied!")
            assert page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n") == prompt
        page.goto(origin + "/index.html")
        page.locator(".hero .btn-primary").click()
        page.wait_for_url("**/docs.html#install")
        copy_link = page.get_by_role("button", name="Copy link to Install Arnio")
        copy_link.click()
        expect(copy_link).to_contain_text("Link copied")
        assert page.evaluate("navigator.clipboard.readText()") == origin + "/docs.html#install"
        for manager in ("uv", "Poetry", "pip"):
            page.get_by_role("button", name=manager, exact=True).click()
            panel = page.locator("[data-manager]:visible")
            expect(panel).to_have_count(1)
            expect(panel).to_have_attribute("data-manager", manager)
            prefix = "" if manager == "pip" else manager.lower() + " run "
            expected = [prefix + "python -m arnio " + args for args in ("--version", "demo --no-input")]
            assert page.locator('[data-example="demo"]').text_content().splitlines() == expected
            panel.locator(".copy-btn").click()
            expect(panel.locator(".copy-btn")).to_have_text("Copied!")
            assert page.evaluate("navigator.clipboard.readText()") == panel.locator("code").text_content()
        page.goto(origin + "/index.html")
        page.locator(".hero .btn-secondary").click()
        page.wait_for_url("**/docs.html")
        page.reload()
        expect(page.locator("html")).to_have_css("color-scheme", re.compile(r"^(only light|light only)$"))
        page.locator(".resources summary").hover()
        expect(page.locator(".resource-list")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(".resource-list")).not_to_be_visible()
        print("All pages fit five widths and stay light. Homepage links and Resources passed.")

        page.goto(origin + "/docs.html")
        search = page.locator("#docs-search")
        page.keyboard.press("Control+k")
        expect(search).to_be_focused()
        search.fill("arnio steps")
        expect(page.get_by_role("option").first).to_have_attribute("href", "docs.html#cli")
        search.press("ArrowDown")
        search.press("Enter")
        page.wait_for_url("**/docs.html#cli", timeout=5000)
        cli = page.locator('[data-example="cli"]')
        expect(cli).to_be_in_viewport()
        cli_copy = cli.locator("..").locator(".copy-btn")
        cli_copy.click()
        expect(cli_copy).to_have_text("Copied!")
        assert page.evaluate("navigator.clipboard.readText()").splitlines() == [
            "arnio --version", "arnio -v", "arnio --help", "arnio steps", "arnio info"
        ]
        print("CLI search, navigation and copied commands passed.")

        search.fill("Apache license")
        page.get_by_role("option").first.click()
        page.wait_for_url("**/about.html#license", timeout=5000)
        expect(page.locator("#license")).to_be_in_viewport()
        page.goto(origin + "/docs.html")
        search.fill("pandas merge validate")
        expect(page.get_by_role("option").first).to_have_attribute(
            "href", "docs.html#merge-preview"
        )
        search.fill("preview_keys")
        option = page.get_by_role("option").first
        expect(option).to_have_attribute("href", "api.html#keys")
        search.press("ArrowDown")
        expect(option).to_have_attribute("aria-selected", "true")
        search.press("Enter")
        page.wait_for_url("**/api.html#keys", timeout=5000)
        # The URL can change before Chrome finishes revealing the new document.
        # Let the transition settle before navigating again or resizing.
        page.evaluate("() => document.activeViewTransition?.finished")
        search.fill("Quick start")
        search.press("ArrowUp")
        search.press("Escape")
        expect(search).to_have_attribute("aria-expanded", "false")
        search.fill("Quick start")
        page.get_by_role("option").first.click()
        page.wait_for_url("**/docs.html#quickstart", timeout=5000)
        page.evaluate("() => document.activeViewTransition?.finished")
        snippet = page.locator('[data-example="published-validate"]')
        page.set_viewport_size({"width": 390, "height": 844})
        wrap = snippet.locator("../..").locator(".wrap-code")
        wrap.click(timeout=5000)
        expect(wrap).to_have_attribute("aria-pressed", "true")
        assert snippet.locator("..").evaluate("el => el.scrollWidth <= el.clientWidth + 1")
        snippet.locator("..").locator(".copy-btn").click(timeout=5000)
        expect(snippet.locator("..").locator(".copy-btn")).to_have_text("Copied!")
        copied = page.evaluate("navigator.clipboard.readText()")
        assert copied.replace("\r\n", "\n") == snippet.text_content()
        page.set_viewport_size({"width": 1600, "height": 960})
        assert 'services = pd.DataFrame({"workers": [2, -1, 4]})' in copied

        for role, target in (
            ("Developers", "deployments"),
            ("Data scientists", "model-evaluation"),
            ("Data analysts", "experiment-attribution"),
        ):
            page.goto(origin + "/index.html#workflows")
            page.locator(".workflow").filter(has_text=role).click()
            page.wait_for_url(f"**/docs.html#{target}")
            snippet = page.locator(f'[data-example="{target}"]')
            expect(snippet).to_be_visible()
            snippet.locator("..").locator(".copy-btn").click()
            expect(snippet.locator("..").locator(".copy-btn")).to_have_text("Copied!")
            copied = page.evaluate("navigator.clipboard.readText()")
            assert copied.replace("\r\n", "\n") == snippet.text_content()
            assert "require_match=" in copied
            expect(page.locator(f'[data-output="{target}"]')).to_be_visible()
        print("Developer, model evaluation and experiment guides linked and copied.")

        page.goto(origin + "/index.html#merge-playground")
        merge = page.locator("#merge-playground")
        orders = pd.DataFrame({"id": ["AC7", "b2", "c3"], "amount": [8000, 5000, 2000]})
        for state in product((False, True), repeat=4):
            lower, duplicate, missing, inner = state
            for i, checked in enumerate(state):
                merge.get_by_role("checkbox").nth(i).set_checked(checked, timeout=5000)
            keys = ["AC7", "ac7", "b2"] + ([] if missing else ["c3"]) + (["b2"] if duplicate else [])
            customers = pd.DataFrame({"id": keys})
            how = "inner" if inner else "left"
            plan = ar.preview_merge(
                orders, customers, on="id", how=how, steps=["lower"] if lower else [],
                protect=["amount"], validate="m:1",
            )
            expect(merge).to_have_attribute("data-state", plan.summary()["recommendation"])
            expect(merge).to_have_attribute("data-total", str(plan.totals["amount"].after))
            expect(merge.locator("tbody tr")).to_have_count(plan.expected_rows)
            assert ("Ravi" in merge.locator("tbody").inner_text()) == bool(plan.reassignments)
            source = merge.locator("#merge-python").text_content()
            compile(source, "playground", "exec")
            assert f'how="{how}"' in source
            assert ('steps=["lower"]' in source) == lower
        merge.locator("summary").click()
        page.set_viewport_size({"width": 320, "height": 740})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        merge.locator(".copy-btn").click(timeout=5000)
        expect(merge.locator(".copy-btn")).to_have_text("Copied!")
        assert page.evaluate("navigator.clipboard.readText()").replace("\r\n", "\n") == source
        page.set_viewport_size({"width": 1600, "height": 960})
        print("All 16 merge playground settings agree with the installed build.")

        # A different directory row can still represent the same depot.
        page.emulate_media(reduced_motion="reduce")
        page.goto(origin + "/index.html")
        page.locator('.announcement a[href="challenge.html"]').click()
        page.wait_for_url("**/challenge.html")
        page.evaluate("() => document.activeViewTransition?.finished")
        page.set_viewport_size({"width": 320, "height": 740})
        for index, (moved, reassigned) in enumerate([(42, 42), (17, 17), (0, 30)], 1):
            expect(page.locator("#round")).to_have_text(f"Round {index} of 3")
            page.get_by_role("button", name=f"{moved} units", exact=True).click()
            expect(page.locator("#verdict")).to_have_text(
                f"Correct! {moved} of 53 units change depots."
            )
            expect(page.locator("#score")).to_have_text(f"{index}/{index} correct")
            page.locator("#python-details summary").click()
            source = page.locator("#python").text_content()
            result = subprocess.run(
                [sys.executable, "-I", "-c", source],
                check=True, capture_output=True, text=True, timeout=45,
            )
            assert result.stdout.splitlines()[:2] == [
                f"Units changing depots {moved}", "Total units 53"
            ]
            assert f"'units': 53 -> 53   Reassigned: {reassigned}" in result.stdout
            assert "Recommendation: BLOCKED" in result.stdout
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.locator("#share").click()
            expect(page.locator("#share")).to_have_text("Copied!")
            copied = page.evaluate("navigator.clipboard.readText()")
            assert copied.endswith("https://arnio.site/challenge.html")
            assert ("3/3" in copied) == (index == 3)
            page.locator("#next").click()
        expect(page.locator("#round")).to_have_text("Round 1 of 3")
        page.get_by_role("button", name="11 units").click()
        expect(page.locator("#score")).to_have_text("0/1 correct")
        expect(page.locator("#verdict")).to_contain_text("You picked 11")
        page.set_viewport_size({"width": 1600, "height": 960})
        page.emulate_media(reduced_motion="no-preference")
        print("Three dispatch rounds, Python examples, sharing and replay passed.")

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
        # The Windows clipboard represents line breaks as CRLF.
        copied = page.evaluate("navigator.clipboard.readText()")
        assert copied.replace("\r\n", "\n") == demo.locator("#demo-code").text_content()
        page.goto(origin + "/index.html")
        page.locator(".nav-hamburger").click(timeout=5000)
        expect(page.locator("#mobile-navigation")).to_be_visible()
        page.locator(".mobile-resources summary").click()
        expect(page.locator('.mobile-resources a[href="community.html"]')).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#mobile-navigation")).not_to_be_visible()
        expect(page.locator(".nav-hamburger")).to_be_focused()
        page.locator(".nav-hamburger").click(timeout=5000)
        page.locator('#mobile-navigation a[href="docs.html"]').click(timeout=5000)
        page.wait_for_url("**/docs.html", timeout=5000)
        assert not errors, errors
        print("All pages loaded. Search, links, clipboard and mobile navigation passed.")
    finally:
        browser.close()
        server.shutdown()

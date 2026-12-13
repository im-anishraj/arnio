"""Exercise the static site in a real Chrome session with only loopback requests."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import which
from threading import Thread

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
            page.evaluate("document.fonts.ready")
            assert page.evaluate("document.fonts.check('16px Geist')"), path.name
            for width in (320, 390, 768, 1024, 1600):
                page.set_viewport_size({"width": width, "height": 900})
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth"
                ), (path.name, width)

        page.emulate_media(reduced_motion="no-preference")
        page.goto(origin + "/index.html")
        expect(page.locator("html")).to_have_attribute("data-theme", "light")
        motion = page.locator(".motion-control")
        canvas = page.locator("#antigravity canvas")
        if page.evaluate("!!document.createElement('canvas').getContext('webgl2')"):
            expect(canvas).to_be_visible()
            expect(motion).to_be_visible()
            motion.click()
            expect(canvas).to_have_count(0)
            expect(motion).to_have_attribute("aria-label", "Play animation")
            motion.click()
            expect(canvas).to_be_visible()
            expect(motion).to_have_attribute("aria-label", "Pause animation")
        page.emulate_media(reduced_motion="reduce")
        expect(motion).to_be_hidden()
        expect(canvas).to_have_count(0)
        still = page.locator("#antigravity").evaluate("el => getComputedStyle(el).backgroundImage")
        assert "antigravity-light.webp" in still

        page.locator("#tab-validate").click()
        expect(page.locator("#validate h2")).to_be_in_viewport()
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
        print("Motion controls, reduced motion and keyboard example selection passed.")

        page.emulate_media(reduced_motion="no-preference")
        page.locator(".hero .btn-primary").click()
        page.wait_for_url("**/docs.html#install")
        page.goto(origin + "/index.html")
        page.locator(".hero .btn-secondary").click()
        page.wait_for_url("**/docs.html")
        previous = page.locator("html").get_attribute("data-theme")
        page.locator(".theme-toggle").click()
        theme = page.locator("html").get_attribute("data-theme")
        assert theme in {"light", "dark"} and theme != previous
        page.reload()
        expect(page.locator("html")).to_have_attribute("data-theme", theme)
        print("All pages fit five viewport widths. Both homepage links and theme persistence passed.")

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
        assert 'orders = pd.DataFrame({"quantity": [2, -1, 4]})' in copied

        page.set_viewport_size({"width": 390, "height": 844})
        page.goto(origin + "/index.html")
        page.locator(".nav-hamburger").click(timeout=5000)
        expect(page.locator("#mobile-navigation")).to_be_visible()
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

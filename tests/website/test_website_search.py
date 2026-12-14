import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_docs_and_api_load_search_js():
    docs_html = (REPO_ROOT / "website" / "docs.html").read_text(encoding="utf-8")
    api_html = (REPO_ROOT / "website" / "api.html").read_text(encoding="utf-8")

    assert "js/search.js" in docs_html
    assert "js/search.js" in api_html


def test_search_js_contains_keyboard_accessibility():
    search_js = (REPO_ROOT / "website" / "js" / "search.js").read_text(encoding="utf-8")

    assert "aria-controls" in search_js
    assert "aria-expanded" in search_js
    assert "aria-selected" in search_js
    assert re.search(r'''e\.key\.toLowerCase\(\)\s*===\s*(['"])k\1''', search_js)
    assert "ArrowDown" in search_js
    assert "ArrowUp" in search_js
    assert "Enter" in search_js
    assert "Escape" in search_js


def test_search_index_contains_docs_and_api_targets():
    search_js = (REPO_ROOT / "website" / "js" / "search.js").read_text(encoding="utf-8")

    assert "docs.html#install" in search_js
    assert "docs.html#quickstart" in search_js
    assert "api.html#io" in search_js
    assert "api.html#frame" in search_js


def test_every_search_result_has_a_destination():
    site = REPO_ROOT / "website"
    js = (site / "js" / "search.js").read_text(encoding="utf-8")
    results = re.findall(r'''page:\s*(['"])([^'"#]+)#([^'"]+)\1''', js)
    assert len(results) == js.count("page:") > 0
    for _, page, fragment in results:
        assert f'id="{fragment}"' in (site / page).read_text(encoding="utf-8")


def test_content_pages_declare_their_own_canonical_url():
    for path in (REPO_ROOT / "website").glob("*.html"):
        content = path.read_text(encoding="utf-8")
        if path.name == "404.html":
            assert 'name="robots" content="noindex"' in content
            continue
        slug = "" if path.name == "index.html" else path.name
        url = f"https://arniolib.vercel.app/{slug}"
        assert f'rel="canonical" href="{url}"' in content
        assert f'property="og:url" content="{url}"' in content

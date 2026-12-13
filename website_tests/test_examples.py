"""Exercise copyable snippets using the installed package, away from the source tree."""

import html
import re
import subprocess
import sys
from pathlib import Path

import pytest

SITE = Path(__file__).resolve().parents[1] / "website"


def run_example(page, example, assertions):
    source = (SITE / page).read_text(encoding="utf-8")
    pattern = rf'<code class="language-python" data-example="{example}">(.*?)</code>'
    (snippet,) = re.findall(pattern, source, re.DOTALL)
    subprocess.run(
        [sys.executable, "-I", "-c", html.unescape(snippet) + "\n" + assertions],
        check=True,
        timeout=45,
    )


@pytest.mark.parametrize("page", ["index.html", "docs.html"])
def test_published_quick_start(page):
    run_example(page, "published-validate", "assert not result.passed and result.issues")


@pytest.mark.parametrize("page", ["index.html", "docs.html"])
def test_published_cleaning(page):
    run_example(
        page,
        "published-clean",
        'assert cleaned["name"].tolist() == ["Ada", "Lin"]',
    )


@pytest.mark.parametrize("page", ["index.html", "docs.html"])
def test_development_preview(page):
    run_example(
        page,
        "development-keys",
        """assert plan.blocked
assert plan.existing_duplicates == ((2, 3),)
assert plan.collisions == (ar.Collision(2, "lower", (0, 1)),)
assert customers.iloc[0, 0] == " AC7"
""",
    )

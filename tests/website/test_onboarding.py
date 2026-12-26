"""Verify the install instructions and the 2.6 guide against the installed package."""

import html
import json
import re
import subprocess
import sys
from pathlib import Path
from xml.etree import ElementTree

import pytest

SITE = Path(__file__).resolve().parents[2] / "website"


def read(name):
    return (SITE / name).read_text(encoding="utf-8")


def test_headline_matches_readme_and_site():
    tagline = "Trust every DataFrame."
    headline = f"Arnio — {tagline}"
    assert f"# {headline}" in read("../README.md").splitlines()
    assert read("llms.txt").splitlines()[0] == f"# {headline}"
    assert f"<title>{headline}</title>" in read("index.html")
    for page in SITE.glob("*.html"):
        content = read(page.name)
        assert f"<p>{tagline}</p>" in content, page
        alt = headline
        if page.name == "challenge.html":
            alt = "Arnio pandas merge challenge. Three parcels, 53 units. Which ones change depots?"
        for tag in ("og:image:alt", "twitter:image:alt"):
            assert re.search(rf'{tag}"\s+content="{re.escape(alt)}"', content), page


def test_license_links_match_the_project_and_preserve_the_original_notice():
    base = "https://github.com/im-anishraj/arnio/blob"
    for name in ("../README.md", "about.html", "llms.txt"):
        content = read(name)
        for link in ("main/LICENSE", "main/NOTICE.txt", "v2.5.0/LICENSE"):
            assert f"{base}/{link}" in content, name
    for page in SITE.glob("*.html"):
        footer = read(page.name).split("<footer", 1)[1]
        assert 'href="about.html#license"' in footer, page
        assert "Apache License 2.0" in footer, page


def test_brand_assets_match_originals():
    for filename in ("assets/Icon.png", "assets/arnio_banner.png"):
        assert (SITE / filename).read_bytes() == (SITE.parent / filename).read_bytes()
        assert f'href="{filename}" download' in read("about.html")
    for page in SITE.glob("*.html"):
        content = read(page.name)
        assert content.count('src="assets/Icon.png"') >= 3, page
        image = "merge-challenge.png" if page.name == "challenge.html" else "arnio_banner.png"
        assert (SITE / "assets" / image).is_file()
        for tag in ("og:image", "twitter:image"):
            banner = re.escape(f"https://arnio.site/assets/{image}")
            assert re.search(rf'{tag}"\s+content="{banner}"', content), page


def test_challenge_entry_points_and_preview():
    for name in ("docs.html", "index.html"):
        assert 'href="challenge.html"' in read(name)
    assert "https://arnio.site/challenge.html" in read("../README.md")
    assert "challenge.html#main-content" in read("js/search.js")
    assert "https://github.com/im-anishraj/arnio/discussions/3327" in read("challenge.html")
    image = (SITE / "assets/merge-challenge.png").read_bytes()
    assert image.startswith(b"\x89PNG\r\n\x1a\n")
    assert int.from_bytes(image[16:20], "big") == 1200
    assert int.from_bytes(image[20:24], "big") == 630


def test_light_scheme_is_set_before_scripts():
    for page in SITE.glob("*.html"):
        content = read(page.name)
        head = content.split("</head>")[0]
        meta = '<meta name="color-scheme" content="only light"'
        assert meta in head.split("<script", 1)[0], page
        assert "theme-toggle" not in content and "js/theme.js" not in content, page


def test_only_the_homepage_loads_the_inline_intro():
    for page in SITE.glob("*.html"):
        content = read(page.name)
        expected = 1 if page.name == "index.html" else 0
        assert content.count('href="css/transition.css?') == expected, page
        assert content.count('src="js/page-transition.js?') == expected, page
    home = read("index.html")
    assert home.index('class="hero-lockup"') < home.index('src="js/page-transition.js')


def test_benchmark_picker_matches_the_published_million_row_results():
    table = read("benchmarks.html").split('<table class="timings">')[1].split("</table>")[0]
    results = re.findall(
        r'<th scope="row">([^<]+)</th><td>([\d.]+)</td><td>([\d.]+)</td>'
        r'<td><strong>([\d.]+)\N{MULTIPLICATION SIGN}</strong>',
        table,
    )
    options = re.findall(
        r'<option data-arnio="([\d.]+)" data-pandas="([\d.]+)">([^<]+)</option>',
        read("index.html"),
    )
    assert len(options) == len(results) == 12
    assert [
        (name, arnio, pandas, f"{float(pandas) / float(arnio):.2f}")
        for arnio, pandas, name in options
    ] == results


def example(page, name):
    (source,) = re.findall(rf'data-example="{name}">(.*?)</code>', read(page), re.S)
    return html.unescape(source)


@pytest.mark.parametrize("page", ["index.html", "agents.html"])
def test_install_prompt(page):
    ((element, source),) = re.findall(
        r'<(template|pre) id="install-prompt">(.*?)</\1\s*>', read(page), re.S
    )
    # Browsers strip a single leading newline inside a pre element.
    if element == "pre":
        source = source.removeprefix("\n")
    assert html.unescape(source) == read("install-prompt.txt").strip()
    assert "data-copy-prompt" in read(page)
    assert "arnio>=2.6,<3" in read("install-prompt.txt")


def test_agent_installation_steps_match_guide():
    commands = example("docs.html", "demo")
    assert commands == example("agents.html", "agent-verify")
    assert commands in read("llms.txt")
    for command in commands.splitlines():
        assert command in read("install-prompt.txt")
        executable, *args = command.split()
        assert executable == "python"
        assert args in (["-m", "arnio", "--version"], ["-m", "arnio", "demo", "--no-input"])
        subprocess.run([sys.executable, "-I", *args], check=True, timeout=45)
    for name in ("install", "install-uv", "install-poetry"):
        assert example("docs.html", name) in read("llms.txt")


def test_merge_guide_shows_a_changed_match_despite_unique_right_keys():
    source = example("docs.html", "merge-identity")
    assert source in read("llms.txt")
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            source + '\nassert orders["id"].tolist() == ["AC7", "b2"]',
        ],
        capture_output=True,
        text=True,
        check=True,
        timeout=45,
    )
    assert result.stdout.splitlines() == ["['Ravi', 'Ira'] 100", "True 80"]


def test_discovery_links_share_the_public_domain():
    home = "https://arnio.site/"
    assert f"Sitemap: {home}sitemap.xml" in read("robots.txt")
    metadata = json.loads(
        read("index.html")
        .split('<script type="application/ld+json">')[1]
        .split("</script>")[0]
    )
    assert metadata["url"] == home
    assert metadata["logo"].startswith(home)
    for name in ("llms.txt", "install-prompt.txt", "../README.md", "../pyproject.toml"):
        assert home in read(name)
        assert "arniolib.vercel.app" not in read(name)


@pytest.mark.parametrize(
    "name, checks",
    [
        ("deployments", """assert plan.blocked and plan.unmatched_left == (2, 3)
assert plan.totals["requests"].unmatched == 500
assert plan.totals["requests"].before == plan.totals["requests"].after == 1000
assert plan.coverage["left"]["rate"] == 0.5"""),
        ("model-evaluation", """assert plan.blocked and plan.unmatched_left == plan.unmatched_right == (3,)
assert len(joined) == 3 and joined.label.eq(joined.pred).all()
assert plan.coverage["left"]["matched"] == 3
assert plan.coverage["right"]["rate"] == 0.75"""),
        ("experiment-attribution", """assert plan.blocked and plan.unmatched_left == (1,)
assert plan.totals["clicks"].unmatched == 100
naive = events.merge(assignments, on="user", validate="m:1")
assert naive.groupby("variant").clicks.sum()["A"] == 104
attributed = events.merge(assignments, on=["test", "user"], validate="m:1")
assert attributed.groupby("variant").clicks.sum()["A"] == 4"""),
    ],
)
def test_workflow_examples_match_readme_and_run_independently(name, checks):
    source = example("docs.html", name)
    (output,) = re.findall(rf'<samp data-output="{name}">(.*?)</samp>', read("docs.html"), re.S)
    assert f"```python\n{source}\n```\n\n```text\n{output}\n```" in read("../README.md")
    for page in ("index.html", "js/search.js", "llms.txt"):
        assert f"docs.html#{name}" in read(page)
    result = subprocess.run(
        [sys.executable, "-I", "-c", source + "\n" + checks],
        capture_output=True, text=True, check=True, timeout=45,
    )
    assert result.stdout.splitlines() == output.splitlines()


def test_deployment_recovery_uses_the_original_inputs():
    original = example("docs.html", "deployments")
    recovery = example("docs.html", "deployments-repaired")
    assert f"```python\n{recovery}\n```" in read("../README.md")
    checks = """
assert len(attributed) == 4 and attributed.requests.sum() == 1000
assert fixed.coverage["left"]["rate"] == 1
assert len(builds) == 2
"""
    subprocess.run(
        [sys.executable, "-I", "-c", original + "\n" + recovery + checks],
        check=True, timeout=45,
    )


def test_doctor_examples_match_visible_findings():
    source = example("docs.html", "doctor")
    for page in ("index.html", "agents.html", "api.html"):
        assert example(page, "doctor") == source
    assert source in read("llms.txt")
    checks = """
summary = report.summary()
assert not report.passed
assert summary["missing_values"] == summary["invalid_emails"] == 1
assert {f["issue"]: f["count"] for f in summary["findings"]} == {
    "Repeated key": 2, "Invalid email format": 1, "Missing values": 1
}
pd.testing.assert_frame_equal(accounts, pd.DataFrame({
    "id": [101, 102, 102],
    "email": ["a@example.org", "bad", None],
}))
"""
    subprocess.run([sys.executable, "-I", "-c", source + checks], check=True, timeout=45)
    report = read("examples/data-doctor.html")
    assert "3 findings" in report
    assert "a@example.org" not in report


def test_guard_example_blocks_an_experiment_reassignment():
    source = example("docs.html", "guard")
    checks = """
assert result.blocked and result.impact_total == 42
assert result.changed == 1 and approved.variant.tolist() == ["A", "B", "A"]
"""
    subprocess.run([sys.executable, "-I", "-c", source + checks], check=True, timeout=45)


def test_guard_commands_match_the_documented_decision(tmp_path):
    approved = "user_id,variant,sessions\n101,A,42\n102,B,15\n103,A,8\n"
    (tmp_path / "approved.csv").write_text(approved, encoding="utf-8")
    (tmp_path / "today.csv").write_text(
        approved.replace("101,A", "101,B"), encoding="utf-8"
    )
    learn, guard = example("docs.html", "guard-cli").splitlines()
    for command, code in ((learn, 0), (guard, 1)):
        executable, *args = command.split()
        assert executable == "arnio"
        result = subprocess.run(
            [sys.executable, "-I", "-m", "arnio", *args],
            cwd=tmp_path,
            timeout=45,
            capture_output=True,
            check=False,
        )
        assert result.returncode == code, result.stderr
    data = json.loads(result.stdout)
    assert data["status"] == "BLOCKED" and data["changed"] == 1
    assert data["impact_total"] == "42"


def test_site_discovery():
    urls = {entry.text for entry in ElementTree.parse(SITE / "sitemap.xml").iterfind(".//{*}loc")}
    expected = set()
    for page in SITE.glob("*.html"):
        if page.name != "404.html":
            expected.add(re.search(r'rel="canonical" href="([^"]+)"', read(page.name))[1])
    assert urls == expected
    data = json.loads(re.search(r'application/ld\+json">(.*?)</script>', read("index.html"), re.S)[1])
    assert data["url"] in urls
    assert data["name"] == "Arnio"

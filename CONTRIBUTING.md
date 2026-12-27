# Contributing to Arnio

Before you start, read the [code of conduct](CODE_OF_CONDUCT.md) and check for an existing issue or pull request. Report vulnerabilities privately through the [security policy](SECURITY.md).

## Find a first contribution

Try the [model data exercise and proposed GSoC 2027 projects](docs/gsoc-2027.md) or the [pandas merge challenge](https://arnio.site/challenge.html). You can contribute throughout the year.

1. Browse [unassigned tasks marked ready](https://github.com/im-anishraj/arnio/issues?q=is%3Aissue%20is%3Aopen%20no%3Aassignee%20label%3Astatus%3Aready). If the list is empty, share a small synthetic example or a question in [Discussions](https://github.com/im-anishraj/arnio/discussions/categories/q-a).
2. On an existing issue, describe the behavior you expect, the change you have in mind and how you would test it. Check for work in progress and agree on scope before opening a PR. For public API changes, follow the [RFC process](GOVERNANCE.md#major-changes).
3. Start with the smallest test that shows the behavior. The [architecture guide](docs/architecture.md#where-each-decision-happens) maps features to code and tests. Use synthetic data and leave out customer identifiers, credentials and private files.

## License for contributions

Unless you explicitly state otherwise, contributions you intentionally submit for inclusion in Arnio are licensed under the [Apache License 2.0](LICENSE) as described in Section 5. Flag any separate terms when submitting a change so maintainers can review them. Preserve the [original MIT notice](NOTICE.txt) and any applicable third-party notices.

## Development Setup

Use Python 3.10 or newer. If you plan to open a pull request, clone your fork in the first step. On Windows PowerShell, replace the `source` command with `.\.venv\Scripts\Activate.ps1`.

```bash
git clone https://github.com/im-anishraj/arnio.git
cd arnio
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

For a quick check, run `python -m pytest -q tests/test_public_surface.py`. To ask for setup help, include your operating system, `python --version`, the exact command and a short error excerpt in [Q&A](https://github.com/im-anishraj/arnio/discussions/categories/q-a).

## Running Tests

```bash
python -m pytest tests/ -v
```

This runs the library tests and website examples. Use `python -m pytest tests/ --ignore=tests/website` for the library alone.

To measure library coverage, run the following command.

```bash
python -m pytest tests/ --ignore=tests/website --cov=arnio --cov-report=term-missing
```

## Code Style

We use [Ruff](https://docs.astral.sh/ruff/) for linting and formatting.

```bash
ruff check arnio/ tests/
ruff format arnio/ tests/
```

## Type Checking

```bash
mypy arnio/ --ignore-missing-imports
```

## Website

Run `python tools/check_website.py` to check local links and `python -m pytest tests/website/` to test the examples. The [site instructions](website/README.md) cover JavaScript and browser checks. Label APIs available only from a source install.

## Architecture

Arnio has four main layers.

1. **Public API** (`arnio/__init__.py`) — curated, stable surface
2. **Core Engines** (`validate/`, `profile/`, `clean/`, `_guard.py`) — business logic
3. **Adapter Layer** (`adapt/`) — abstracts DataFrame operations
4. **Schema System** (`schema/`) — field types and schema definition

Use the top-level `arnio` imports in public examples.

## Pull Request Process

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/my-feature`)
3. Write tests for your changes
4. Ensure all tests pass
5. Submit a pull request

## Adding a New Field Type

1. Create a new class in `arnio/schema/_fields.py` or `arnio/schema/_semantic.py`
2. Subclass `Field` and override `validate_value()`
3. Export it in `arnio/schema/__init__.py`
4. Re-export in `arnio/__init__.py`
5. Add serialization support in `arnio/schema/_serde.py`
6. Write tests

## Adding a New Cleaning Step

1. Add the step function in `arnio/clean/_steps.py`
2. Register it in `arnio/clean/_registry.py`
3. Write tests

## Maintainer resources

See the [triage guide](.github/ISSUE_TRIAGE.md) for issue labels and the [maintainer guide](.github/MAINTAINERS.md) for reviews and releases.

# netbox-plugin-audit

Audit tool for validating NetBox plugin structure, metadata, and best practices.

Given a git URL (or local path), it clones the repo, runs ~150 checks across 14 categories, and outputs a color-coded report.

## Features

- **Structure checks** — Required files (pyproject.toml, README, CHANGELOG, LICENSE, .gitignore, workflows, .editorconfig, CONTRIBUTING.md, docs/)
- **PluginConfig validation** — AST parsing of `__init__.py` for all required attributes
- **pyproject.toml validation** — Build system, metadata, URLs, dev deps, tool config (ruff or black/isort/flake8)
- **Version sync** — Checks `__init__.py`, `pyproject.toml`, and `CHANGELOG.md` match
- **CHANGELOG format** — Keep a Changelog compliance
- **README content** — Features, install, configuration sections and badges
- **NetBox compatibility** — Removed/deprecated NetBox APIs (v4.0 migration guide, v4.2–v4.7 release notes), APIs newer than `min_version`, COMPATIBILITY.md, and a per-release verdict for NetBox 4.0–4.7
- **NetBox plugin API** — NetBox base classes for models, tables, filtersets, forms and serializers; CapWords model names; `brief_fields`; `@register_filterset`, `get_model_urls()`, `@register_model_view`, navigation menus
- **Django app structure** — urls.py, views.py, models.py, migrations/, navigation.py, tables.py, filtersets.py, forms.py, api/ directory
- **Security patterns** — Hardcoded secrets, verify=False, request timeouts, permission mixins, .env files
- **GitHub Workflows** — CI lint (ruff or black/isort/flake8) and release (PyPI publish)
- **Code linting** — Runs ruff (with the plugin's own rule selection) when the plugin uses ruff, otherwise black, isort and flake8
- **Package build** — Builds the package and validates with twine
- **Certification readiness** — Checks against the [NetBox Plugin Certification Program](https://github.com/netbox-community/netbox/wiki/Plugin-Certification-Program) requirements

## Requirements

- Python 3.10+
- Git (for cloning remote repos)
- Optional: black, isort, flake8 (for lint checks)
- Optional: build, twine (for packaging checks)

## Installation

### Docker (recommended)

```bash
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit https://github.com/user/netbox-plugin
```

### pip

```bash
pip install netbox-plugin-audit[all]
```

### From source

```bash
git clone https://github.com/sieteunoseis/netbox-plugin-audit.git
cd netbox-plugin-audit
pip install -e ".[all]"
```

## Usage

Docker is the preferred way to run the tool — it includes all dependencies (git, black, isort, flake8, build, twine) out of the box.

```bash
# Audit a remote plugin (Docker)
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit https://github.com/sieteunoseis/netbox-oxidized

# JSON output (for CI)
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit --format json https://github.com/user/plugin

# Markdown output
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit --format markdown https://github.com/user/plugin

# Strict mode (exit 1 on any warning)
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit --strict https://github.com/user/plugin

# Skip slow checks
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit --skip-lint --skip-build https://github.com/user/plugin

# Grade NetBox API findings against a specific release
docker run --rm ghcr.io/sieteunoseis/netbox-plugin-audit --netbox-version 4.5 https://github.com/user/plugin

# Audit a local plugin (pip install)
netbox-plugin-audit /path/to/netbox-plugin
```

## Output

```
══════════════════════════════════════════════════════
  NetBox Plugin Audit Report
  Plugin: netbox_cisco_support (v1.0.9)
══════════════════════════════════════════════════════

  📁 Structure                                    9/9
    PASS  pyproject.toml exists
    PASS  README.md exists
    PASS  CHANGELOG.md exists
    ...

  ⚙️  PluginConfig                               17/17
    PASS  PluginConfig subclass: CiscoSupportConfig
    PASS  config = CiscoSupportConfig
    ...

  🏅 Certification                               11/14
    PASS  License file found: LICENSE
    PASS  License appears OSI-approved and Apache 2.0 compatible
    PASS  Version compatibility info found in README
    WARN  No test directory found (required for certification)
    ...

  🧩 Django Structure                             10/12
    PASS  urls.py exists
    PASS  views.py exists
    PASS  models.py exists
    ...

  🔒 Security                                      6/6
    PASS  No hardcoded secrets detected
    PASS  No non-configurable verify=False found
    PASS  All requests calls include timeout
    ...

  ──────────────────────────────────────────────────
  Summary: 101/111 checks passed (91%)
    Errors: 0 | Warnings: 4 | Info: 6
```

## NetBox compatibility verdict

The audit scans the plugin for NetBox APIs that were removed, deprecated, or added after the plugin's `min_version`, and reports each NetBox release from 4.0 to 4.7:

```
  🧭 NetBox Compatibility
    INFO  NetBox 4.4: outside declared min/max_version
    PASS  NetBox 4.5: likely compatible
    WARN  NetBox 4.6: likely compatible — verify mptt_methods
    FAIL  NetBox 4.7: incompatible (optional_limit_offset_pagination)
```

"Likely compatible" comes from a static scan and is **not** certification. To confirm a release, install the plugin into that NetBox version and run `migrate` and the plugin's tests.

## Support

If you find this plugin helpful, consider supporting development:

[![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-support-yellow?style=flat&logo=buy-me-a-coffee)](https://buymeacoffee.com/automatebldrs)

## License

Apache License 2.0

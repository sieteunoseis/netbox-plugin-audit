# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.4.2] - 2026-12-17

### Security
- Email addresses are masked in every report (`j***@e***.com`), so audits posted to GitHub issues or release notes
  don't expose them to scrapers

## [0.4.1] - 2026-12-17

### Fixed
- Release workflow check missed the multi-line tag trigger (`tags:` then `- 'v*'`) and picked the first release-named
  workflow instead of the one that runs on a tag push

## [0.4.0] - 2026-12-17

### Added
- **NetBox Compatibility** category: 36 rules from the v4.0 plugin migration guide and the v4.2–v4.7 release notes
  - Removed/deprecated APIs (e.g. `extras.plugins`, singular `PluginTemplateExtension.model`, `core.models.contenttypes`,
    `OptionalLimitOffsetPagination`, `{% querystring request %}`, `settings.EMAIL_*`, MPTT methods/columns after the 4.7 ltree switch)
  - APIs newer than the plugin's `min_version` (PrimaryModel family 4.5, ObjectAction 4.4, GenericObjectChoiceField 4.7, …)
  - Per-release verdict for NetBox 4.0–4.7: *likely compatible* / *verify* / *incompatible* / *outside declared range*
  - `--netbox-version X.Y` grades findings against a chosen release (default: `max_version`, else 4.7)
  - COMPATIBILITY.md table checked against `min_version`/`max_version` (WARNING when missing)
- **NetBox Plugin API** category: NetBox base classes for models/tables/filtersets/forms/serializers, CapWords model names,
  `brief_fields`, `@register_filterset`, `get_model_urls()`, `@register_model_view`, `ViewTab`, navigation `menu`/`menu_items`,
  NetBox 4.7 form hints (`Choice` descriptions, `GenericObjectChoiceField`)
- PluginConfig: all NetBox 4.7 attributes recognised (`release_track`, `queues`, `events_pipeline`, `serializer_resolver`,
  `jinja_filters`, `graphql_*_extensions`, `event_rule_actions`, …); unknown attributes flagged; resource paths
  (`search_indexes`, `menu`, `template_extensions`, …) checked to resolve; required/default settings overlap

### Changed
- Python recommendations follow NetBox 4.5+ (3.12, 3.13, 3.14) instead of 3.10–3.12
- Linting uses ruff alone when the plugin uses ruff, with the plugin's own CI `--select`; black/isort/flake8 only otherwise
- Linters run via the current interpreter (`sys.executable`), so they are found inside a venv

### Fixed
- ruff/flake8 issue counts counted output lines instead of issues (e.g. 1997 instead of 76)
- `ruff format` reformat count was always 0

## [0.2.0] - 2026-02-26

### Added
- Django app structure checks (urls.py, views.py, models.py, migrations/, navigation.py, tables.py, filtersets.py, forms.py, template_content.py, graphql.py, api/ directory)
- Security pattern checks (hardcoded secrets, verify=False, request timeouts, permission mixins, .env files, .gitignore coverage)
- Plugin Certification Program readiness checks (OSI license, tests, docs, compatibility matrix, screenshots, CONTRIBUTING guide, PyPI metadata)
- Ruff detection as alternative to black+isort+flake8 in pyproject.toml, workflows, and linting checks
- Additional structure checks (CONTRIBUTING.md, COMPATIBILITY.md, .editorconfig, .pre-commit-config.yaml, docs/ directory)

## [0.1.0] - 2026-02-26

### Added
- Initial release
- Structure checks (pyproject.toml, README, CHANGELOG, LICENSE, .gitignore, workflows, templates)
- PluginConfig validation via AST parsing (name, verbose_name, description, version, author, base_url, min/max_version)
- pyproject.toml validation (build-system, project metadata, URLs, dev extras, tool config)
- Version synchronization checks (__init__.py vs pyproject.toml vs CHANGELOG.md)
- CHANGELOG.md format validation (Keep a Changelog compliance)
- README.md content checks (features, install, configuration, badges)
- GitHub Actions workflow validation (CI lint + release publish)
- Code linting (black, isort, flake8)
- Package build validation (python -m build + twine check)
- Multiple output formats: terminal (color), JSON, markdown
- Docker container support
- CLI with --format, --strict, --skip-lint, --skip-build options

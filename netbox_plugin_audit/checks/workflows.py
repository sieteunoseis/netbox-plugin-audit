"""Check GitHub Actions workflow configuration."""

import os
import re

from . import CategoryResult, CheckResult, Severity

# Keywords that suggest a CI/lint workflow
CI_KEYWORDS = ["ci", "lint", "test", "check", "qa", "validate"]
# Keywords that suggest a release/publish workflow
RELEASE_KEYWORDS = ["release", "publish", "deploy", "pypi", "pub"]


def _read_yaml_simple(path: str) -> str:
    """Read YAML file as text (no yaml parser needed for simple checks)."""
    with open(path) as f:
        return f.read()


def _find_workflow(wf_dir: str, keywords: list[str]) -> str | None:
    """Find a workflow file matching any of the given keywords."""
    for wf_file in sorted(os.listdir(wf_dir)):
        if not wf_file.endswith((".yml", ".yaml")):
            continue
        name_lower = wf_file.lower()
        for kw in keywords:
            if kw in name_lower:
                return os.path.join(wf_dir, wf_file)
    return None


# `tags: ['v*']`, `tags: [v*]` or a block list `tags:\n  - 'v*'`
TAG_TRIGGER = re.compile(r"\btags:\s*(\[[^\]]*v|(\n\s*-\s*['\"]?v))")


def _find_release_workflow(wf_dir: str) -> str | None:
    """Among workflows named like a release, prefer the one that runs on a tag push."""
    candidates = []
    for wf_file in sorted(os.listdir(wf_dir)):
        if wf_file.endswith((".yml", ".yaml")) and any(kw in wf_file.lower() for kw in RELEASE_KEYWORDS):
            candidates.append(os.path.join(wf_dir, wf_file))
    for path in candidates:
        if TAG_TRIGGER.search(_read_yaml_simple(path)):
            return path
    return candidates[0] if candidates else None


def _find_workflow_by_content(wf_dir: str, content_patterns: list[str]) -> str | None:
    """Find a workflow file whose content matches any of the given patterns."""
    for wf_file in sorted(os.listdir(wf_dir)):
        if not wf_file.endswith((".yml", ".yaml")):
            continue
        path = os.path.join(wf_dir, wf_file)
        try:
            content = _read_yaml_simple(path).lower()
            if any(pat in content for pat in content_patterns):
                return path
        except Exception:
            continue
    return None


def check_workflows(plugin_path: str, pkg_dir: str | None) -> CategoryResult:
    """Validate GitHub Actions CI and release workflows."""
    cat = CategoryResult(name="Workflows", icon="W")
    results = cat.results

    wf_dir = os.path.join(plugin_path, ".github", "workflows")
    if not os.path.isdir(wf_dir):
        results.append(CheckResult("workflows_dir", Severity.WARNING, ".github/workflows/ not found"))
        return cat

    # CI workflow — find by filename first, then by content
    ci_path = _find_workflow(wf_dir, CI_KEYWORDS)
    if not ci_path:
        ci_path = _find_workflow_by_content(
            wf_dir, ["super-linter", "super_linter", "ruff", "flake8", "black", "isort", "pre-commit", "pylint"]
        )

    if ci_path:
        ci_content = _read_yaml_simple(ci_path)
        results.append(CheckResult("ci_exists", Severity.PASS, f"CI workflow found: {os.path.basename(ci_path)}"))

        # Check for lint tools (ruff, super-linter, or black+isort+flake8)
        if "ruff" in ci_content:
            results.append(CheckResult("ci_ruff", Severity.PASS, "ruff in CI workflow (modern linter)"))
        elif "super-linter" in ci_content or "super_linter" in ci_content:
            results.append(CheckResult("ci_superlinter", Severity.PASS, "super-linter in CI workflow (multi-linter)"))
        elif "pre-commit" in ci_content:
            results.append(CheckResult("ci_precommit", Severity.PASS, "pre-commit in CI workflow"))
        else:
            for tool_name in ["black", "isort", "flake8"]:
                if tool_name in ci_content:
                    results.append(CheckResult(f"ci_{tool_name}", Severity.PASS, f"{tool_name} in CI workflow"))
                else:
                    results.append(
                        CheckResult(f"ci_{tool_name}", Severity.WARNING, f"{tool_name} not found in CI workflow")
                    )

        # Check Python version matrix
        py_versions = re.findall(r"['\"]?(3\.1[0-9])['\"]?", ci_content)
        unique_versions = sorted(set(py_versions), key=lambda v: int(v.split(".")[1]))
        # NetBox 4.5+ supports Python 3.12, 3.13 and 3.14 only
        old = [v for v in unique_versions if int(v.split(".")[1]) < 12]
        if old:
            results.append(
                CheckResult(
                    "ci_python_matrix",
                    Severity.INFO,
                    f"Tests Python {', '.join(unique_versions)}: {', '.join(old)} unsupported by NetBox 4.5+ "
                    "(drop if min_version >= 4.5)",
                )
            )
        elif len(unique_versions) >= 2:
            results.append(CheckResult("ci_python_matrix", Severity.PASS, f"Tests Python {', '.join(unique_versions)}"))
        elif len(unique_versions) == 1:
            results.append(
                CheckResult(
                    "ci_python_matrix",
                    Severity.INFO,
                    f"Only tests Python {unique_versions[0]} (NetBox 4.5+ supports 3.12, 3.13, 3.14)",
                )
            )
        else:
            results.append(CheckResult("ci_python_matrix", Severity.INFO, "No Python version matrix detected"))

        # Check for package build
        if "build" in ci_content and "twine" in ci_content:
            results.append(CheckResult("ci_package", Severity.PASS, "Package build check in CI"))
        else:
            results.append(CheckResult("ci_package", Severity.INFO, "No package build check in CI"))
    else:
        results.append(CheckResult("ci_exists", Severity.WARNING, "No CI/lint workflow found"))

    # Release workflow — find by filename first, then by content
    rel_path = _find_release_workflow(wf_dir)
    if not rel_path:
        rel_path = _find_workflow_by_content(wf_dir, ["pypi", "gh-action-pypi-publish", "twine upload"])

    if rel_path:
        rel_content = _read_yaml_simple(rel_path)
        results.append(
            CheckResult("release_exists", Severity.PASS, f"Release workflow found: {os.path.basename(rel_path)}")
        )

        # Check tag trigger
        if TAG_TRIGGER.search(rel_content):
            results.append(CheckResult("release_trigger", Severity.PASS, "Release triggers on tag push"))
        else:
            results.append(CheckResult("release_trigger", Severity.WARNING, "Release may not trigger on tag push"))

        # Check PyPI publish
        if "pypi" in rel_content.lower() or "gh-action-pypi-publish" in rel_content:
            results.append(CheckResult("release_pypi", Severity.PASS, "PyPI publish configured"))
        else:
            results.append(CheckResult("release_pypi", Severity.INFO, "No PyPI publish step detected"))

        # Check GitHub Release
        if (
            "gh-release" in rel_content
            or "action-gh-release" in rel_content
            or "create.*release" in rel_content.lower()
        ):
            results.append(CheckResult("release_github", Severity.PASS, "GitHub Release creation configured"))
        else:
            results.append(CheckResult("release_github", Severity.INFO, "No GitHub Release creation detected"))
    else:
        results.append(CheckResult("release_exists", Severity.WARNING, "No release workflow found"))

    return cat

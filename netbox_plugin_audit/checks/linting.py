"""Run code linting tools: ruff when the plugin uses ruff, otherwise black + isort + flake8."""

import os
import re
import shutil
import subprocess
import sys

from . import CategoryResult, CheckResult, Severity

try:
    import tomllib
except ImportError:  # pragma: no cover
    tomllib = None

ISSUE_LINE = re.compile(r"^\S+:\d+:\d+: ")


def _run_tool(cmd: list[str], cwd: str) -> tuple[int, str]:
    """Run a tool and return (returncode, output). -1 = not installed, -2 = timeout."""
    try:
        result = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)
    except FileNotFoundError:
        return -1, f"{cmd[0]} not installed"
    except subprocess.TimeoutExpired:
        return -2, f"{cmd[0]} timed out"
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0 and "No module named" in output:
        return -1, output
    return result.returncode, output


def _ruff_cmd() -> list[str] | None:
    """Locate ruff: on PATH, next to this interpreter, or as a module."""
    found = shutil.which("ruff") or shutil.which("ruff", path=os.path.dirname(sys.executable))
    if found:
        return [found]
    rc, _ = _run_tool([sys.executable, "-m", "ruff", "--version"], ".")
    return [sys.executable, "-m", "ruff"] if rc == 0 else None


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _workflow_text(plugin_path: str) -> str:
    wf_dir = os.path.join(plugin_path, ".github", "workflows")
    if not os.path.isdir(wf_dir):
        return ""
    return "\n".join(
        _read(os.path.join(wf_dir, f)) for f in sorted(os.listdir(wf_dir)) if f.endswith((".yml", ".yaml"))
    )


def detect_ruff(plugin_path: str) -> dict:
    """
    Work out how the plugin uses ruff.

    Returns {"uses": bool, "select": str|None, "format": bool, "source": str}
      select: the --select value the plugin's CI passes (so the audit lints with the same rules)
      format: whether the plugin's CI runs `ruff format --check`
    """
    info = {"uses": False, "select": None, "format": False, "source": ""}
    pyproject = os.path.join(plugin_path, "pyproject.toml")
    if tomllib and os.path.isfile(pyproject):
        try:
            with open(pyproject, "rb") as f:
                if "ruff" in tomllib.load(f).get("tool", {}):
                    info.update(uses=True, source="pyproject.toml [tool.ruff]")
        except Exception:
            pass
    for name in ("ruff.toml", ".ruff.toml"):
        if os.path.isfile(os.path.join(plugin_path, name)):
            info.update(uses=True, source=name)
    ci = _workflow_text(plugin_path)
    precommit = _read(os.path.join(plugin_path, ".pre-commit-config.yaml"))
    for text, src in ((ci, "CI workflow"), (precommit, ".pre-commit-config.yaml")):
        if re.search(r"\bruff\b", text):
            info["uses"] = True
            info["source"] = info["source"] or src
            m = re.search(r"ruff\s+check\b[^\n]*?--select[=\s]+([A-Z0-9,]+)", text)
            if m and not info["select"]:
                info["select"] = m.group(1)
            if re.search(r"ruff\s+format\b", text):
                info["format"] = True
    return info


def _count_issues(output: str) -> int:
    return sum(1 for line in output.splitlines() if ISSUE_LINE.match(line))


def _first_issues(output: str, n: int = 3) -> list[str]:
    return [line for line in output.splitlines() if ISSUE_LINE.match(line)][:n]


def _run_ruff(plugin_path: str, pkg_dir: str, ruff: list[str], info: dict, results: list) -> None:
    cmd = ruff + ["check", "--output-format", "concise", "--no-fix"]
    if info["select"]:
        cmd += ["--select", info["select"]]
    cmd.append(pkg_dir + "/")
    rules = f"--select {info['select']}" if info["select"] else "repo config"
    rc, output = _run_tool(cmd, plugin_path)
    if rc == 0:
        results.append(CheckResult("ruff_check", Severity.PASS, f"ruff check passed ({rules})"))
    elif rc < 0:
        results.append(CheckResult("ruff_check", Severity.INFO, f"ruff could not run: {output[:120]}"))
    else:
        count = _count_issues(output)
        msg = f"ruff found {count} issue(s) ({rules})"
        first = _first_issues(output)
        if first:
            msg += ": " + "; ".join(first)
        results.append(CheckResult("ruff_check", Severity.WARNING, msg))

    rc, output = _run_tool(ruff + ["format", "--check", pkg_dir + "/"], plugin_path)
    if rc == 0:
        results.append(CheckResult("ruff_format", Severity.PASS, "ruff format check passed"))
    elif rc > 0:
        m = re.search(r"(\d+) files? would be reformatted", output)
        count = int(m.group(1)) if m else output.count("Would reformat")
        if info["format"]:
            results.append(CheckResult("ruff_format", Severity.WARNING, f"ruff would reformat {count} file(s)"))
        else:
            results.append(
                CheckResult(
                    "ruff_format",
                    Severity.INFO,
                    f"ruff format would change {count} file(s) (CI does not enforce ruff format)",
                )
            )


def _run_classic(plugin_path: str, pkg_dir: str, results: list) -> None:
    py = sys.executable

    rc, output = _run_tool([py, "-m", "black", "--check", pkg_dir + "/"], plugin_path)
    if rc == 0:
        results.append(CheckResult("black", Severity.PASS, "black formatting check passed"))
    elif rc < 0:
        results.append(CheckResult("black", Severity.INFO, "black not installed (skipped)"))
    else:
        results.append(
            CheckResult("black", Severity.WARNING, f"black would reformat {output.count('would reformat')} file(s)")
        )

    rc, output = _run_tool([py, "-m", "isort", "--check-only", pkg_dir + "/"], plugin_path)
    if rc == 0:
        results.append(CheckResult("isort", Severity.PASS, "isort import check passed"))
    elif rc < 0:
        results.append(CheckResult("isort", Severity.INFO, "isort not installed (skipped)"))
    else:
        results.append(
            CheckResult("isort", Severity.WARNING, f"isort found {output.count('ERROR')} import ordering issue(s)")
        )

    rc, output = _run_tool(
        [py, "-m", "flake8", pkg_dir + "/", "--max-line-length=120", "--ignore=E501,W503,E203"], plugin_path
    )
    if rc == 0:
        results.append(CheckResult("flake8", Severity.PASS, "flake8 lint check passed"))
    elif rc < 0:
        results.append(CheckResult("flake8", Severity.INFO, "flake8 not installed (skipped)"))
    else:
        msg = f"flake8 found {_count_issues(output)} issue(s)"
        first = _first_issues(output)
        if first:
            msg += ": " + "; ".join(first)
        results.append(CheckResult("flake8", Severity.WARNING, msg))


def check_linting(plugin_path: str, pkg_dir: str | None) -> CategoryResult:
    """Lint with the tools the plugin itself uses."""
    cat = CategoryResult(name="Linting", icon="Q")
    results = cat.results

    if not pkg_dir:
        results.append(CheckResult("package", Severity.ERROR, "No package directory to lint"))
        return cat
    if not os.path.isdir(os.path.join(plugin_path, pkg_dir)):
        results.append(CheckResult("package", Severity.ERROR, f"Package directory not found: {pkg_dir}"))
        return cat

    info = detect_ruff(plugin_path)
    if info["uses"]:
        results.append(CheckResult("linter", Severity.PASS, f"Plugin uses ruff ({info['source']})"))
        ruff = _ruff_cmd()
        if ruff:
            _run_ruff(plugin_path, pkg_dir, ruff, info, results)
        else:
            results.append(CheckResult("ruff_check", Severity.INFO, "ruff not installed (skipped)"))
    else:
        _run_classic(plugin_path, pkg_dir, results)

    return cat

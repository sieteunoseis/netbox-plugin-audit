"""Shared helpers for reading plugin source files."""

import ast
import os
import re

SKIP_DIRS = {"migrations", "tests", "test", "__pycache__", "node_modules", "static"}


def iter_files(pkg_path: str, exts: tuple[str, ...], skip_dirs: set[str] = SKIP_DIRS):
    """Yield (relative_path, absolute_path) for files under pkg_path with the given extensions."""
    for root, dirs, files in os.walk(pkg_path):
        dirs[:] = sorted(d for d in dirs if d not in skip_dirs and not d.startswith("."))
        for name in sorted(files):
            if name.endswith(exts):
                full = os.path.join(root, name)
                yield os.path.relpath(full, os.path.dirname(pkg_path)), full


def read_text(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def parse_py(path: str):
    """Parse a Python file; return the AST or None."""
    try:
        return ast.parse(read_text(path))
    except SyntaxError:
        return None


def parse_version(value: str | None) -> tuple[int, int, int] | None:
    """Parse "4.5.3" / "4.5" / "v4.5" into a (major, minor, patch) tuple."""
    if not value:
        return None
    m = re.match(r"^\s*v?(\d+)\.(\d+)(?:\.(\d+))?", str(value))
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def base_name(node) -> str | None:
    """Return the trailing name of a class base expression (Name, Attribute, or Subscript)."""
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return base_name(node.value)
    return None


def class_bases(tree) -> dict[str, list[str]]:
    """Map top-level class name -> list of base names."""
    out = {}
    if tree is None:
        return out
    for node in ast.iter_child_nodes(tree):
        if isinstance(node, ast.ClassDef):
            out[node.name] = [b for b in (base_name(x) for x in node.bases) if b]
    return out


def module_files(pkg_path: str, module: str) -> list[str]:
    """Return the file(s) that make up a plugin submodule: foo.py, or every .py in a foo/ package."""
    single = os.path.join(pkg_path, module + ".py")
    if os.path.isfile(single):
        return [single]
    pkg = os.path.join(pkg_path, module)
    if os.path.isdir(pkg) and os.path.isfile(os.path.join(pkg, "__init__.py")):
        return [os.path.join(pkg, f) for f in sorted(os.listdir(pkg)) if f.endswith(".py")]
    return []


def _module_level_nodes(tree):
    """Module-level statements, including those nested in if/try/with blocks (e.g. settings-dependent menus)."""
    stack = list(tree.body)
    while stack:
        node = stack.pop(0)
        yield node
        if isinstance(node, (ast.If, ast.Try, ast.With)):
            for field in ("body", "orelse", "finalbody"):
                stack.extend(getattr(node, field, []) or [])
            for h in getattr(node, "handlers", []) or []:
                stack.extend(h.body)


def module_defines(pkg_path: str, dotted: str) -> bool | None:
    """
    For a resource path like "navigation.menu", return True if the module defines the name,
    False if the module exists but the name is missing, None if the module does not exist.
    """
    if "." not in dotted:
        return None
    module, name = dotted.rsplit(".", 1)
    files = module_files(pkg_path, module.replace(".", os.sep))
    if not files:
        return None
    for path in files:
        tree = parse_py(path)
        if tree is None:
            continue
        for node in _module_level_nodes(tree):
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for t in targets:
                if isinstance(t, ast.Name) and t.id == name:
                    return True
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)) and node.name == name:
                return True
            if isinstance(node, ast.ImportFrom):
                if any((a.asname or a.name) == name for a in node.names):
                    return True
    return False

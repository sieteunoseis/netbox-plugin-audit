"""Check that plugin code uses NetBox's plugin API classes and registration helpers.

Source: NetBox plugin development docs (docs/plugins/development/*.md, NetBox v4.7).
"""

import ast
import os
import re

from . import CategoryResult, CheckResult, Severity
from ._source import class_bases, module_defines, module_files, parse_py, read_text

# Acceptable NetBox base classes per plugin module
MODEL_BASES = {
    "NetBoxModel",
    "PrimaryModel",
    "OrganizationalModel",
    "NestedGroupModel",
    "NestedLtreeGroupModel",
    "ChangeLoggedModel",
    "AdminModel",
}
TABLE_BASES = {"NetBoxTable", "PrimaryModelTable", "OrganizationalModelTable", "NestedGroupModelTable", "BaseTable"}
FILTERSET_BASES = {
    "NetBoxModelFilterSet",
    "PrimaryModelFilterSet",
    "OrganizationalModelFilterSet",
    "NestedGroupModelFilterSet",
    "ChangeLoggedModelFilterSet",
    "BaseFilterSet",
}
FORM_BASES = {
    f"{fam}{kind}"
    for fam in ("NetBoxModel", "PrimaryModel", "OrganizationalModel", "NestedGroupModel")
    for kind in ("Form", "BulkEditForm", "ImportForm", "FilterSetForm", "BulkRenameForm")
}
SERIALIZER_BASES = {
    "NetBoxModelSerializer",
    "PrimaryModelSerializer",
    "OrganizationalModelSerializer",
    "NestedGroupModelSerializer",
    "BaseModelSerializer",
    "ValidatedModelSerializer",
}


def _files(pkg_path: str, module: str) -> list[str]:
    return module_files(pkg_path, module)


def _classes(files: list[str]) -> dict[str, list[str]]:
    out = {}
    for f in files:
        out.update(class_bases(parse_py(f)))
    return out


def _resolve(classes: dict[str, list[str]], name: str, seen=None) -> set[str]:
    """All base names reachable from a class, following bases defined in the same module set."""
    seen = seen or set()
    out = set()
    for b in classes.get(name, []):
        if b in seen:
            continue
        seen.add(b)
        out.add(b)
        out |= _resolve(classes, b, seen)
    return out


def _django_models(files: list[str]) -> dict[str, set[str]]:
    """Concrete model classes (excluding abstract ones) -> resolved base names."""
    classes = _classes(files)
    out = {}
    for f in files:
        tree = parse_py(f)
        if not tree:
            continue
        for node in ast.iter_child_nodes(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            bases = _resolve(classes, node.name)
            if not (bases & (MODEL_BASES | {"Model"})):
                continue
            abstract = False
            for item in node.body:
                if isinstance(item, ast.ClassDef) and item.name == "Meta":
                    for m in item.body:
                        if (
                            isinstance(m, ast.Assign)
                            and any(isinstance(t, ast.Name) and t.id == "abstract" for t in m.targets)
                            and isinstance(m.value, ast.Constant)
                            and m.value.value is True
                        ):
                            abstract = True
            if not abstract:
                out[node.name] = bases
    return out


def _meta_model_classes(files: list[str]) -> dict[str, str]:
    """Classes whose inner Meta sets `model = X` -> the model name X."""
    out = {}
    for f in files:
        tree = parse_py(f)
        for node in ast.iter_child_nodes(tree) if tree else []:
            if not isinstance(node, ast.ClassDef):
                continue
            for item in node.body:
                if isinstance(item, ast.ClassDef) and item.name == "Meta":
                    for m in item.body:
                        if isinstance(m, ast.Assign) and any(
                            isinstance(t, ast.Name) and t.id == "model" for t in m.targets
                        ):
                            v = m.value
                            out[node.name] = v.id if isinstance(v, ast.Name) else getattr(v, "attr", "")
    return out


def _check_family(results, label, files, accepted, key, suffix_filter, netbox_models):
    """
    Report which classes use NetBox base classes. Only classes whose Meta.model is one of the plugin's
    NetBox models are checked: plain settings forms or serializers for plain Django models are fine.
    """
    if not files:
        return
    classes = _classes(files)
    meta = _meta_model_classes(files)
    candidates = {n for n in classes if re.search(suffix_filter, n) and meta.get(n) in netbox_models}
    if not candidates:
        return
    good = sorted(n for n in candidates if _resolve(classes, n) & accepted)
    bad = sorted(n for n in candidates if n not in good)
    if not bad:
        results.append(CheckResult(key, Severity.PASS, f"{label}: {len(good)} class(es) use NetBox base classes"))
    else:
        results.append(
            CheckResult(
                key,
                Severity.WARNING,
                f"{label}: {', '.join(bad[:5])} do not subclass a NetBox base ({' / '.join(sorted(accepted)[:3])}...)",
            )
        )


def check_netbox_api(plugin_path: str, pkg_dir: str | None) -> CategoryResult:
    cat = CategoryResult(name="NetBox Plugin API", icon="A")
    results = cat.results
    if not pkg_dir:
        results.append(CheckResult("package", Severity.ERROR, "No package directory to check"))
        return cat
    pkg = os.path.join(plugin_path, pkg_dir)

    # ---- Models ----
    model_files = _files(pkg, "models")
    models = _django_models(model_files)
    if models:
        plain = sorted(n for n, b in models.items() if not b & MODEL_BASES)
        if plain:
            results.append(
                CheckResult(
                    "model_bases",
                    Severity.INFO,
                    f"Plain Django models (no NetBox features — tags, custom fields, changelog): {', '.join(plain[:6])}",
                )
            )
        else:
            results.append(
                CheckResult("model_bases", Severity.PASS, f"{len(models)} model(s) subclass NetBox base classes")
            )
        underscored = sorted(n for n in models if "_" in n)
        if underscored:
            results.append(
                CheckResult(
                    "model_names",
                    Severity.ERROR,
                    f"Model names with underscores break permissions (use CapWords): {', '.join(underscored)}",
                )
            )
        else:
            results.append(CheckResult("model_names", Severity.PASS, "Model names are CapWords"))
        families = {"PrimaryModel", "OrganizationalModel", "NestedGroupModel", "NestedLtreeGroupModel"}
        netbox_only = sorted(n for n, b in models.items() if "NetBoxModel" in b and not b & families)
        if netbox_only:
            results.append(
                CheckResult(
                    "model_families",
                    Severity.INFO,
                    "NetBox 4.5+ offers PrimaryModel / OrganizationalModel / NestedGroupModel "
                    f"(description, comments, owner) — consider for: {', '.join(netbox_only[:5])}",
                )
            )

    # ---- Tables / filtersets / forms / serializers for the plugin's NetBox models ----
    nb_models = {n for n, b in models.items() if b & MODEL_BASES}
    for label, module, accepted, key, suffix in (
        ("Tables", "tables", TABLE_BASES, "table_bases", r"Table$"),
        ("FilterSets", "filtersets", FILTERSET_BASES, "filterset_bases", r"FilterSet$"),
        ("Model forms", "forms", FORM_BASES | {"NetBoxModelBulkRenameForm"}, "form_bases", r"Form$"),
        ("API serializers", os.path.join("api", "serializers"), SERIALIZER_BASES, "serializer_bases", r"Serializer$"),
    ):
        _check_family(results, label, _files(pkg, module), accepted, key, suffix, nb_models)

    # brief_fields on serializers (NetBox 4.0+ brief mode)
    ser_text = "".join(read_text(f) for f in _files(pkg, os.path.join("api", "serializers")))
    if any(b in ser_text for b in SERIALIZER_BASES - {"ValidatedModelSerializer"}):
        if "brief_fields" in ser_text:
            results.append(CheckResult("brief_fields", Severity.PASS, "Serializers define Meta.brief_fields"))
        else:
            results.append(
                CheckResult(
                    "brief_fields", Severity.WARNING, "No Meta.brief_fields on serializers (needed for ?brief=true)"
                )
            )
        if re.search(r"\bNested\w+Serializer\(", ser_text):
            results.append(
                CheckResult(
                    "nested_serializers",
                    Severity.INFO,
                    "Nested*Serializer used: since 4.0 use the main serializer with nested=True",
                )
            )

    # ---- Registration helpers ----
    fs_text = "".join(read_text(f) for f in _files(pkg, "filtersets"))
    if re.search(r"class \w+\((?:[\w.]+, )*\w*FilterSet\)", fs_text):
        if "register_filterset" in fs_text:
            results.append(CheckResult("register_filterset", Severity.PASS, "@register_filterset used"))
        else:
            results.append(
                CheckResult(
                    "register_filterset",
                    Severity.INFO,
                    "FilterSets not registered with @register_filterset (utilities.filtersets)",
                )
            )

    urls_text = "".join(read_text(f) for f in _files(pkg, "urls"))
    views_text = "".join(read_text(f) for f in _files(pkg, "views"))
    if models and urls_text:
        if "get_model_urls" in urls_text:
            results.append(CheckResult("get_model_urls", Severity.PASS, "urls.py uses get_model_urls()"))
        else:
            results.append(
                CheckResult(
                    "get_model_urls",
                    Severity.INFO,
                    "urls.py does not use get_model_urls() (needed for views registered with @register_model_view)",
                )
            )
    if views_text:
        if "register_model_view" in views_text:
            results.append(CheckResult("register_model_view", Severity.PASS, "@register_model_view used"))
        elif models:
            results.append(
                CheckResult(
                    "register_model_view",
                    Severity.INFO,
                    "No @register_model_view (needed for changelog/journal tabs and plugin tabs on your models)",
                )
            )
        if "ViewTab(" in views_text:
            results.append(CheckResult("view_tab", Severity.PASS, "ViewTab used for object tabs"))

    nav_text = "".join(read_text(f) for f in _files(pkg, "navigation"))
    if nav_text:
        if module_defines(pkg, "navigation.menu") or module_defines(pkg, "navigation.menu_items"):
            results.append(CheckResult("navigation", Severity.PASS, "navigation defines menu or menu_items"))
        else:
            results.append(
                CheckResult(
                    "navigation",
                    Severity.WARNING,
                    "navigation.py defines neither `menu = PluginMenu(...)` nor `menu_items` (nothing will register)",
                )
            )
        if "color=" in nav_text and "PluginMenuButton" in nav_text:
            results.append(
                CheckResult("nav_button_color", Severity.INFO, "PluginMenuButton color= is ignored by NetBox 4.x UI")
            )

    tc_text = "".join(read_text(f) for f in _files(pkg, "template_content"))
    if "PluginTemplateExtension" in tc_text:
        if re.search(r"^\s+models\s*=", tc_text, re.M):
            results.append(CheckResult("template_ext_models", Severity.PASS, "PluginTemplateExtension uses `models`"))

    # ---- NetBox 4.7 form features (hints) ----
    forms_text = "".join(read_text(f) for f in _files(pkg, "forms"))
    models_text = "".join(read_text(f) for f in model_files)
    if forms_text:
        if re.search(r"\bChoiceField\(", forms_text) and "Choice(" not in forms_text:
            results.append(
                CheckResult(
                    "hint_choice_descriptions",
                    Severity.INFO,
                    "NetBox 4.7: ChoiceField accepts Choice(value, label, description=...) for option descriptions",
                )
            )
        if "GenericForeignKey" in models_text and "GenericObject" not in forms_text:
            results.append(
                CheckResult(
                    "hint_generic_object_field",
                    Severity.INFO,
                    "NetBox 4.7: GenericObjectChoiceField + GenericObjectFormMixin render a GFK as one form field",
                )
            )

    if not results:
        results.append(CheckResult("netbox_api", Severity.INFO, "No models, tables, forms or views to check"))
    return cat

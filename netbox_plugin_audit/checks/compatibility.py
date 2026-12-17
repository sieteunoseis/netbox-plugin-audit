"""NetBox version compatibility: removed/deprecated APIs, APIs newer than min_version, per-version verdict.

Rules come from the NetBox v4.0 plugin migration guide and the v4.2-v4.7 release notes
(docs/plugins/development/migration-v4.md, docs/release-notes/version-4.*.md).

A static scan can only say a plugin is *likely* compatible with a NetBox release; it cannot certify it.
Runtime verification still requires installing the plugin into that NetBox version.
"""

import ast
import os
import re
from dataclasses import dataclass

from . import CategoryResult, CheckResult, Severity
from ._source import iter_files, parse_py, parse_version, read_text
from .pluginconfig import _find_pluginconfig_class, _get_class_attributes

# Newest NetBox minor release the rules below know about.
LATEST_NETBOX = (4, 7)
FIRST_NETBOX = (4, 0)


@dataclass(frozen=True)
class Rule:
    id: str
    message: str  # what the plugin uses
    fix: str  # what to do instead
    kind: str  # "removed" | "deprecated" | "introduced"
    version: tuple[int, int]  # removed in / deprecated in / introduced in
    deprecated_in: tuple[int, int] | None = None  # for "removed": when it was first deprecated
    # Matching: either imported names (from module matching import_module regex) or a text regex
    import_module: str | None = None
    import_names: tuple[str, ...] = ()
    pattern: str | None = None
    exts: tuple[str, ...] = (".py",)
    path_hint: str | None = None  # only scan files whose relative path contains this
    certain: bool = True  # False = may be a false positive (e.g. method shared with plugin's own models)


RULES: list[Rule] = [
    # ---- NetBox 4.0 (migration guide) ----
    Rule(
        "extras_plugins",
        "Imports from extras.plugins",
        "import from netbox.plugins",
        "removed",
        (4, 0),
        (3, 7),
        import_module=r"^extras\.plugins(\.|$)",
    ),
    Rule(
        "bootstrap_mixin",
        "BootstrapMixin on forms",
        "remove BootstrapMixin (no longer needed)",
        "removed",
        (4, 0),
        import_names=("BootstrapMixin",),
        import_module=r"^utilities\.forms",
    ),
    Rule(
        "graphene",
        "graphene GraphQL code",
        "port to strawberry / strawberry_django",
        "removed",
        (4, 0),
        import_module=r"^graphene(_django)?(\.|$)",
    ),
    Rule(
        "content_wrapper_block",
        "{% block content-wrapper %} in templates",
        "use {% block content %}",
        "removed",
        (4, 0),
        pattern=r"\{%-?\s*block\s+content-wrapper\s*-?%\}",
        exts=(".html",),
    ),
    Rule(
        "object_subtitle_css",
        "object-subtitle CSS class",
        "use text-secondary",
        "removed",
        (4, 0),
        pattern=r"\bobject-subtitle\b",
        exts=(".html",),
    ),
    # ---- NetBox 4.3 ----
    Rule(
        "template_ext_model",
        "PluginTemplateExtension uses singular `model =`",
        "use `models = ['app.model']`",
        "removed",
        (4, 3),
        (4, 2),
        pattern=r"(?m)^\s+model\s*=\s*['\"][a-z_]+\.[a-z_]+['\"]",
        path_hint="template_content",
    ),
    # ---- NetBox 4.5 ----
    Rule(
        "core_contenttypes",
        "core.models.contenttypes module",
        "use core.models.object_types",
        "removed",
        (4, 5),
        (4, 4),
        import_module=r"^core\.models\.contenttypes$",
        pattern=r"core\.models\.contenttypes",
    ),
    Rule(
        "extras_object_types_api",
        "/api/extras/object-types/ endpoint",
        "use /api/core/object-types/",
        "removed",
        (4, 5),
        (4, 4),
        pattern=r"/api/extras/object-types/",
        exts=(".py", ".html", ".js"),
    ),
    Rule(
        "allow_token_retrieval",
        "ALLOW_TOKEN_RETRIEVAL setting",
        "remove (token plaintext retrieval is gone)",
        "removed",
        (4, 5),
        pattern=r"\bALLOW_TOKEN_RETRIEVAL\b",
    ),
    Rule(
        "user_is_staff",
        "User.is_staff",
        "use is_superuser or permissions (field removed from NetBox User)",
        "removed",
        (4, 5),
        pattern=r"\.is_staff\b",
        exts=(".py", ".html"),
        certain=False,
    ),
    Rule(
        "script_load_yaml_json",
        "BaseScript.load_yaml()/load_json()",
        "parse files directly with yaml/json",
        "removed",
        (4, 5),
        pattern=r"self\.load_(yaml|json)\(",
    ),
    # ---- NetBox 4.6 deprecations, removed in 4.7 ----
    Rule(
        "optional_limit_offset_pagination",
        "OptionalLimitOffsetPagination",
        "use NetBoxPagination",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bOptionalLimitOffsetPagination\b",
    ),
    Rule(
        "expandable_ipaddress_field",
        "ExpandableIPAddressField",
        "use ExpandableIPNetworkField",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bExpandableIPAddressField\b",
    ),
    Rule(
        "expand_ipaddress_pattern",
        "expand_ipaddress_pattern()",
        "use expand_ipnetwork_pattern()",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bexpand_ipaddress_pattern\b",
    ),
    Rule(
        "default_action_permissions",
        "DEFAULT_ACTION_PERMISSIONS",
        "declare actions as a dict of permissions",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bDEFAULT_ACTION_PERMISSIONS\b",
    ),
    Rule(
        "legacy_actions",
        "LEGACY_ACTIONS / legacy view action mappings",
        "declare `actions` as a dict of permissions",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bLEGACY_ACTIONS\b|\baction_perms\s*=",
    ),
    Rule(
        "registry_models",
        "registry['models'] / registry['denormalized_fields']",
        "use ObjectType.objects.public()",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"registry\[\s*['\"](models|denormalized_fields)['\"]\s*\]",
    ),
    Rule(
        "sentry_legacy",
        "Legacy SENTRY_* settings",
        "use SENTRY_CONFIG",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\bSENTRY_(DSN|SAMPLE_RATE|SEND_DEFAULT_PII|TRACES_SAMPLE_RATE)\b",
    ),
    Rule(
        "querystring_request",
        "{% querystring request ... %} (NetBox tag)",
        "use Django's {% querystring ... %} without the request argument",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\{%\s*querystring\s+request\b",
        exts=(".html",),
    ),
    Rule(
        "housekeeping_command",
        "`housekeeping` management command",
        "call the individual management commands added in 4.6",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"call_command\(\s*['\"]housekeeping['\"]",
    ),
    Rule(
        "webhook_context_keys",
        "Webhook context request_id/username",
        "use request.id / request.user",
        "removed",
        (4, 7),
        (4, 6),
        pattern=r"\{\{\s*(request_id|username)\s*\}\}",
        exts=(".html", ".j2", ".jinja", ".jinja2"),
        certain=False,
    ),
    Rule(
        "login_required",
        "LOGIN_REQUIRED setting",
        "LOGIN_REQUIRED is deprecated; rely on NetBox's own auth enforcement",
        "deprecated",
        (4, 6),
        pattern=r"\bLOGIN_REQUIRED\b",
    ),
    # ---- NetBox 4.7 ----
    Rule(
        "config_context_serializers",
        "DeviceWithConfigContextSerializer / VirtualMachineWithConfigContextSerializer",
        "use DeviceSerializer / VirtualMachineSerializer (merged)",
        "removed",
        (4, 7),
        pattern=r"\b(Device|VirtualMachine)WithConfigContextSerializer\b",
    ),
    Rule(
        "populate_cf_defaults",
        "CustomFieldsMixin.populate_custom_field_defaults()",
        "removed; custom field defaults are applied by NetBox",
        "removed",
        (4, 7),
        pattern=r"\bpopulate_custom_field_defaults\b",
    ),
    Rule(
        "send_webhook_username",
        "send_webhook(..., username=...)",
        "drop the username argument (use request.user in templates)",
        "removed",
        (4, 7),
        pattern=r"send_webhook\([^)]*\busername\s*=",
    ),
    Rule(
        "email_settings",
        "settings.EMAIL_* (HOST/PORT/USER/PASSWORD/SSL/TLS/TIMEOUT/BACKEND)",
        "use Django's MAILERS / NetBox EMAIL['SERVER']",
        "removed",
        (4, 7),
        pattern=r"settings\.EMAIL_(HOST|PORT|HOST_USER|HOST_PASSWORD|USE_SSL|USE_TLS|TIMEOUT|SSL_CERTFILE|SSL_KEYFILE|BACKEND)\b",
    ),
    Rule(
        "related_link_column",
        "django-tables2 RelatedLinkColumn",
        "use a LinkColumn / NetBox column (removed in django-tables2 3.0)",
        "removed",
        (4, 7),
        pattern=r"\bRelatedLinkColumn\b",
    ),
    Rule(
        "mptt_methods",
        "MPTT methods get_root()/get_family()/is_leaf_node()/move_to()/insert_at()",
        "NetBox hierarchical models are ltree-backed; use get_ancestors()/get_descendants()/get_children()",
        "removed",
        (4, 7),
        pattern=r"\.(get_root|get_family|is_leaf_node|move_to|insert_at)\(",
        certain=False,
    ),
    Rule(
        "mptt_columns",
        "MPTT columns lft/rght/tree_id (or level) in queries",
        "dropped in 4.7; order/filter on the ltree path or name instead",
        "removed",
        (4, 7),
        pattern=r"['\"]-?(lft|rght|tree_id)['\"]|\b(lft|rght|tree_id)__|order_by\([^)]*['\"]-?level['\"]",
        certain=False,
    ),
    Rule(
        "nested_group_model",
        "MPTT-backed NestedGroupModel",
        "use NestedLtreeGroupModel",
        "deprecated",
        (4, 7),
        import_module=r"^netbox\.models",
        import_names=("NestedGroupModel",),
    ),
    Rule(
        "jinja2_filters_setting",
        "JINJA2_FILTERS setting",
        "renamed JINJA_FILTERS (old name removed in v5.0)",
        "deprecated",
        (4, 7),
        pattern=r"\bJINJA2_FILTERS\b",
    ),
    # ---- APIs newer than some NetBox releases ----
    Rule(
        "model_families",
        "PrimaryModel/OrganizationalModel/NestedGroupModel base classes",
        "requires NetBox 4.5+",
        "introduced",
        (4, 5),
        import_module=r"^netbox\.(models|tables|filtersets|forms|api\.serializers|graphql)",
        import_names=tuple(
            f"{fam}{suffix}"
            for fam in ("PrimaryModel", "OrganizationalModel", "NestedGroupModel")
            for suffix in (
                "",
                "Table",
                "FilterSet",
                "Form",
                "BulkEditForm",
                "ImportForm",
                "FilterSetForm",
                "Serializer",
                "Type",
                "Filter",
            )
        ),
    ),
    Rule(
        "object_action",
        "ObjectAction",
        "requires NetBox 4.4+",
        "introduced",
        (4, 4),
        import_module=r"^(netbox|utilities|extras|core|dcim|ipam)(\.|$)",
        import_names=("ObjectAction",),
    ),
    Rule(
        "ltree_model",
        "NestedLtreeGroupModel",
        "requires NetBox 4.7+",
        "introduced",
        (4, 7),
        import_module=r"^(netbox|utilities|extras|core|dcim|ipam)(\.|$)",
        import_names=("NestedLtreeGroupModel",),
    ),
    Rule(
        "generic_object_field",
        "GenericObjectChoiceField / GenericObjectFormMixin",
        "requires NetBox 4.7+",
        "introduced",
        (4, 7),
        import_module=r"^(netbox|utilities|extras|core|dcim|ipam)(\.|$)",
        import_names=("GenericObjectChoiceField", "GenericObjectFormMixin"),
    ),
    Rule(
        "event_rule_action",
        "EventRuleAction subclass",
        "requires NetBox 4.7+",
        "introduced",
        (4, 7),
        import_module=r"^(netbox|utilities|extras|core|dcim|ipam)(\.|$)",
        import_names=("EventRuleAction",),
    ),
]

# PluginConfig attributes and the NetBox release that added them
CONFIG_ATTR_INTRODUCED = {
    "events_pipeline": (4, 2),
    "release_track": (4, 3),
    "serializer_resolver": (4, 6),
    "event_rule_actions": (4, 7),
    "jinja_filters": (4, 7),
    "graphql_type_extensions": (4, 7),
    "graphql_filter_extensions": (4, 7),
}


@dataclass
class Hit:
    rule: Rule
    locations: list[str]


def _fmt(v: tuple) -> str:
    return f"{v[0]}.{v[1]}"


def _collect_imports(tree) -> list[tuple[str, str, int]]:
    """Return (module, name, lineno) for every import in a module."""
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for a in node.names:
                out.append((node.module, a.name, node.lineno))
        elif isinstance(node, ast.Import):
            for a in node.names:
                out.append((a.name, "", node.lineno))
    return out


def scan_rules(pkg_path: str) -> list[Hit]:
    """Run every rule over the plugin package; return rules that matched with sample locations."""
    found: dict[str, Hit] = {}
    exts = tuple(sorted({e for r in RULES for e in r.exts}))
    for rel, full in iter_files(pkg_path, exts):
        text = read_text(full)
        imports = (
            _collect_imports(parse_py(full) or ast.Module(body=[], type_ignores=[])) if rel.endswith(".py") else []
        )
        for rule in RULES:
            if not rel.endswith(rule.exts):
                continue
            if rule.path_hint and rule.path_hint not in rel:
                continue
            lines = []
            if rule.import_module or rule.import_names:
                for module, name, lineno in imports:
                    mod_ok = rule.import_module is None or re.search(rule.import_module, module)
                    name_ok = not rule.import_names or name in rule.import_names
                    if mod_ok and name_ok:
                        lines.append(lineno)
            if rule.pattern and not (rule.import_module and lines):
                for m in re.finditer(rule.pattern, text):
                    lines.append(text.count("\n", 0, m.start()) + 1)
            if lines:
                hit = found.setdefault(rule.id, Hit(rule, []))
                hit.locations.extend(f"{rel}:{n}" for n in sorted(set(lines)))
    return [found[r.id] for r in RULES if r.id in found]


def _requires_python_floor(plugin_path: str) -> tuple[int, int] | None:
    try:
        import tomllib
    except ImportError:  # pragma: no cover
        return None
    path = os.path.join(plugin_path, "pyproject.toml")
    if not os.path.isfile(path):
        return None
    try:
        with open(path, "rb") as f:
            spec = tomllib.load(f).get("project", {}).get("requires-python", "")
    except Exception:
        return None
    m = re.search(r">=?\s*(\d+)\.(\d+)", spec)
    return (int(m.group(1)), int(m.group(2))) if m else None


def _parse_compat_table(text: str) -> list[tuple[str, str, str]]:
    """Return (release, min, max) rows from a markdown compatibility table."""
    rows = []
    for line in text.splitlines():
        cells = [c.strip().strip("`*") for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and parse_version(cells[0]) and parse_version(cells[1]):
            rows.append((cells[0], cells[1], cells[2] if len(cells) > 2 else ""))
    return rows


def _check_compatibility_md(plugin_path, plugin_version, min_v, max_v, results):
    path = os.path.join(plugin_path, "COMPATIBILITY.md")
    if not os.path.isfile(path):
        results.append(
            CheckResult(
                "compatibility_md",
                Severity.WARNING,
                "COMPATIBILITY.md not found (NetBox plugin docs: table of Release / Minimum / Maximum NetBox Version)",
            )
        )
        return
    rows = _parse_compat_table(read_text(path))
    if not rows:
        results.append(
            CheckResult("compatibility_md", Severity.WARNING, "COMPATIBILITY.md has no Release | Min | Max table")
        )
        return
    results.append(
        CheckResult("compatibility_md", Severity.PASS, f"COMPATIBILITY.md table with {len(rows)} release(s)")
    )
    pv = parse_version(plugin_version)
    row = next((r for r in rows if pv and parse_version(r[0]) == pv), None)
    if not row:
        results.append(
            CheckResult(
                "compatibility_md_current",
                Severity.WARNING,
                f"COMPATIBILITY.md has no row for current version {plugin_version}",
            )
        )
        return
    mismatches = []
    if min_v and parse_version(row[1]) != parse_version(min_v):
        mismatches.append(f"min {row[1]} vs min_version {min_v}")
    if max_v and row[2] and parse_version(row[2]) != parse_version(max_v):
        mismatches.append(f"max {row[2]} vs max_version {max_v}")
    if mismatches:
        results.append(
            CheckResult(
                "compatibility_md_current",
                Severity.WARNING,
                f"COMPATIBILITY.md row {row[0]} disagrees with PluginConfig: " + "; ".join(mismatches),
            )
        )
    else:
        results.append(
            CheckResult(
                "compatibility_md_current", Severity.PASS, f"COMPATIBILITY.md row {row[0]} matches PluginConfig"
            )
        )


def check_compatibility(
    plugin_path: str, pkg_dir: str | None, plugin_version: str | None = None, target: str | None = None
) -> CategoryResult:
    """Scan for NetBox API changes and give a per-release compatibility verdict."""
    cat = CategoryResult(name="NetBox Compatibility", icon="N")
    results = cat.results
    if not pkg_dir:
        results.append(CheckResult("package", Severity.ERROR, "No package directory to check"))
        return cat
    pkg_path = os.path.join(plugin_path, pkg_dir)

    attrs = {}
    tree = parse_py(os.path.join(pkg_path, "__init__.py"))
    cfg = _find_pluginconfig_class(tree) if tree else None
    if cfg:
        attrs = _get_class_attributes(cfg)
        # also count attributes set to non-string values (lists, calls, etc.)
        for node in cfg.body:
            if isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        attrs.setdefault(t.id, "__present__")
    min_s = attrs.get("min_version") if not str(attrs.get("min_version", "")).startswith("__") else None
    max_s = attrs.get("max_version") if not str(attrs.get("max_version", "")).startswith("__") else None
    min_v = parse_version(min_s)
    max_v = parse_version(max_s)
    min_mm = min_v[:2] if min_v else None
    max_mm = max_v[:2] if max_v else None

    target_v = parse_version(target)
    target_mm = target_v[:2] if target_v else (max_mm if max_mm and max_mm <= LATEST_NETBOX else LATEST_NETBOX)

    hits = scan_rules(pkg_path)

    # PluginConfig attributes newer than min_version
    attr_hits = [(a, v) for a, v in CONFIG_ATTR_INTRODUCED.items() if a in attrs]

    # ---- per-rule findings, graded against the target release ----
    for hit in hits:
        r = hit.rule
        where = ", ".join(hit.locations[:3]) + (f" (+{len(hit.locations) - 3} more)" if len(hit.locations) > 3 else "")
        if r.kind == "removed":
            if r.version <= target_mm:
                sev = Severity.ERROR if r.certain else Severity.WARNING
                state = f"removed in NetBox {_fmt(r.version)}"
            elif r.deprecated_in and r.deprecated_in <= target_mm:
                sev = Severity.WARNING
                state = f"deprecated in {_fmt(r.deprecated_in)}, removed in {_fmt(r.version)}"
            else:
                sev = Severity.INFO
                state = f"removed in NetBox {_fmt(r.version)}"
            verify = "" if r.certain else " (verify: may be your own code)"
            results.append(CheckResult(f"api_{r.id}", sev, f"{r.message}: {state}{verify}. Fix: {r.fix}. At {where}"))
        elif r.kind == "deprecated":
            sev = Severity.WARNING if r.version <= target_mm else Severity.INFO
            results.append(
                CheckResult(
                    f"api_{r.id}", sev, f"{r.message}: deprecated in NetBox {_fmt(r.version)}. {r.fix}. At {where}"
                )
            )
        elif r.kind == "introduced":
            if min_mm and r.version > min_mm:
                results.append(
                    CheckResult(
                        f"api_{r.id}",
                        Severity.ERROR,
                        f"{r.message} {r.fix} but min_version is {min_s}. Raise min_version. At {where}",
                    )
                )
            else:
                results.append(CheckResult(f"api_{r.id}", Severity.PASS, f"{r.message} ({r.fix}) — fits min_version"))

    for attr, v in attr_hits:
        if min_mm and v > min_mm:
            results.append(
                CheckResult(
                    f"cfg_{attr}",
                    Severity.ERROR,
                    f"PluginConfig.{attr} needs NetBox {_fmt(v)}+ but min_version is {min_s}",
                )
            )

    if not any(h.rule.kind in ("removed", "deprecated") for h in hits):
        results.append(
            CheckResult(
                "api_removed",
                Severity.PASS,
                f"No removed or deprecated NetBox APIs found ({len([r for r in RULES if r.kind != 'introduced'])} rules)",
            )
        )

    # ---- Python version vs NetBox 4.5+ ----
    py_floor = _requires_python_floor(plugin_path)
    if py_floor and (max_mm is None or max_mm >= (4, 5)) and py_floor < (3, 12):
        results.append(
            CheckResult(
                "python_floor",
                Severity.INFO,
                f"requires-python allows {py_floor[0]}.{py_floor[1]}, but NetBox 4.5+ runs only on Python 3.12-3.14",
            )
        )

    # ---- COMPATIBILITY.md ----
    _check_compatibility_md(plugin_path, plugin_version, min_s, max_s, results)

    # ---- per-release verdict ----
    for minor in range(FIRST_NETBOX[1], LATEST_NETBOX[1] + 1):
        v = (4, minor)
        declared = (min_mm is None or min_mm <= v) and (max_mm is None or v <= max_mm)
        blockers, maybes, deps = [], [], []
        for hit in hits:
            r = hit.rule
            if r.kind == "removed" and r.version <= v:
                (blockers if r.certain else maybes).append(r.id)
            elif r.kind == "removed" and r.deprecated_in and r.deprecated_in <= v:
                deps.append(r.id)
            elif r.kind == "deprecated" and r.version <= v:
                deps.append(r.id)
            elif r.kind == "introduced" and v < r.version:
                blockers.append(r.id)
        for attr, introduced in attr_hits:
            if v < introduced:
                blockers.append(f"PluginConfig.{attr}")

        label = f"NetBox {_fmt(v)}"
        if blockers:
            status, sev = "incompatible (" + ", ".join(blockers[:4]) + ")", (
                Severity.ERROR if declared else Severity.INFO
            )
        elif not declared:
            status, sev = "outside declared min/max_version", Severity.INFO
        elif maybes:
            status, sev = "likely compatible — verify " + ", ".join(maybes), Severity.WARNING
        else:
            status, sev = "likely compatible", Severity.PASS
        if deps and not blockers:
            status += f" ({len(deps)} deprecation(s))"
        results.append(CheckResult(f"verdict_{_fmt(v)}", sev, f"{label}: {status}"))

    results.append(
        CheckResult(
            "verdict_note",
            Severity.INFO,
            f"Static scan graded against NetBox {_fmt(target_mm)}: 'likely' is not certification — "
            "install into that NetBox release and run migrate + tests to confirm",
        )
    )
    return cat

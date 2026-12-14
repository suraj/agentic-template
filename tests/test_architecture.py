"""Enforce strict core / domain / adapter architectural boundaries."""

import ast
from pathlib import Path, PurePosixPath
import re


ROOT = Path(__file__).resolve().parents[1]

DOMAIN_FORBIDDEN_PACKAGES = frozenset({
    "alembic",
    "asyncpg",
    "dotenv",
    "fastapi",
    "httpx",
    "pydantic",
    "sqlalchemy",
    "starlette",
    "uvicorn",
})

FRONTEND_FORBIDDEN_FRAMEWORK_PACKAGES = frozenset({
    "react",
    "react-dom",
    "@testing-library/react",
})

FRONTEND_BROWSER_GLOBALS = re.compile(
    r"(?<!\.)\b(?:window|document|fetch|localStorage|sessionStorage|navigator)\b(?!\s*\??:)"
    r"|\bglobalThis\.(?:window|document|fetch|localStorage|sessionStorage|navigator)\b"
)

# Single-pass TS token scanner: comments, string literals, or template literals.
TS_TOKEN = re.compile(
    r"//[^\n]*"
    r"|/\*.*?\*/"
    r"|'(?:\\.|[^'\\])*'"
    r'|"(?:\\.|[^"\\])*"'
    r"|`(?:\\.|[^`\\])*`",
    re.DOTALL,
)

TS_IMPORT_STMT = re.compile(
    r"""(?:(?:^|[;\n])\s*(?:import|export)\b[^;\n]*?\bfrom\s+|(?:^|[;\n])\s*import\s+|\bimport\s*\(\s*)(__STR_\d+__)""",
    re.MULTILINE,
)


def _python_imports(source: str, module_path: Path, root: Path) -> set[str]:
    rel = module_path.relative_to(root)
    package_parts = rel.parent.parts if rel.name == "__init__.py" else rel.with_suffix("").parent.parts
    tree = ast.parse(source, filename=str(module_path))
    imports: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.add(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0:
                base = (node.module,) if node.module else ()
            else:
                up = node.level - 1
                parent = package_parts[: max(0, len(package_parts) - up)] if up else package_parts
                base = (*parent, node.module) if node.module else parent
            if base:
                prefix = ".".join(base)
                imports.add(prefix)
                for alias in node.names:
                    if alias.name != "*":
                        imports.add(f"{prefix}.{alias.name}")
        elif isinstance(node, ast.Call) and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
            is_builtin_import = isinstance(node.func, ast.Name) and node.func.id == "__import__"
            is_importlib = isinstance(node.func, ast.Attribute) and node.func.attr == "import_module"
            if is_builtin_import or is_importlib:
                imports.add(node.args[0].value)
    return imports


def _matches_prefix(target: str, prefix: str) -> bool:
    return target == prefix or target.startswith(prefix + ".")


def check_backend_boundaries(root: Path = ROOT) -> list[str]:
    violations: list[str] = []
    app_dir = root / "app"
    for path in sorted(app_dir.rglob("*.py")):
        rel = path.relative_to(app_dir)
        layer = rel.parts[0] if len(rel.parts) > 1 else ""
        if layer not in {"core", "domain", "adapters"}:
            continue
        imports = _python_imports(path.read_text(), path, root)
        for target in sorted(imports):
            if layer == "domain":
                for forbidden in ("app.core", "app.adapters", "app.main"):
                    if _matches_prefix(target, forbidden):
                        violations.append(f"{path.relative_to(root)}: domain cannot import {target}")
                top = target.split(".", 1)[0]
                if top in DOMAIN_FORBIDDEN_PACKAGES:
                    violations.append(f"{path.relative_to(root)}: domain cannot import framework package {target}")
            elif layer == "core":
                for forbidden in ("app.domain", "app.adapters", "app.main"):
                    if _matches_prefix(target, forbidden):
                        violations.append(f"{path.relative_to(root)}: core cannot import {target}")
            elif layer == "adapters":
                if _matches_prefix(target, "app.main"):
                    violations.append(f"{path.relative_to(root)}: adapters cannot import {target}")
    return violations


def _scan_ts(source: str) -> tuple[list[str], str]:
    """Strip TS comments safely and separate string literals from code."""
    strings: dict[str, str] = {}

    def replace(match: re.Match[str]) -> str:
        token = match.group(0)
        if token.startswith(("//", "/*")):
            return "\n" * token.count("\n")
        if token[0] in ("'", '"'):
            placeholder = f"__STR_{len(strings)}__"
            strings[placeholder] = token[1:-1]
            return placeholder
        return '""'

    tokenized = TS_TOKEN.sub(replace, source)
    specifiers = [strings[key] for key in TS_IMPORT_STMT.findall(tokenized) if key in strings]
    code_only = re.sub(r"__STR_\d+__", '""', tokenized)
    return specifiers, code_only


def _resolve_ts_relative(file_rel: PurePosixPath, specifier: str) -> PurePosixPath:
    combined = PurePosixPath(*file_rel.parent.parts, *PurePosixPath(specifier).parts)
    resolved: list[str] = []
    for part in combined.parts:
        if part in ("", "."):
            continue
        if part == "..":
            if resolved and resolved[-1] != "..":
                resolved.pop()
            else:
                resolved.append("..")
        else:
            resolved.append(part)
    return PurePosixPath(*resolved)


def check_frontend_boundaries(root: Path = ROOT) -> list[str]:
    violations: list[str] = []
    src_dir = root / "frontend" / "src"
    for path in sorted(src_dir.rglob("*")):
        if path.suffix not in {".ts", ".tsx"} or ".test." in path.name:
            continue
        rel = PurePosixPath(*path.relative_to(src_dir).parts)
        layer = rel.parts[0] if len(rel.parts) > 1 else ""
        if layer not in {"core", "domain"}:
            continue
        specifiers, code_only = _scan_ts(path.read_text())
        for specifier in specifiers:
            if specifier.startswith("."):
                resolved = _resolve_ts_relative(rel, specifier)
                target_layer = resolved.parts[0] if resolved.parts else ""
                if target_layer != layer:
                    violations.append(f"{path.relative_to(root)}: {layer} cannot import {specifier}")
            else:
                pkg = "/".join(specifier.split("/")[:2]) if specifier.startswith("@") else specifier.split("/")[0]
                if pkg in FRONTEND_FORBIDDEN_FRAMEWORK_PACKAGES:
                    violations.append(f"{path.relative_to(root)}: {layer} cannot import {specifier}")
        if layer == "domain":
            for match in FRONTEND_BROWSER_GLOBALS.findall(code_only):
                violations.append(f"{path.relative_to(root)}: domain cannot reference browser global {match}")
    return violations


def test_backend_core_domain_boundaries():
    assert check_backend_boundaries(ROOT) == []


def test_frontend_core_domain_boundaries():
    assert check_frontend_boundaries(ROOT) == []


def test_architecture_checker_catches_backend_violations(tmp_path):
    (tmp_path / "app/domain").mkdir(parents=True)
    (tmp_path / "app/core").mkdir(parents=True)
    (tmp_path / "app/adapters").mkdir(parents=True)
    (tmp_path / "app/domain/rules.py").write_text(
        "import importlib\n"
        "from fastapi import APIRouter\n"
        "from ..core import db\n"
        "importlib.import_module('sqlalchemy')\n"
    )
    (tmp_path / "app/core/helper.py").write_text("from app.domain import rules\n")
    (tmp_path / "app/adapters/http.py").write_text("from app import main\n")

    violations = check_backend_boundaries(tmp_path)
    assert any("framework package fastapi" in v for v in violations)
    assert any("framework package sqlalchemy" in v for v in violations)
    assert any("domain cannot import app.core.db" in v for v in violations)
    assert any("core cannot import app.domain" in v for v in violations)
    assert any("adapters cannot import app.main" in v for v in violations)


def test_architecture_checker_catches_frontend_violations_without_false_positives(tmp_path):
    (tmp_path / "frontend/src/domain").mkdir(parents=True)
    (tmp_path / "frontend/src/core").mkdir(parents=True)
    (tmp_path / "frontend/src/domain/clean.ts").write_text(
        "export type Slot = { window: string; documentUrl: string };\n"
        "export const label = (slot: Slot) => `Close this window at https://example.com/${slot.window}`;\n"
        'export const note = "Loaded from \'react\'";\n'
    )
    (tmp_path / "frontend/src/domain/bad.ts").write_text(
        "import { useState } from 'react';\n"
        "import { apiFetch } from '../core/api';\n"
        "import { leaked } from '../../../domain/outside';\n"
        "export const bad = () => fetch('/api/x') || globalThis.window;\n"
    )
    (tmp_path / "frontend/src/core/client.ts").write_text(
        "import '../domain/bad';\n"
        "import '../main';\n"
        "import React from 'react';\n"
    )

    violations = check_frontend_boundaries(tmp_path)
    assert not any("clean.ts" in v for v in violations)
    assert any("domain cannot import react" in v for v in violations)
    assert any("domain cannot import ../core/api" in v for v in violations)
    assert any("domain cannot import ../../../domain/outside" in v for v in violations)
    assert any("browser global fetch" in v for v in violations)
    assert any("browser global globalThis.window" in v for v in violations)
    assert any("core cannot import ../domain/bad" in v for v in violations)
    assert any("core cannot import ../main" in v for v in violations)
    assert any("core cannot import react" in v for v in violations)

"""Section 11.1: the evaluator imports nothing from executor, rail or upstream (or any service package).

The scan is static (AST) and covers plain, aliased, from- and relative imports plus ``importlib`` and
``__import__`` calls with a literal name. A runtime check confirms the forbidden modules are not loaded.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
PKG_DIR = ROOT / "src" / "tbp" / "evaluator"
FORBIDDEN = ("tbp.executor", "tbp.upstream", "tbp.rail")
ALLOWED_TBP = ("tbp.contracts", "tbp.evaluator")


def _is_forbidden(module: str) -> bool:
    return any(module == f or module.startswith(f + ".") for f in FORBIDDEN)


def _is_tbp_outside_allowed(module: str) -> bool:
    if module != "tbp" and not module.startswith("tbp."):
        return False
    return not any(module == a or module.startswith(a + ".") for a in ALLOWED_TBP)


def scan_source(source: str, package: str = "tbp.evaluator") -> list[str]:
    """Return the offending module names imported by ``source`` (``package`` resolves relative imports)."""
    bad: list[str] = []
    for node in ast.walk(ast.parse(source)):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base_parts = package.split(".")
                base_parts = base_parts[: len(base_parts) - (node.level - 1)]
                base = ".".join(base_parts)
                mod = f"{base}.{node.module}" if node.module else base
            else:
                mod = node.module or ""
            names = [mod] + [f"{mod}.{a.name}" for a in node.names if a.name != "*"]
        elif isinstance(node, ast.Call) and node.args:
            fn = node.func
            fname = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", "")
            arg = node.args[0]
            if fname in {"import_module", "__import__"} and isinstance(arg, ast.Constant):
                if isinstance(arg.value, str):
                    names = [arg.value]
        for n in names:
            if _is_forbidden(n) or _is_tbp_outside_allowed(n):
                bad.append(n)
    return bad


def _evaluator_files() -> list[Path]:
    return sorted(PKG_DIR.rglob("*.py"))


def test_evaluator_package_exists_and_is_scanned() -> None:
    names = {p.name for p in _evaluator_files()}
    assert {"__init__.py", "bundle.py", "registry.py", "quiescence.py"} <= names


@pytest.mark.parametrize("path", _evaluator_files(), ids=lambda p: p.name)
def test_evaluator_imports_no_forbidden_package(path: Path) -> None:
    rel = path.relative_to(ROOT / "src").with_suffix("")
    parts = list(rel.parts)
    package = ".".join(parts if parts[-1] == "__init__" and parts.pop() else parts[:-1])
    assert scan_source(path.read_text(encoding="utf-8"), package) == []


@pytest.mark.parametrize(
    "source",
    [
        "import tbp.executor",
        "import tbp.rail.app as r",
        "from tbp.upstream import models",
        "from tbp import executor",
        "from tbp.upstream.models import Fence",
        "from .. import rail",
        "from ..executor import state",
        "import importlib\nimportlib.import_module('tbp.rail')",
        "__import__('tbp.upstream')",
        "import tbp.adversary",
    ],
)
def test_scanner_flags_violations(source: str) -> None:
    assert scan_source(source) != [], source


@pytest.mark.parametrize(
    "source",
    [
        "import json\nfrom pydantic import BaseModel",
        "from tbp.contracts.models import EvidenceBundle",
        "from tbp.contracts import digest",
        "from . import bundle",
        "from .registry import load_registry",
        "import tbp.evaluator.quiescence",
    ],
)
def test_scanner_accepts_allowed_imports(source: str) -> None:
    assert scan_source(source) == []


def test_forbidden_modules_not_loaded_at_runtime() -> None:
    code = (
        "import sys; sys.path.insert(0, sys.argv[1]);"
        "import tbp.evaluator, tbp.evaluator.bundle, tbp.evaluator.registry, tbp.evaluator.quiescence;"
        "bad = sorted(m for m in sys.modules if m.split('.')[:2] in "
        "(['tbp','executor'], ['tbp','upstream'], ['tbp','rail']));"
        "print(bad); raise SystemExit(1 if bad else 0)"
    )
    res = subprocess.run(
        [sys.executable, "-I", "-c", code, str(ROOT / "src")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stdout + res.stderr

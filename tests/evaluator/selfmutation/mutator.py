"""AST mutation operators for the evaluator decision functions (Task 75). Standard library only.

Operators (one site each):
  cmp      flip one comparison operator: == and !=, < and <=, > and >=
  boolop   swap ``and`` and ``or``
  not      drop a ``not``
  if       replace an ``if`` condition with ``False``
  severity change a ``Severity.X`` constant (VIOLATION to UNRESOLVED, UNRESOLVED to VIOLATION,
           RESIDUAL to INFO, INFO to RESIDUAL)

``sites(source, funcs)`` lists the sites in the named top-level functions, nested functions included,
in a fixed order; ``apply(source, funcs, index)`` returns the source with exactly that site mutated.
Not collected by pytest.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass

CMP = {
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
}
SEV = {"VIOLATION": "UNRESOLVED", "UNRESOLVED": "VIOLATION", "RESIDUAL": "INFO", "INFO": "RESIDUAL"}


@dataclass(frozen=True)
class Site:
    index: int
    func: str
    line: int
    op: str
    detail: str


def _funcs(tree: ast.Module, names: set[str]) -> list[ast.FunctionDef]:
    return [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in names]


def _visit(tree: ast.Module, names: set[str]) -> list[tuple[str, ast.AST, str, str]]:
    """(function name, node, operator, detail) for every site, in a deterministic order."""
    out: list[tuple[str, ast.AST, str, str]] = []
    for fn in _funcs(tree, names):
        for node in ast.walk(fn):
            if isinstance(node, ast.Compare):
                for i, op in enumerate(node.ops):
                    if type(op) in CMP:
                        out.append(
                            (fn.name, node, "cmp", f"{i}:{type(op).__name__}->{CMP[type(op)].__name__}")
                        )
            elif isinstance(node, ast.BoolOp):
                other = "Or" if isinstance(node.op, ast.And) else "And"
                out.append((fn.name, node, "boolop", f"{type(node.op).__name__}->{other}"))
            elif isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
                out.append((fn.name, node, "not", "drop not"))
            elif isinstance(node, ast.If):
                out.append((fn.name, node, "if", "test->False"))
            elif (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id == "Severity"
                and node.attr in SEV
            ):
                out.append((fn.name, node, "severity", f"{node.attr}->{SEV[node.attr]}"))
    return out


def sites(source: str, funcs: set[str]) -> list[Site]:
    return [
        Site(i, fn, getattr(node, "lineno", 0), op, detail)
        for i, (fn, node, op, detail) in enumerate(_visit(ast.parse(source), funcs))
    ]


def apply(source: str, funcs: set[str], index: int) -> str:
    tree = ast.parse(source)
    _fn, node, op, detail = _visit(tree, funcs)[index]
    if op == "cmp":
        assert isinstance(node, ast.Compare)
        i = int(detail.split(":", 1)[0])
        node.ops[i] = CMP[type(node.ops[i])]()
    elif op == "boolop":
        assert isinstance(node, ast.BoolOp)
        node.op = ast.Or() if isinstance(node.op, ast.And) else ast.And()
    elif op == "not":
        assert isinstance(node, ast.UnaryOp)
        # replace the node in place by its operand: copy the operand's fields into the UnaryOp object is not
        # possible, so rewrite through the parent below
        _replace(tree, node, node.operand)
    elif op == "if":
        assert isinstance(node, ast.If)
        node.test = ast.Constant(value=False)
    elif op == "severity":
        assert isinstance(node, ast.Attribute)
        node.attr = SEV[node.attr]
    ast.fix_missing_locations(tree)
    return ast.unparse(tree) + "\n"


def _replace(tree: ast.AST, old: ast.AST, new: ast.AST) -> None:
    for parent in ast.walk(tree):
        for field, value in ast.iter_fields(parent):
            if value is old:
                setattr(parent, field, new)
                return
            if isinstance(value, list):
                for i, item in enumerate(value):
                    if item is old:
                        value[i] = new
                        return
    raise AssertionError("parent not found")

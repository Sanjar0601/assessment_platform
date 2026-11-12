"""
AST-based rule checker.
Never executes student code — parse only.
Rules from SPEC.md section 4.
"""
from __future__ import annotations

import ast


def _count_code_lines(code: str) -> int:
    """Count non-empty, non-comment lines."""
    count = 0
    for line in code.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith("#"):
            count += 1
    return count


def _has_recursion(tree: ast.AST) -> bool:
    """
    Check whether any function in the tree calls itself recursively.
    A function is recursive if its body contains a Call whose func name
    matches the enclosing function's name.
    """
    class RecursionVisitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.found = False
            self._func_stack: list[str] = []

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._func_stack.append(node.name)
            self.generic_visit(node)
            self._func_stack.pop()

        visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

        def visit_Call(self, node: ast.Call) -> None:
            if self._func_stack:
                func_name = self._func_stack[-1]
                called = None
                if isinstance(node.func, ast.Name):
                    called = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    called = node.func.attr
                if called == func_name:
                    self.found = True
            self.generic_visit(node)

    v = RecursionVisitor()
    v.visit(tree)
    return v.found


def check_ast(code: str, rules: list[dict]) -> list[dict]:
    """
    Check AST rules against student code.

    Returns a list of result dicts, one per rule:
      {"rule": str, "name"?: str, "passed": bool, "error"?: str}

    If the code cannot be parsed, all rules fail with a parse error.
    """
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [
            {
                "rule": r.get("rule", "unknown"),
                **({"name": r["name"]} if "name" in r else {}),
                "passed": False,
                "error": f"SyntaxError: {exc}",
            }
            for r in rules
        ]

    results: list[dict] = []
    for rule_def in rules:
        rule = rule_def.get("rule", "")
        entry: dict = {"rule": rule}
        if "name" in rule_def:
            entry["name"] = rule_def["name"]

        try:
            if rule == "defines_function":
                name = rule_def["name"]
                passed = any(
                    isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                    and node.name == name
                    for node in ast.walk(tree)
                )
            elif rule == "defines_class":
                name = rule_def["name"]
                passed = any(
                    isinstance(node, ast.ClassDef) and node.name == name
                    for node in ast.walk(tree)
                )
            elif rule == "uses_loop":
                passed = any(
                    isinstance(node, (ast.For, ast.While))
                    for node in ast.walk(tree)
                )
            elif rule == "uses_construct":
                construct = rule_def.get("value", rule_def.get("construct", ""))
                if construct == "try":
                    passed = any(
                        isinstance(node, (ast.Try, ast.TryStar))
                        for node in ast.walk(tree)
                    )
                elif construct == "with":
                    passed = any(
                        isinstance(node, (ast.With, ast.AsyncWith))
                        for node in ast.walk(tree)
                    )
                elif construct == "list_comprehension":
                    passed = any(
                        isinstance(node, ast.ListComp)
                        for node in ast.walk(tree)
                    )
                elif construct == "lambda":
                    passed = any(
                        isinstance(node, ast.Lambda)
                        for node in ast.walk(tree)
                    )
                elif construct == "recursion":
                    passed = _has_recursion(tree)
                else:
                    raise ValueError(f"Unknown construct: {construct!r}")
            elif rule == "min_lines":
                value = int(rule_def["value"])
                passed = _count_code_lines(code) >= value
            else:
                raise ValueError(f"Unknown rule: {rule!r}")

            entry["passed"] = passed
        except Exception as exc:
            entry["passed"] = False
            entry["error"] = str(exc)

        results.append(entry)

    return results

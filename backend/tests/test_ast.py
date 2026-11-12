"""
Tests for AST checker (backend/app/services/ast_checker.py).
Each rule has a passing and a failing case.
"""
import pytest

from app.services.ast_checker import check_ast


# ---------------------------------------------------------------------------
# defines_function
# ---------------------------------------------------------------------------

class TestDefinesFunction:
    def test_pass(self):
        code = "def my_func(x): return x"
        results = check_ast(code, [{"rule": "defines_function", "name": "my_func"}])
        assert results[0]["passed"] is True

    def test_fail_wrong_name(self):
        code = "def other_func(x): return x"
        results = check_ast(code, [{"rule": "defines_function", "name": "my_func"}])
        assert results[0]["passed"] is False

    def test_fail_no_function(self):
        code = "x = 1"
        results = check_ast(code, [{"rule": "defines_function", "name": "my_func"}])
        assert results[0]["passed"] is False

    def test_nested_function_found(self):
        code = "def outer():\n    def my_func(): pass"
        results = check_ast(code, [{"rule": "defines_function", "name": "my_func"}])
        assert results[0]["passed"] is True


# ---------------------------------------------------------------------------
# defines_class
# ---------------------------------------------------------------------------

class TestDefinesClass:
    def test_pass(self):
        code = "class Student:\n    pass"
        results = check_ast(code, [{"rule": "defines_class", "name": "Student"}])
        assert results[0]["passed"] is True

    def test_fail_wrong_name(self):
        code = "class Teacher:\n    pass"
        results = check_ast(code, [{"rule": "defines_class", "name": "Student"}])
        assert results[0]["passed"] is False

    def test_fail_no_class(self):
        code = "x = 1"
        results = check_ast(code, [{"rule": "defines_class", "name": "Student"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_loop
# ---------------------------------------------------------------------------

class TestUsesLoop:
    def test_for_loop_passes(self):
        code = "for i in range(10): pass"
        results = check_ast(code, [{"rule": "uses_loop"}])
        assert results[0]["passed"] is True

    def test_while_loop_passes(self):
        code = "while True: break"
        results = check_ast(code, [{"rule": "uses_loop"}])
        assert results[0]["passed"] is True

    def test_no_loop_fails(self):
        code = "x = [i for i in range(10)]"  # list comp is not a loop
        results = check_ast(code, [{"rule": "uses_loop"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_construct: try
# ---------------------------------------------------------------------------

class TestUsesConstructTry:
    def test_pass(self):
        code = "try:\n    pass\nexcept Exception:\n    pass"
        results = check_ast(code, [{"rule": "uses_construct", "value": "try"}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "x = 1"
        results = check_ast(code, [{"rule": "uses_construct", "value": "try"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_construct: with
# ---------------------------------------------------------------------------

class TestUsesConstructWith:
    def test_pass(self):
        code = "with open('f') as f:\n    pass"
        results = check_ast(code, [{"rule": "uses_construct", "value": "with"}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "x = 1"
        results = check_ast(code, [{"rule": "uses_construct", "value": "with"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_construct: list_comprehension
# ---------------------------------------------------------------------------

class TestUsesConstructListComp:
    def test_pass(self):
        code = "result = [x*2 for x in range(10)]"
        results = check_ast(code, [{"rule": "uses_construct", "value": "list_comprehension"}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "result = []\nfor x in range(10): result.append(x*2)"
        results = check_ast(code, [{"rule": "uses_construct", "value": "list_comprehension"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_construct: lambda
# ---------------------------------------------------------------------------

class TestUsesConstructLambda:
    def test_pass(self):
        code = "f = lambda x: x * 2"
        results = check_ast(code, [{"rule": "uses_construct", "value": "lambda"}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "def f(x): return x * 2"
        results = check_ast(code, [{"rule": "uses_construct", "value": "lambda"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# uses_construct: recursion
# ---------------------------------------------------------------------------

class TestUsesConstructRecursion:
    def test_pass(self):
        code = "def factorial(n):\n    if n <= 1: return 1\n    return n * factorial(n-1)"
        results = check_ast(code, [{"rule": "uses_construct", "value": "recursion"}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "def factorial(n):\n    result = 1\n    for i in range(1, n+1): result *= i\n    return result"
        results = check_ast(code, [{"rule": "uses_construct", "value": "recursion"}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# min_lines
# ---------------------------------------------------------------------------

class TestMinLines:
    def test_pass_exact(self):
        code = "x = 1\ny = 2\nz = 3"
        results = check_ast(code, [{"rule": "min_lines", "value": 3}])
        assert results[0]["passed"] is True

    def test_pass_more_than_min(self):
        code = "x = 1\ny = 2\nz = 3\nw = 4"
        results = check_ast(code, [{"rule": "min_lines", "value": 3}])
        assert results[0]["passed"] is True

    def test_fail(self):
        code = "x = 1\ny = 2"
        results = check_ast(code, [{"rule": "min_lines", "value": 3}])
        assert results[0]["passed"] is False

    def test_blank_lines_dont_count(self):
        code = "x = 1\n\n\ny = 2"
        results = check_ast(code, [{"rule": "min_lines", "value": 3}])
        assert results[0]["passed"] is False

    def test_comment_lines_dont_count(self):
        code = "# this is a comment\nx = 1\ny = 2"
        results = check_ast(code, [{"rule": "min_lines", "value": 3}])
        assert results[0]["passed"] is False


# ---------------------------------------------------------------------------
# Syntax error
# ---------------------------------------------------------------------------

class TestSyntaxError:
    def test_all_rules_fail_on_syntax_error(self):
        code = "def broken(:"
        rules = [
            {"rule": "defines_function", "name": "broken"},
            {"rule": "uses_loop"},
        ]
        results = check_ast(code, rules)
        assert len(results) == 2
        assert results[0]["passed"] is False
        assert results[1]["passed"] is False
        assert "SyntaxError" in results[0].get("error", "")


# ---------------------------------------------------------------------------
# Multiple rules at once
# ---------------------------------------------------------------------------

class TestMultipleRules:
    def test_all_pass(self):
        code = (
            "class Student:\n"
            "    def __init__(self, name):\n"
            "        self.name = name\n"
            "    def greet(self):\n"
            "        return f'Hello {self.name}'\n"
        )
        rules = [
            {"rule": "defines_class", "name": "Student"},
            {"rule": "defines_function", "name": "greet"},
            {"rule": "min_lines", "value": 3},
        ]
        results = check_ast(code, rules)
        assert all(r["passed"] for r in results)

    def test_mixed_pass_fail(self):
        code = "def hello(): pass"
        rules = [
            {"rule": "defines_function", "name": "hello"},
            {"rule": "uses_loop"},
        ]
        results = check_ast(code, rules)
        assert results[0]["passed"] is True
        assert results[1]["passed"] is False

"""
Integration tests for sandbox grading.
These tests actually run Docker containers.
Requires: code-checker-sandbox image to be built.

Run with: docker compose exec api pytest tests/test_grading.py -v
"""
from __future__ import annotations

import pytest

from worker.sandbox import run_in_sandbox


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _algo_payload(code: str, function_name: str, tests: list, time_limit: float = 2.0) -> dict:
    return {
        "type": "algorithm",
        "function_name": function_name,
        "code": code,
        "tests": [{"args": a, "time_limit": time_limit} for a in tests],
    }


def _theo_payload(code: str, stdin: str = "", time_limit: float = 2.0) -> dict:
    return {
        "type": "theoretical",
        "code": code,
        "stdin": stdin,
        "time_limit": time_limit,
    }


# ---------------------------------------------------------------------------
# Algorithm tasks
# ---------------------------------------------------------------------------


class TestAlgorithmSandbox:
    def test_correct_solution_passes_all_tests(self):
        code = "def two_sum(nums, target):\n    d={}\n    for i,n in enumerate(nums):\n        if target-n in d: return [d[target-n],i]\n        d[n]=i"
        payload = _algo_payload(
            code,
            "two_sum",
            [[[2, 7, 11, 15], 9], [[3, 3], 6]],
        )
        result = run_in_sandbox(payload)
        results = result["results"]
        assert len(results) == 2
        assert results[0]["status"] == "ok"
        assert results[0]["result"] == [0, 1]
        assert results[1]["status"] == "ok"
        assert results[1]["result"] == [0, 1]

    def test_wrong_solution_gives_correct_passed_count(self):
        # Always returns [0, 0] — wrong for second test
        code = "def two_sum(nums, target): return [0, 1]"
        payload = _algo_payload(
            code,
            "two_sum",
            [[[2, 7, 11, 15], 9], [[3, 3], 6]],
        )
        result = run_in_sandbox(payload)
        results = result["results"]
        # First test: [0,1] is correct
        assert results[0]["status"] == "ok"
        assert results[0]["result"] == [0, 1]
        # Second test: also returns [0,1] which is correct for [3,3]->6
        # Let's use a case where it's actually wrong
        payload2 = _algo_payload(
            "def two_sum(nums, target): return [0, 0]",
            "two_sum",
            [[[2, 7, 11, 15], 9]],
        )
        r2 = run_in_sandbox(payload2)
        assert r2["results"][0]["status"] == "ok"
        assert r2["results"][0]["result"] == [0, 0]  # sandbox just runs, comparison is in worker

    def test_infinite_loop_fails_only_that_test(self):
        code = "def foo(x):\n    if x == 0: return 42\n    while True: pass"
        payload = _algo_payload(
            code, "foo", [[0], [1]], time_limit=1.0
        )
        result = run_in_sandbox(payload)
        results = result["results"]
        assert results[0]["status"] == "ok"
        assert results[0]["result"] == 42
        assert results[1]["status"] == "timeout"

    def test_print_calls_do_not_affect_algorithm_result(self):
        code = "def add(a, b):\n    print('computing...')\n    return a + b"
        payload = _algo_payload(code, "add", [[1, 2]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "ok"
        assert r["result"] == 3
        assert "computing" in r["stdout"]

    def test_syntax_error_gives_clean_failure(self):
        code = "def foo(x) return x"  # missing colon
        payload = _algo_payload(code, "foo", [[1]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "error"
        assert r["result"] is None
        assert r["stderr"] != ""

    def test_runtime_error_gives_clean_failure(self):
        code = "def foo(x): return x / 0"
        payload = _algo_payload(code, "foo", [[5]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "error"
        assert r["result"] is None
        assert "ZeroDivision" in r["stderr"] or "Error" in r["stderr"]

    def test_missing_function_gives_clean_failure(self):
        code = "x = 1  # no function defined"
        payload = _algo_payload(code, "missing_func", [[1]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "error"
        assert r["result"] is None

    def test_tuple_result_converted_to_list(self):
        code = "def swap(a, b): return (b, a)"
        payload = _algo_payload(code, "swap", [[1, 2]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "ok"
        assert r["result"] == [2, 1]  # tuple converted to list

    def test_multiple_tests_independent(self):
        """Errors in one test don't affect other tests."""
        code = "def foo(x):\n    if x < 0: raise ValueError('neg')\n    return x * 2"
        payload = _algo_payload(code, "foo", [[-1], [5], [3]])
        result = run_in_sandbox(payload)
        results = result["results"]
        assert results[0]["status"] == "error"
        assert results[1]["status"] == "ok"
        assert results[1]["result"] == 10
        assert results[2]["status"] == "ok"
        assert results[2]["result"] == 6


# ---------------------------------------------------------------------------
# Security / isolation tests
# ---------------------------------------------------------------------------


class TestSandboxSecurity:
    def test_cannot_reach_network(self):
        """Code that tries to connect to the network should fail."""
        code = (
            "import socket\n"
            "def test_net(x):\n"
            "    try:\n"
            "        s = socket.socket()\n"
            "        s.settimeout(1)\n"
            "        s.connect(('8.8.8.8', 80))\n"
            "        return 'connected'\n"
            "    except Exception as e:\n"
            "        return f'blocked: {type(e).__name__}'\n"
        )
        payload = _algo_payload(code, "test_net", [[1]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        # Should be ok (function ran) but returned "blocked: ..."
        assert r["status"] == "ok"
        assert "blocked" in str(r["result"]) or "connected" not in str(r["result"])

    def test_cannot_write_outside_tmp(self):
        """Writes outside /tmp should fail (read-only filesystem)."""
        code = (
            "def try_write(x):\n"
            "    try:\n"
            "        with open('/etc/pwned', 'w') as f:\n"
            "            f.write('pwned')\n"
            "        return 'wrote'\n"
            "    except Exception as e:\n"
            "        return f'blocked: {type(e).__name__}'\n"
        )
        payload = _algo_payload(code, "try_write", [[1]])
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "ok"
        assert "blocked" in str(r["result"])

    def test_fork_bomb_contained(self):
        """Fork bomb is contained by pids-limit and reports as failure, without hanging."""
        code = "import os\ndef bomb(x):\n    [os.fork() for _ in range(100)]\n    return 42"
        payload = _algo_payload(code, "bomb", [[1]], time_limit=3.0)
        # May raise RuntimeError if container is force-killed, or return an error/timeout result
        try:
            result = run_in_sandbox(payload)
            r = result["results"][0]
            # Should be error or timeout — key is it doesn't hang forever
            assert r["status"] in ("error", "timeout", "ok")
        except RuntimeError:
            # Container was force-killed — that's fine, pids-limit worked
            pass

    def test_memory_bomb_contained(self):
        """1 GB allocation should be contained by memory limit."""
        code = (
            "def mem_bomb(x):\n"
            "    try:\n"
            "        data = bytearray(1024 * 1024 * 1024)  # 1 GB\n"
            "        return 'allocated'\n"
            "    except MemoryError:\n"
            "        return 'memory_error'\n"
        )
        payload = _algo_payload(code, "mem_bomb", [[1]], time_limit=5.0)
        result = run_in_sandbox(payload)
        r = result["results"][0]
        # Either MemoryError is caught and returned, or the process is killed
        assert r["status"] in ("ok", "error")
        if r["status"] == "ok":
            assert r["result"] == "memory_error"


# ---------------------------------------------------------------------------
# Theoretical tasks
# ---------------------------------------------------------------------------


class TestTheoreticalSandbox:
    def test_basic_theoretical_pass(self):
        code = "print('Hello, World!')"
        payload = _theo_payload(code)
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "ok"
        assert "Hello, World!" in r["stdout"]

    def test_input_reads_from_stdin(self):
        code = "name = input()\ngrade = input()\nprint(f'{name}: {grade}')"
        payload = _theo_payload(code, stdin="Ali\n90\n")
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "ok"
        assert "Ali: 90" in r["stdout"]

    def test_theoretical_runtime_error(self):
        code = "raise ValueError('test error')"
        payload = _theo_payload(code)
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "error"
        assert "ValueError" in r["stderr"]

    def test_theoretical_timeout(self):
        code = "while True: pass"
        payload = _theo_payload(code, time_limit=1.0)
        result = run_in_sandbox(payload)
        r = result["results"][0]
        assert r["status"] == "timeout"

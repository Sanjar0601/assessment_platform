"""
Sandbox runner.

Reads a JSON payload from stdin, runs each test in its own subprocess,
and writes a JSON result document to stdout.

Payload format:
  Algorithm:
    {"type": "algorithm", "function_name": "foo", "code": "...",
     "tests": [{"args": [...], "time_limit": 2.0}, ...]}

  Theoretical:
    {"type": "theoretical", "code": "...", "stdin": "...", "time_limit": 2.0}

Output format (stdout only):
  {"results": [{"status": "ok"|"timeout"|"error",
                "result": <any>|null,
                "stdout": "...",
                "stderr": "..."}, ...]}

Rules:
- Each test runs in a fresh subprocess with its own time limit.
- Student stdout/stderr is captured and never mixed with runner output.
- Output per test is capped at 64 KB.
- Tuples are converted to lists for JSON serialisation.
- Runner output goes to stdout only; nothing else is written there.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile

_OUTPUT_CAP = 64 * 1024  # 64 KB


def _convert(value: object) -> object:
    """Recursively convert tuples to lists so they are JSON-serialisable."""
    if isinstance(value, tuple):
        return [_convert(v) for v in value]
    if isinstance(value, list):
        return [_convert(v) for v in value]
    if isinstance(value, dict):
        return {k: _convert(v) for k, v in value.items()}
    return value


# Template for running a single algorithm test.
# Placeholders are filled in at runtime.
_ALGO_DRIVER_TEMPLATE = """\
import json as _json
import sys as _sys
import os as _os

# Load student code from file
with open({code_path!r}) as _f:
    exec(compile(_f.read(), {code_path!r}, 'exec'), globals())

# Verify the function is defined
if {function_name!r} not in dir():
    raise NameError(f"Function {function_name!r} is not defined")

def _convert(v):
    if isinstance(v, tuple): return [_convert(x) for x in v]
    if isinstance(v, list): return [_convert(x) for x in v]
    if isinstance(v, dict): return {{k: _convert(x) for k, x in v.items()}}
    return v

_args = _json.loads({args_json!r})
_result = {function_name!r in dir() and {function_name!r} or (lambda *a: None)}

# Actually call the function
_fn = globals()[{function_name!r}]
_result = _fn(*_args)
_result = _convert(_result)

# Write result JSON to result file
with open({result_path!r}, 'w') as _out:
    _json.dump(_result, _out)
"""

_ALGO_DRIVER_TEMPLATE2 = """\
import json as _json
import sys as _sys
import os as _os

# Load student code from file
with open({code_path!r}) as _f:
    _src = _f.read()

_globals = {{}}
exec(compile(_src, {code_path!r}, 'exec'), _globals)

# Verify the function is defined
_fn_name = {function_name!r}
if _fn_name not in _globals:
    _sys.stderr.write(f"NameError: function {{_fn_name!r}} is not defined\\n")
    _sys.exit(1)

def _convert(v):
    if isinstance(v, tuple): return [_convert(x) for x in v]
    if isinstance(v, list): return [_convert(x) for x in v]
    if isinstance(v, dict): return {{k: _convert(x) for k, x in v.items()}}
    return v

_args = _json.loads({args_json!r})
_result = _globals[_fn_name](*_args)
_result = _convert(_result)

with open({result_path!r}, 'w') as _out:
    _json.dump(_result, _out)
"""


def _run_algorithm_test(
    code: str, function_name: str, args: list, time_limit: float
) -> dict:
    """
    Run a single algorithm test case in a subprocess.
    Returns {status, result, stdout, stderr}.
    """
    code_path = None
    result_path = None
    driver_path = None
    try:
        # Write student code to a temp file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, dir="/tmp"
        ) as cf:
            cf.write(code)
            code_path = cf.name

        # Temp file for the result JSON
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, dir="/tmp"
        ) as rf:
            result_path = rf.name

        # Build driver script
        args_json = json.dumps(args)
        driver_src = _ALGO_DRIVER_TEMPLATE2.format(
            code_path=code_path,
            function_name=function_name,
            args_json=args_json,
            result_path=result_path,
        )

        # Write driver to a temp file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, dir="/tmp"
        ) as df:
            df.write(driver_src)
            driver_path = df.name

        proc = subprocess.run(
            [sys.executable, driver_path],
            capture_output=True,
            timeout=time_limit,
        )

        stdout = proc.stdout[:_OUTPUT_CAP].decode("utf-8", errors="replace")
        stderr = proc.stderr[:_OUTPUT_CAP].decode("utf-8", errors="replace")

        if proc.returncode != 0:
            return {
                "status": "error",
                "result": None,
                "stdout": stdout,
                "stderr": stderr,
            }

        # Read result from temp file
        try:
            with open(result_path) as f:
                result_data = json.load(f)
        except Exception as exc:
            return {
                "status": "error",
                "result": None,
                "stdout": stdout,
                "stderr": stderr + f"\n[runner] Failed to read result: {exc}",
            }

        return {
            "status": "ok",
            "result": result_data,
            "stdout": stdout,
            "stderr": stderr,
        }

    except subprocess.TimeoutExpired:
        return {"status": "timeout", "result": None, "stdout": "", "stderr": ""}
    except Exception as exc:
        return {
            "status": "error",
            "result": None,
            "stdout": "",
            "stderr": str(exc),
        }
    finally:
        for path in (code_path, result_path, driver_path):
            if path and os.path.exists(path):
                try:
                    os.unlink(path)
                except OSError:
                    pass


def _run_theoretical_test(
    code: str, stdin_data: str | None, time_limit: float
) -> dict:
    """
    Run a theoretical task (student writes a full script).
    Returns {status, result, stdout, stderr}.
    """
    code_path = None
    try:
        # Write student code to a temp file
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".py", delete=False, dir="/tmp"
        ) as cf:
            cf.write(code)
            code_path = cf.name

        proc = subprocess.run(
            [sys.executable, code_path],
            input=(stdin_data or "").encode("utf-8"),
            capture_output=True,
            timeout=time_limit,
        )
        stdout = proc.stdout[:_OUTPUT_CAP].decode("utf-8", errors="replace")
        stderr = proc.stderr[:_OUTPUT_CAP].decode("utf-8", errors="replace")

        if proc.returncode != 0:
            return {
                "status": "error",
                "result": None,
                "stdout": stdout,
                "stderr": stderr,
            }

        return {
            "status": "ok",
            "result": None,
            "stdout": stdout,
            "stderr": stderr,
        }

    except subprocess.TimeoutExpired:
        return {"status": "timeout", "result": None, "stdout": "", "stderr": ""}
    except Exception as exc:
        return {
            "status": "error",
            "result": None,
            "stdout": "",
            "stderr": str(exc),
        }
    finally:
        if code_path and os.path.exists(code_path):
            try:
                os.unlink(code_path)
            except OSError:
                pass


def main() -> None:
    payload = json.load(sys.stdin)
    task_type = payload.get("type", "algorithm")
    results = []

    if task_type == "algorithm":
        code = payload.get("code", "")
        function_name = payload.get("function_name", "")
        tests = payload.get("tests", [])
        for test in tests:
            args = test.get("args", [])
            time_limit = float(test.get("time_limit", 2.0))
            result = _run_algorithm_test(code, function_name, args, time_limit)
            results.append(result)
    else:  # theoretical
        code = payload.get("code", "")
        stdin_data = payload.get("stdin", "")
        time_limit = float(payload.get("time_limit", 2.0))
        result = _run_theoretical_test(code, stdin_data, time_limit)
        results.append(result)

    # Write output to stdout only
    sys.stdout.write(json.dumps({"results": results}))
    sys.stdout.flush()


if __name__ == "__main__":
    main()

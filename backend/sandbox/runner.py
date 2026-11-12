"""
Sandbox runner — placeholder.

This module will be fully implemented in Step 2.

It will:
- Read a JSON payload from stdin containing student code, function name / stdin, and test cases.
- Run each test case in its own subprocess with the given time limit.
- Capture stdout/stderr per test without letting student output affect results.
- Return a JSON document on stdout: list of {status, result, stdout, stderr} per test.

The runner never receives expected values; comparison happens in the worker.
"""

import json
import sys


def main() -> None:
    payload = json.load(sys.stdin)
    # Placeholder: echo back an error for each test
    tests = payload.get("tests", [])
    results = [
        {"status": "error", "result": None, "stdout": "", "stderr": "runner not yet implemented"}
        for _ in tests
    ]
    print(json.dumps(results))


if __name__ == "__main__":
    main()

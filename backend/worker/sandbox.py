"""
Worker-side sandbox launcher.

Starts a Docker container with the security flags from SPEC.md section 7,
sends the payload JSON on stdin, and reads the result JSON from stdout.
"""
from __future__ import annotations

import json
import os

import docker

# Image name, configurable via env
_SANDBOX_IMAGE = os.environ.get("SANDBOX_IMAGE", "code-checker-sandbox")

# Container security flags (exact flags from SPEC.md section 7)
_CONTAINER_CREATE_KWARGS: dict = {
    "network_disabled": True,         # --network none
    "mem_limit": "128m",              # --memory 128m
    "nano_cpus": 500_000_000,         # --cpus 0.5
    "pids_limit": 64,                 # --pids-limit 64
    "read_only": True,                # --read-only
    "tmpfs": {"/tmp": "size=16m"},    # --tmpfs /tmp:size=16m
    "user": "1000:1000",              # --user 1000:1000
    "cap_drop": ["ALL"],              # --cap-drop ALL
    "security_opt": ["no-new-privileges"],  # --security-opt no-new-privileges
    "stdin_open": True,               # -i
}


def run_in_sandbox(payload: dict) -> dict:
    """
    Start a Docker container with the flags from SPEC.md section 7,
    send payload as JSON on stdin, read results from stdout.

    Returns the parsed result dict {"results": [...]}.
    Raises RuntimeError on container failure.
    """
    # Compute timeout: sum of test time limits + 5 s
    tests = payload.get("tests", [])
    if tests:
        total_time = sum(float(t.get("time_limit", 2.0)) for t in tests)
    else:
        # Theoretical: single time_limit
        total_time = float(payload.get("time_limit", 2.0))
    timeout_secs = int(total_time + 5)

    payload_bytes = json.dumps(payload).encode("utf-8")

    client = docker.from_env()

    container = client.containers.create(
        image=_SANDBOX_IMAGE,
        **_CONTAINER_CREATE_KWARGS,
    )
    try:
        # Attach to get a socket for stdin
        sock = container.attach_socket(params={"stdin": 1, "stream": 1})
        container.start()

        # Send payload on stdin and close the write end
        raw = sock._sock  # type: ignore[attr-defined]
        raw.sendall(payload_bytes)
        raw.shutdown(1)  # signals EOF to the container

        # Wait for the container to exit
        try:
            wait_result = container.wait(timeout=timeout_secs)
            exit_code = wait_result.get("StatusCode", -1)
        except Exception:
            # Container timed out or was killed — force stop it
            try:
                container.kill()
            except Exception:
                pass
            exit_code = -1

        stdout_bytes = container.logs(stdout=True, stderr=False)
        stderr_bytes = container.logs(stdout=False, stderr=True)

        try:
            sock.close()
        except Exception:
            pass

    except Exception as exc:
        try:
            container.kill()
        except Exception:
            pass
        try:
            container.remove(force=True)
        except Exception:
            pass
        raise RuntimeError(f"Sandbox error: {exc}") from exc
    else:
        try:
            container.remove(force=True)
        except Exception:
            pass

    stdout_text = (stdout_bytes or b"").decode("utf-8", errors="replace").strip()
    stderr_text = (stderr_bytes or b"").decode("utf-8", errors="replace").strip()

    if exit_code != 0:
        raise RuntimeError(
            f"Sandbox container exited with code {exit_code}. "
            f"stderr: {stderr_text[:500]}"
        )

    if not stdout_text:
        raise RuntimeError("Sandbox produced no output.")

    return json.loads(stdout_text)

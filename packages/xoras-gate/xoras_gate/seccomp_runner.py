"""Isolated non-root, read-only, networkless Docker execution binding."""

from __future__ import annotations

import shutil
import subprocess
from typing import Iterable, Sequence

from xoras_gate.ast_guard import DEFAULT_ALLOW_IMPORTS, GateException, screen_payload


def run_in_isolated_container(
    code: str,
    image: str = "python:3.12-slim",
    allow_imports: Iterable[str] = DEFAULT_ALLOW_IMPORTS,
    timeout_s: float = 15.0,
    extra_args: Sequence[str] = (),
) -> subprocess.CompletedProcess[str]:
    """Screen code via AST allowlist, then execute inside a hardened Docker container."""
    screen_payload(code, allow_imports=allow_imports)
    if not shutil.which("docker"):
        raise GateException("docker CLI not found in PATH.")

    cmd = [
        "docker", "run", "--rm",
        "--network", "none",
        "--read-only",
        "--cap-drop", "ALL",
        "--security-opt", "no-new-privileges:true",
        "--tmpfs", "/tmp:rw,noexec,nosuid,size=16m",
        *extra_args,
        image,
        "python3", "-I", "-c", code,
    ]
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_s, check=False)

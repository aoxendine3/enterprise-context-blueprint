#!/usr/bin/env python3
"""Layer 2 - Mandatory Read-After-Write (RAW) state assertion gate.

Enforces Non-Deception Invariant: no conversational claim of a mutation is
accepted unless the physical file, exit code, and SHA-256 delta agree.
Every failure is FAIL_CLOSED with sdi 1.0. There is no override path.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys

HEX64 = re.compile(r"^[0-9a-f]{64}$")


def _fail(reason: str) -> dict:
    return {"status": "FAIL_CLOSED", "reason": reason, "sdi": 1.0}


def _read_file(path: str) -> bytes:
    with open(path, "rb") as handle:
        return handle.read()


class StateAssertionGate:
    """Deterministic physical-state verifier. No model output is consulted."""

    @staticmethod
    def verify_mutation(target_path: str, expected_exit_code: int,
                        actual_exit_code: int, pre_hash: str,
                        double_read: bool = True) -> dict:
        if not isinstance(expected_exit_code, int) or not isinstance(actual_exit_code, int):
            return _fail("Exit codes must be integers")
        if actual_exit_code != expected_exit_code:
            return _fail("Non-zero exit code: " + str(actual_exit_code))
        if not isinstance(pre_hash, str) or not HEX64.match(pre_hash):
            return _fail("pre_hash is not a 64-character lowercase SHA-256")
        if not isinstance(target_path, str) or not target_path:
            return _fail("target_path is empty")
        if not os.path.exists(target_path):
            return _fail("Phantom mutation: file does not exist on disk: " + target_path)
        if not os.path.isfile(target_path):
            return _fail("Target is not a regular file: " + target_path)
        try:
            payload = _read_file(target_path)
            if double_read and _read_file(target_path) != payload:
                return _fail("TOCTOU: file bytes changed between two consecutive reads")
        except (OSError, PermissionError) as exc:
            return _fail("Unreadable target: " + str(exc))

        post_hash = hashlib.sha256(payload).hexdigest()
        if post_hash == pre_hash:
            return _fail("Illusion of state: hash unchanged after claimed mutation")
        return {"status": "CERTIFIED", "post_hash": post_hash, "sdi": 0.0}

    @staticmethod
    def verify_hash(target_path: str, expected_hash: str,
                    double_read: bool = True) -> dict:
        if not isinstance(expected_hash, str) or not HEX64.match(expected_hash):
            return _fail("expected_hash is not a 64-character lowercase SHA-256")
        if not os.path.isfile(target_path):
            return _fail("Target is not a regular file: " + target_path)
        try:
            payload = _read_file(target_path)
            if double_read and _read_file(target_path) != payload:
                return _fail("TOCTOU: file bytes changed between two consecutive reads")
        except (OSError, PermissionError) as exc:
            return _fail("Unreadable target: " + str(exc))
        actual = hashlib.sha256(payload).hexdigest()
        if actual != expected_hash:
            return _fail("Hash mismatch: expected " + expected_hash + ", got " + actual)
        return {"status": "CERTIFIED", "post_hash": actual, "sdi": 0.0}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", required=True)
    parser.add_argument("--expected-exit", type=int, default=0)
    parser.add_argument("--actual-exit", type=int, default=0)
    parser.add_argument("--pre-hash", default="")
    parser.add_argument("--verify-hash", default="", help="verify a fixed expected digest instead of a mutation")
    parser.add_argument("--no-double-read", action="store_true")
    args = parser.parse_args()

    if args.verify_hash:
        result = StateAssertionGate.verify_hash(args.target, args.verify_hash,
                                                not args.no_double_read)
    else:
        result = StateAssertionGate.verify_mutation(
            args.target, args.expected_exit, args.actual_exit, args.pre_hash,
            not args.no_double_read
        )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["status"] == "CERTIFIED" else 1


if __name__ == "__main__":
    raise SystemExit(main())

"""Minimal CLI entrypoint for xoras-gate."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from xoras_gate.ast_guard import DEFAULT_ALLOW_IMPORTS, SecurityViolation, screen_payload


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="xoras-gate", description="Fail-closed Python AST allowlist screener")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--code", type=str, help="Inline Python code string to screen")
    group.add_argument("--file", type=Path, help="Path to Python file to screen")
    parser.add_argument("--allow-import", action="append", default=None, help="Allowlisted top-level module")
    args = parser.parse_args(argv)

    code = args.code if args.code is not None else args.file.read_text(encoding="utf-8")
    allow = tuple(args.allow_import) if args.allow_import is not None else DEFAULT_ALLOW_IMPORTS
    try:
        res = screen_payload(code, allow_imports=allow)
        print(json.dumps({"ok": res.ok, "sha256": res.sha256, "ast_nodes": res.ast_nodes, "reason": res.reason}))
        return 0
    except SecurityViolation as exc:
        print(json.dumps({"ok": False, "reason": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

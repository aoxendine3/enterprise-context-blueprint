"""MCP server: lets other AI tools use Sophia-Labs' checkers.

Speaks the Model Context Protocol over stdio (JSON-RPC, one message per
line), the same pattern as core/ops/mcp/xoras_chat_mcp.py. Every check is
saved to the learner's local progress, with its receipt.

Add to an MCP client (for example Claude Desktop's config):
  {"mcpServers": {"sophia-labs": {"command": "<path>/.venv/bin/python",
                                  "args": ["-m", "sophia_labs.mcp"],
                                  "cwd": "<path to the Sophia-Labs folder>"}}}
"""

from __future__ import annotations

import json
import sys

from . import __version__
from .curriculum import check_exercise, get_exercise, roadmap
from .llm import TOOL_SPECS
from .store import Store

PROTOCOL_VERSION = "2024-11-05"


class SophiaMCP:
    def __init__(self, store: Store | None = None):
        self.store = store or Store()

    def tools(self) -> list[dict]:
        return [{"name": t["name"], "description": t["description"], "inputSchema": t["parameters"]}
                for t in TOOL_SPECS]

    def call(self, name: str, args: dict) -> dict:
        try:
            if name == "roadmap":
                result = roadmap(target=args.get("target", "capstone"),
                                 completed=args.get("completed") or self.store.progress()["completed_modules"])
            elif name == "get_exercise":
                result = get_exercise(str(args.get("module_id", "")), int(args.get("index", 0)))
            elif name == "check_exercise":
                result = check_exercise(str(args.get("module_id", "")), str(args.get("submission", "")),
                                        int(args.get("index", 0)))
                if "module" in result:
                    result = self.store.record(result)
            else:
                return {"isError": True, "content": [{"type": "text", "text": f"unknown tool: {name}"}]}
        except (TypeError, ValueError) as exc:
            return {"isError": True, "content": [{"type": "text", "text": str(exc)}]}
        return {"isError": "error" in result, "content": [{"type": "text", "text": json.dumps(result, default=str)}]}

    def dispatch(self, msg: dict) -> dict | None:
        method, mid = msg.get("method"), msg.get("id")
        if method == "initialize":
            return {"jsonrpc": "2.0", "id": mid, "result": {
                "protocolVersion": PROTOCOL_VERSION, "capabilities": {"tools": {}},
                "serverInfo": {"name": "sophia-labs", "version": __version__}}}
        if method and method.startswith("notifications/"):
            return None
        if method == "tools/list":
            return {"jsonrpc": "2.0", "id": mid, "result": {"tools": self.tools()}}
        if method == "tools/call":
            params = msg.get("params") or {}
            return {"jsonrpc": "2.0", "id": mid,
                    "result": self.call(str(params.get("name", "")), params.get("arguments") or {})}
        if method == "ping":
            return {"jsonrpc": "2.0", "id": mid, "result": {}}
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"unknown method: {method}"}}


def serve(stdin=sys.stdin, stdout=sys.stdout, server: SophiaMCP | None = None) -> None:
    server = server or SophiaMCP()
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None,
                                     "error": {"code": -32700, "message": "parse error"}}) + "\n")
            stdout.flush()
            continue
        out = server.dispatch(msg)
        if out is not None:
            stdout.write(json.dumps(out) + "\n")
            stdout.flush()


if __name__ == "__main__":
    serve()

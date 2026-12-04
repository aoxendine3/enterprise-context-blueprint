"""Model providers and the tool-calling loop.

- ``ollama``: a local model through Ollama's /api/chat (default, offline).
- ``gemini``: Google's hosted API with a key from GEMINI_API_KEY (opt-in).
- ``none``: no model. The teacher answers from the curriculum and the
  checkers only (guided mode). Every check still runs for real.

All providers share one loop: the model may call the tools below; each
tool result goes back to the model; the loop ends with a plain reply or after
``MAX_TOOL_ROUNDS``. Network calls go through ``transport`` so tests can
replace it.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from . import config
from .curriculum import check_exercise, get_exercise, roadmap

MAX_TOOL_ROUNDS = 4
TIMEOUT_SECONDS = 120

TOOL_SPECS = [
    {"name": "roadmap", "description": roadmap.__doc__.split("\n")[0],
     "parameters": {"type": "object", "properties": {
         "target": {"type": "string", "description": "Module id to reach (default capstone)."},
         "completed": {"type": "array", "items": {"type": "string"}, "description": "Module ids already passed."}}}},
    {"name": "get_exercise", "description": get_exercise.__doc__.split("\n")[0],
     "parameters": {"type": "object", "properties": {
         "module_id": {"type": "string"}, "index": {"type": "integer"}}, "required": ["module_id"]}},
    {"name": "check_exercise", "description": check_exercise.__doc__.split("\n")[0],
     "parameters": {"type": "object", "properties": {
         "module_id": {"type": "string"}, "submission": {"type": "string"}, "index": {"type": "integer"}},
         "required": ["module_id", "submission"]}},
]
TOOLS = {"roadmap": roadmap, "get_exercise": get_exercise, "check_exercise": check_exercise}


class ProviderError(Exception):
    """The model could not be reached or returned something unusable."""


def http_json(url: str, payload: dict | None = None, headers: dict | None = None, timeout: int = TIMEOUT_SECONDS) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json", **(headers or {})},
                                 method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - URL comes from settings
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise ProviderError(f"{url} answered HTTP {exc.code}: {exc.read()[:300].decode('utf-8', 'replace')}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"could not reach {url}: {exc}") from exc


def run_tool(name: str, args: dict, on_check=None) -> dict:
    """Runs one tool by name. ``on_check`` sees every check_exercise result (to save progress)."""
    fn = TOOLS.get(name)
    if fn is None:
        return {"error": f"unknown tool {name}"}
    try:
        result = fn(**{k: v for k, v in (args or {}).items() if v is not None})
    except TypeError as exc:
        return {"error": f"bad arguments for {name}: {exc}"}
    if name == "check_exercise" and on_check and "module" in result:
        result = on_check(result)
    return result


# --- Ollama -----------------------------------------------------------------

def ollama_status(settings: dict, transport=http_json) -> dict:
    try:
        tags = transport(settings["ollama_url"].rstrip("/") + "/api/tags", None, timeout=3)
    except ProviderError as exc:
        return {"reachable": False, "detail": str(exc), "models": []}
    models = [m.get("name", "") for m in tags.get("models", [])]
    wanted = settings["ollama_model"]
    has = any(m == wanted or m.split(":")[0] == wanted.split(":")[0] and wanted.endswith(":latest") for m in models)
    return {"reachable": True, "models": models, "has_model": wanted in models or has}


def _ollama_chat(settings, system, messages, transport):
    url = settings["ollama_url"].rstrip("/") + "/api/chat"
    msgs = [{"role": "system", "content": system}] + list(messages)
    tools = [{"type": "function", "function": spec} for spec in TOOL_SPECS]
    calls = []
    for _ in range(MAX_TOOL_ROUNDS):
        out = transport(url, {"model": settings["ollama_model"], "messages": msgs, "tools": tools, "stream": False})
        msg = out.get("message") or {}
        tool_calls = msg.get("tool_calls") or []
        if not tool_calls:
            return msg.get("content", "").strip(), calls
        msgs.append({"role": "assistant", "content": msg.get("content", ""), "tool_calls": tool_calls})
        for tc in tool_calls:
            fn = tc.get("function", {})
            args = fn.get("arguments") or {}
            if isinstance(args, str):
                try:
                    args = json.loads(args)
                except ValueError:
                    args = {}
            yield_call = {"name": fn.get("name"), "args": args}
            calls.append(yield_call)
            result = run_tool(fn.get("name"), args, settings.get("_on_check"))
            yield_call["result"] = result
            msgs.append({"role": "tool", "content": json.dumps(result)[:8000]})
    raise ProviderError(f"the model kept calling tools for {MAX_TOOL_ROUNDS} rounds without answering")


# --- Gemini -----------------------------------------------------------------

def _gemini_chat(settings, system, messages, transport):
    key = config.gemini_key()
    if not key:
        raise ProviderError("Gemini is selected but GEMINI_API_KEY is not set")
    url = (f"https://generativelanguage.googleapis.com/v1beta/models/{settings['gemini_model']}:generateContent")
    contents = [{"role": "model" if m["role"] == "assistant" else "user", "parts": [{"text": m["content"]}]}
                for m in messages if m.get("content")]
    body = {"systemInstruction": {"parts": [{"text": system}]}, "contents": contents,
            "tools": [{"functionDeclarations": TOOL_SPECS}]}
    calls = []
    for _ in range(MAX_TOOL_ROUNDS):
        out = transport(url, body, {"x-goog-api-key": key})
        parts = (((out.get("candidates") or [{}])[0].get("content") or {}).get("parts")) or []
        fcalls = [p["functionCall"] for p in parts if "functionCall" in p]
        if not fcalls:
            return "".join(p.get("text", "") for p in parts).strip(), calls
        body["contents"].append({"role": "model", "parts": parts})
        responses = []
        for fc in fcalls:
            result = run_tool(fc.get("name"), fc.get("args") or {}, settings.get("_on_check"))
            calls.append({"name": fc.get("name"), "args": fc.get("args") or {}, "result": result})
            responses.append({"functionResponse": {"name": fc.get("name"), "response": {"result": result}}})
        body["contents"].append({"role": "user", "parts": responses})
    raise ProviderError(f"the model kept calling tools for {MAX_TOOL_ROUNDS} rounds without answering")


def chat(settings: dict, system: str, messages: list[dict], transport=http_json) -> tuple[str, list[dict]]:
    """Returns (reply text, tool calls made). Raises ProviderError when the model can't answer."""
    provider = settings["provider"]
    if provider == "ollama":
        return _ollama_chat(settings, system, messages, transport)
    if provider == "gemini":
        return _gemini_chat(settings, system, messages, transport)
    raise ProviderError("no model selected")

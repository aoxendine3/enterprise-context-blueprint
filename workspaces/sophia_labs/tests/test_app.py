"""Tests for the local app: settings, store, teachers, model loop, web server, voice, MCP, launchers.

No real model is called: a scripted stand-in Ollama (tests/fake_ollama.py)
serves real HTTP, so the app's actual tool loop runs end to end.
"""

import io
import json
import subprocess
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_ollama import FakeOllama  # noqa: E402

from sophia_labs import app as app_mod  # noqa: E402
from sophia_labs import config, llm, mcp, speech, tutors  # noqa: E402
from sophia_labs.claims import check_claims  # noqa: E402
from sophia_labs.curriculum import MODULES  # noqa: E402
from sophia_labs.situation import compose_instruction, read_situation  # noqa: E402
from sophia_labs.store import Store  # noqa: E402

CLAMP_OK = "def clamp(x, lo, hi):\n    return max(lo, min(x, hi))\n"
CLAMP_BAD = "def clamp(x, lo, hi):\n    return x\n"


@pytest.fixture(autouse=True)
def isolated_data(tmp_path, monkeypatch):
    monkeypatch.setenv("SOPHIA_DATA", str(tmp_path / "data"))
    for var in list(config.ENV.values()) + ["GEMINI_API_KEY", "GOOGLE_API_KEY"]:
        monkeypatch.delenv(var, raising=False)
    yield


# --- settings ---------------------------------------------------------------

def test_settings_defaults_save_and_env_override(monkeypatch):
    s = config.load()
    assert s["provider"] == "ollama" and s["voice"] == "af_heart" and s["host"] == "127.0.0.1"
    s = config.save({"provider": "none", "voice": "am_michael", "host": "0.0.0.0"})
    assert s["provider"] == "none" and s["voice"] == "am_michael" and s["host"] == "127.0.0.1", "host is not editable"
    monkeypatch.setenv("SOPHIA_PROVIDER", "gemini")
    assert config.load()["provider"] == "gemini"
    with pytest.raises(ValueError):
        config.save({"provider": "cloud-of-mystery"})


def test_damaged_settings_file_falls_back_to_defaults():
    (config.data_dir() / "settings.json").write_text("{not json", encoding="utf-8")
    assert config.load()["provider"] == "ollama"


# --- store ------------------------------------------------------------------

def test_store_records_progress_and_fail_streak():
    from sophia_labs.curriculum import check_exercise

    st = Store()
    for _ in range(3):
        out = st.record(check_exercise("python_foundations", CLAMP_BAD))
    assert out["streak"] == 3 and out["passed"] is False
    out = st.record(check_exercise("python_foundations", CLAMP_OK))
    assert out["streak"] == 0
    prog = st.progress()
    assert prog["exercises"]["python_foundations"][0]["passed"] is True
    assert "python_foundations" in prog["completed_modules"]
    assert len(st.history()) == 4


# --- situational awareness --------------------------------------------------

@pytest.mark.parametrize("message,history,last,audience,moment", [
    ("hello", [], None, "beginner", "first_contact"),
    ("I'm new to coding, what is a function?", [{"role": "user", "content": "hi"}], None, "beginner", "question"),
    ("why is small-step semantics leftmost?", [{"role": "user", "content": "hi"}], None, "practitioner", "depth"),
    ("ugh I don't get it", [{"role": "user", "content": "x"}], None, "beginner", "frustrated"),
    ("ok", [{"role": "user", "content": "x"}], {"passed": False, "streak": 3}, "beginner", "frustrated"),
    ("ok", [{"role": "user", "content": "x"}], {"passed": False, "streak": 0}, "beginner", "just_failed"),
    ("ok", [{"role": "user", "content": "x"}], {"passed": True}, "beginner", "just_passed"),
    ("status: what did you build?", [], None, "operator", "first_contact"),
])
def test_situation_reading(message, history, last, audience, moment):
    s = read_situation(message, history, last)
    assert (s["audience"], s["moment"]) == (audience, moment)
    assert s["signals"]
    text = compose_instruction("ROLE", s)
    assert text.startswith("How you speak") and "ROLE" in text


# --- teachers ---------------------------------------------------------------

def test_router_picks_teacher_by_topic_then_module():
    assert tutors.route("what should I learn next? give me a roadmap") == "curriculum_architect"
    assert tutors.route("is this code secure against path traversal?") == "sep_idea"
    assert tutors.route("explain inflation and the Phillips curve") == "empirical_social_sciences"
    assert tutors.route("hmm", current_module="discrete_logic") == "humanities_hermeneutics"
    assert tutors.route("hmm") == tutors.DEFAULT_TEACHER


def test_teacher_instructions_meet_the_clarity_standard():
    for tid, t in tutors.TEACHERS.items():
        assert not check_claims(t["role"]), tid
    assert not check_claims(tutors.TOOL_RULE)


def test_curriculum_prompts_and_readme_meet_the_clarity_standard():
    texts = [ex["prompt"] + " " + (ex.get("hint") or "") for m in MODULES.values() for ex in m["exercises"]]
    texts += [m["goal"] for m in MODULES.values()]
    texts.append((ROOT / "README.md").read_text(encoding="utf-8"))
    findings = [f for t in texts for f in check_claims(t)]
    assert not findings, findings


def test_claims_checker_copy_matches_the_collective_guard():
    canonical = ROOT.parents[1] / "core" / "ops" / "scripts" / "claims_guard.py"
    if not canonical.is_file():
        pytest.skip("outside the full repository")
    assert canonical.read_bytes() == (ROOT / "sophia_labs" / "claims.py").read_bytes()


def test_guided_mode_checks_hints_and_roadmap():
    s = {**config.load(), "provider": "none"}
    out = tutors.respond(s, CLAMP_OK, module="python_foundations", index=0)
    assert out["mode"] == "guided" and out["reply"].startswith("Passed") and out["tool_calls"]
    out = tutors.respond(s, CLAMP_BAD, module="python_foundations", index=0)
    assert out["reply"].startswith("Not yet") and "Hint" in out["reply"]
    assert "Hint for" in tutors.respond(s, "hint please", module="discrete_logic")["reply"]
    assert "Ready to start" in tutors.respond(s, "what's next on my roadmap")["reply"]
    assert "Guided mode" in tutors.respond(s, "tell me a story")["reply"]


def test_teacher_runs_real_check_through_ollama_tool_loop():
    fake = FakeOllama()
    try:
        s = {**config.load(), "ollama_url": fake.url}
        seen = []
        out = tutors.respond(s, CLAMP_OK, module="python_foundations", index=0,
                             on_check=lambda r: seen.append(r) or r)
        assert out["mode"] == "ollama"
        assert seen and seen[0]["passed"] is True, "the check must really run"
        receipt = seen[0]["source_sha256"][:12]
        assert receipt in out["reply"], "reply must carry the receipt the checker produced"
        system = fake.requests[0]["messages"][0]["content"]
        assert system.startswith("How you speak") and "This turn:" in system
    finally:
        fake.close()


def test_overstated_reply_gets_one_rewrite_then_is_flagged():
    fake = FakeOllama(reply_text="This is bulletproof and 100% correct.")
    try:
        out = tutors.respond({**config.load(), "ollama_url": fake.url}, "explain loops")
        assert len(fake.requests) == 2, "one rewrite request"
        assert "Rewrite your last reply" in fake.requests[1]["messages"][-1]["content"]
        assert {f["phrase"] for f in out["flags"]} >= {"bulletproof"}
    finally:
        fake.close()


def test_unreachable_model_falls_back_to_guided_mode():
    out = tutors.respond({**config.load(), "ollama_url": "http://127.0.0.1:9"}, "hint", module="discrete_logic")
    assert out["mode"] == "guided" and "unavailable" in out["notice"]


# --- model providers --------------------------------------------------------

def test_gemini_tool_loop_with_scripted_transport(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    calls = []

    def transport(url, body, headers=None, timeout=None):
        calls.append((url, body, headers))
        if len(calls) == 1:
            return {"candidates": [{"content": {"parts": [{"functionCall": {
                "name": "get_exercise", "args": {"module_id": "discrete_logic"}}}]}}]}
        return {"candidates": [{"content": {"parts": [{"text": "Here is the exercise."}]}}]}

    reply, tool_calls = llm.chat({**config.load(), "provider": "gemini"}, "sys",
                                 [{"role": "user", "content": "show me"}], transport)
    assert reply == "Here is the exercise." and tool_calls[0]["result"]["module"] == "discrete_logic"
    assert calls[0][2]["x-goog-api-key"] == "test-key" and "generativelanguage" in calls[0][0]


def test_gemini_without_key_and_endless_tool_calls_are_errors(monkeypatch):
    with pytest.raises(llm.ProviderError, match="GEMINI_API_KEY"):
        llm.chat({**config.load(), "provider": "gemini"}, "s", [{"role": "user", "content": "x"}])
    loop = lambda url, body, headers=None, timeout=None: {"message": {"tool_calls": [  # noqa: E731
        {"function": {"name": "roadmap", "arguments": "{}"}}]}}
    with pytest.raises(llm.ProviderError, match="rounds"):
        llm.chat(config.load(), "s", [{"role": "user", "content": "x"}], loop)
    assert llm.run_tool("nope", {})["error"].startswith("unknown")
    assert "bad arguments" in llm.run_tool("get_exercise", {"wrong": 1})["error"]


def test_ollama_status_reports_models():
    fake = FakeOllama()
    try:
        st = llm.ollama_status({**config.load(), "ollama_url": fake.url})
        assert st["reachable"] and st["has_model"]
    finally:
        fake.close()
    assert llm.ollama_status({**config.load(), "ollama_url": "http://127.0.0.1:9"})["reachable"] is False


# --- web server -------------------------------------------------------------

class Running:
    def __init__(self, lan=False, transport=llm.http_json):
        self.app = app_mod.App(store=Store(), lan=lan, port=0, transport=transport)
        self.server = app_mod.serve("127.0.0.1", 0, self.app)
        self.port = self.server.server_address[1]
        self.app.port = self.port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.token = ""

    def req(self, path, body=None, host=None, raw=False):
        data = None if body is None else json.dumps(body).encode()
        r = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                   headers={"Content-Type": "application/json", "X-Sophia-Token": self.token,
                                            **({"Host": host} if host else {})})
        try:
            with urllib.request.urlopen(r, timeout=30) as resp:
                payload = resp.read()
                return resp.status, payload if raw else json.loads(payload)
        except urllib.error.HTTPError as exc:
            payload = exc.read()
            return exc.code, payload if raw else json.loads(payload or b"{}")

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def server():
    srv = Running()
    yield srv
    srv.close()


def test_server_end_to_end(server):
    code, st = server.req("/api/status")
    assert code == 200 and st["teachers"] and st["settings"]["voice"] == "af_heart"
    code, cur = server.req("/api/curriculum")
    assert code == 200 and len(cur["modules"]) == len(MODULES)
    code, ex = server.req("/api/exercise?module=operational_semantics&index=3")
    assert code == 200 and ex["count"] == 12 and "tests" not in ex
    code, res = server.req("/api/check", {"module": "python_foundations", "index": 0, "submission": CLAMP_OK})
    assert code == 200 and res["passed"] is True and res["streak"] == 0
    code, prog = server.req("/api/progress")
    assert "python_foundations" in prog["completed_modules"] and prog["history"]
    code, out = server.req("/api/settings", {"provider": "none"})
    assert out["settings"]["provider"] == "none"
    code, chat = server.req("/api/chat", {"message": CLAMP_BAD, "module": "python_foundations", "index": 0})
    assert code == 200 and chat["mode"] == "guided" and chat["reply"].startswith("Not yet")


def test_server_rejects_bad_input(server):
    assert server.req("/api/check", {"module": "nope", "submission": ""})[0] == 400
    assert server.req("/api/exercise?module=nope")[0] == 400
    assert server.req("/api/chat", {"message": "  "})[0] == 400
    assert server.req("/api/nothing")[0] == 404
    assert server.req("/api/settings", {"provider": "bogus"})[0] == 400
    assert server.req("/api/tts", {"text": ""})[0] == 400
    assert server.req("/api/tts", {"text": "hello"})[0] == 404, "no Kokoro in tests: browser voice fallback"


def test_server_blocks_dns_rebinding_and_path_traversal(server):
    assert server.req("/api/status", host="evil.example")[0] == 403
    assert server.req("/api/status", host="localhost.evil.com:1")[0] == 403
    assert server.req("/api/status", host=f"localhost:{server.port + 1}")[0] == 200, "remapped ports are fine"
    assert server.req("/../sophia_labs/app.py", raw=True)[0] == 404
    code, html = server.req("/", raw=True)
    assert code == 200 and b"Sophia-Labs" in html


def test_static_files_served_with_safe_headers(server):
    for path in ("/app.js", "/app.css", "/icon.svg", "/manifest.webmanifest"):
        assert server.req(path, raw=True)[0] == 200, path
    r = urllib.request.urlopen(f"http://127.0.0.1:{server.port}/")
    assert "default-src 'self'" in r.headers["Content-Security-Policy"]


def test_lan_mode_requires_pairing_and_locks_after_repeated_wrong_codes():
    srv = Running(lan=True)
    try:
        assert srv.req("/api/status")[0] == 401
        wrong = "000000" if srv.app.pin != "000000" else "111111"
        for _ in range(app_mod.App.PAIR_MAX_FAILS):
            assert srv.req("/api/pair", {"pin": wrong})[0] == 403
        assert srv.req("/api/pair", {"pin": srv.app.pin})[0] == 429, "locked even for the right code"
        srv.app.pair_locked_until = 0
        code, out = srv.req("/api/pair", {"pin": srv.app.pin})
        assert code == 200
        srv.token = out["token"]
        assert srv.req("/api/status", host="192.168.1.50:8765")[0] == 200
    finally:
        srv.close()


def test_ollama_pull_and_voice_setup_endpoints(server, monkeypatch):
    fake = FakeOllama()
    try:
        config.save({"ollama_url": fake.url})
        code, out = server.req("/api/ollama/pull", {})
        assert code == 202
        for _ in range(50):
            if app_mod._pull["state"] == "done":
                break
            threading.Event().wait(0.05)
        assert app_mod._pull["state"] == "done"
        assert any("model" in r and "messages" not in r for r in fake.requests)
    finally:
        fake.close()
    monkeypatch.setattr(speech, "kokoro_installed", lambda: False)
    assert server.req("/api/voice/setup", {})[0] == 409


def test_lan_address_and_main_port_conflict(capsys):
    assert app_mod.lan_address() is None or app_mod.lan_address().count(".") == 3
    busy = app_mod.serve("127.0.0.1", 0, app_mod.App(store=Store()))
    try:
        assert app_mod.main(["--no-browser", "--port", str(busy.server_address[1])]) == 1
        assert "already running" in capsys.readouterr().err
    finally:
        busy.server_close()


# --- voice ------------------------------------------------------------------

class _Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_voice_download_keeps_only_files_with_the_expected_hash(monkeypatch):
    payload = b"model-bytes"
    import hashlib

    monkeypatch.setattr(speech, "MODEL_FILES", {"a.onnx": hashlib.sha256(payload).hexdigest(), "b.bin": "0" * 64})
    out = speech.download_models(opener=lambda url, timeout=None: _Resp(payload))
    assert (speech.model_dir() / "a.onnx").read_bytes() == payload
    assert not (speech.model_dir() / "b.bin").exists(), "a file with the wrong hash is deleted"
    assert out["download"]["state"] == "failed" and "SHA-256" in out["download"]["detail"]


def test_speech_without_kokoro_falls_back(monkeypatch):
    monkeypatch.setattr(speech, "kokoro_installed", lambda: False)
    st = speech.status()
    assert st["kokoro_ready"] is False and st["fallback"] == "browser voice" and "af_heart" in st["voices"]
    with pytest.raises(RuntimeError):
        speech.synthesize("hi")


# --- MCP --------------------------------------------------------------------

def test_mcp_server_lists_and_runs_tools():
    srv = mcp.SophiaMCP(store=Store())
    assert srv.dispatch({"id": 1, "method": "initialize"})["result"]["serverInfo"]["name"] == "sophia-labs"
    assert srv.dispatch({"method": "notifications/initialized"}) is None
    names = {t["name"] for t in srv.dispatch({"id": 2, "method": "tools/list"})["result"]["tools"]}
    assert names == {"roadmap", "get_exercise", "check_exercise"}
    res = srv.dispatch({"id": 3, "method": "tools/call", "params": {"name": "check_exercise", "arguments": {
        "module_id": "python_foundations", "submission": CLAMP_OK}}})["result"]
    assert res["isError"] is False and json.loads(res["content"][0]["text"])["passed"] is True
    assert srv.store.progress()["completed_modules"] == ["python_foundations"]
    assert srv.dispatch({"id": 4, "method": "tools/call", "params": {"name": "nope"}})["result"]["isError"]
    assert srv.dispatch({"id": 5, "method": "bogus"})["error"]["code"] == -32601
    assert srv.dispatch({"id": 6, "method": "ping"})["result"] == {}
    rm = srv.dispatch({"id": 7, "method": "tools/call", "params": {"name": "roadmap", "arguments": {}}})["result"]
    assert "python_foundations" not in json.loads(rm["content"][0]["text"])["order"]


def test_mcp_stdio_loop():
    out = io.StringIO()
    mcp.serve(io.StringIO('{"jsonrpc":"2.0","id":1,"method":"ping"}\n\nnot json\n'), out, mcp.SophiaMCP(Store()))
    lines = [json.loads(x) for x in out.getvalue().splitlines()]
    assert lines[0]["result"] == {} and lines[1]["error"]["code"] == -32700


# --- launchers --------------------------------------------------------------

def test_launchers_are_well_formed():
    assert subprocess.run(["bash", "-n", str(ROOT / "start.sh")]).returncode == 0
    for cmd in ROOT.glob("*.command"):
        assert subprocess.run(["bash", "-n", str(cmd)]).returncode == 0, cmd.name
        assert "start.sh" in cmd.read_text()
    for bat in ROOT.glob("*.bat"):
        raw = bat.read_bytes()
        assert b"\r\n" in raw and raw.count(b"\n") == raw.count(b"\r\n"), f"{bat.name} needs CRLF line endings"
    main_bat = (ROOT / "Start-Sophia-Labs.bat").read_text()
    assert "python.org/downloads/windows" in main_bat and "-m sophia_labs" in main_bat

"""A stand-in Ollama server for tests: real HTTP, scripted model.

It lists one model, and for /api/chat it first asks for the check_exercise
tool (when the user pasted code), then answers using the tool result it got
back. This exercises the app's real tool loop without a real model.
"""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOllama:
    def __init__(self, model="qwen2.5:3b", reply_text=None):
        self.model = model
        self.reply_text = reply_text
        self.requests = []
        handler = self._handler()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()

    def _handler(self):
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def _json(self, obj):
                body = json.dumps(obj).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self._json({"models": [{"name": fake.model}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.requests.append(body)
                if self.path == "/api/pull":
                    return self._json({"status": "success"})
                msgs = body["messages"]
                tool_msgs = [m for m in msgs if m["role"] == "tool"]
                user = [m for m in msgs if m["role"] == "user"][-1]["content"]
                if tool_msgs:
                    result = json.loads(tool_msgs[-1]["content"])
                    verdict = "passed" if result.get("passed") else "did not pass"
                    text = fake.reply_text or (f"Your answer {verdict} the check "
                                               f"(receipt {result.get('source_sha256', '')[:12]}).")
                    return self._json({"message": {"role": "assistant", "content": text}})
                if "def " in user:
                    system = msgs[0]["content"]
                    module = system.split("module ")[1].split(",")[0]
                    index = int(system.split("index ")[1].split(".")[0])
                    return self._json({"message": {"role": "assistant", "content": "", "tool_calls": [
                        {"function": {"name": "check_exercise",
                                      "arguments": {"module_id": module, "submission": user, "index": index}}}]}})
                return self._json({"message": {"role": "assistant",
                                               "content": fake.reply_text or "Start with the smallest case."}})

        return H

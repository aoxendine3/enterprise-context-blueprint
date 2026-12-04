# Sophia-Labs

A tutor for learning to build AI systems that can be checked. You get lessons, exercises and teachers to talk to. Every answer you submit is run or proved by a real checker, and the result shows the SHA-256 fingerprint of exactly what was checked.

It runs on your own computer. Your progress stays in a folder on your computer. Nothing is sent anywhere unless you turn on the optional Gemini provider.

## Start it

You need **Python 3.10 or newer**. Get it free from python.org. On Windows, tick "Add python.exe to PATH" when you install it.

| Device | What to do |
|---|---|
| **Windows** | Double-click `Start-Sophia-Labs.bat`. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**. That warning appears because the file is not signed. |
| **Mac** | Double-click `Start-Sophia-Labs.command`. If macOS says it can't be opened, right-click the file, choose **Open**, then **Open** again. You only need to do this once. |
| **Linux** | Run `./start.sh` in a terminal. |
| **Phone or tablet** | On your computer, start the "(phones and tablets)" version of the launcher. It prints an address like `http://192.168.1.20:8765` and a 6-digit code. Open that address on the phone, on the same Wi-Fi, and type the code. |

The first start takes a few minutes. It makes a private Python environment in `.venv` and installs the Z3 prover and the offline voice. Later starts take a few seconds. Your browser opens to `http://127.0.0.1:8765`.

To add it to a phone's home screen, open the page in the browser and choose **Add to Home Screen**.

## Using it

- **Path** (left): the nine modules in prerequisite order. A module is marked *ready* once you pass the ones it builds on, and *done* once you pass it. You can open any module at any time.
- **Learn** (middle): the current exercise. Write your answer and press **Check** (or Ctrl+Enter). You see pass or fail, the test output, and the receipt.
- **Chat** (right): six teachers. Each question goes to the teacher whose subject matches it. You can also pick one yourself. Paste an answer in chat and the teacher runs the same checker before replying.
- **Voice**: the speaker button reads replies aloud. It uses the offline Kokoro voice (af_heart by default) when installed, and your browser's voice otherwise. The microphone button uses your browser's speech recognition. In Chrome and Edge that sends audio to the browser maker's servers, and the app asks you before it turns on.

## Teachers and models

The teachers need a language model to hold a conversation. There are three choices, set in **Settings**:

1. **Ollama (default, runs locally).** Install Ollama from ollama.com, then press **Download model** in Settings. The default model is `qwen2.5:3b`, about 2 GB. Any Ollama model that supports tool calls works.
2. **Gemini (optional, cloud).** Set the environment variable `GEMINI_API_KEY` before starting. Your messages then go to Google. The key is read from the environment only and never saved to disk.
3. **None (guided mode).** No model. The checkers, hints and roadmap still work, and chat answers with fixed guidance.

If the model is unreachable, chat switches to guided mode and tells you so.

Teacher replies are checked against a clarity standard (`sophia_labs/situation.py`). A reply with hype words, or with an absolute claim that has no source, is sent back for one rewrite. Anything left is shown to you as a note under the reply.

## The course: CS2030

| # | Module | What you build | How it is checked |
|---|---|---|---|
| 1 | Python foundations | Small functions | Run against tests |
| 2 | Discrete math and logic | Boolean formulas in SMT-LIB | Z3 checks yours matches the reference |
| 3 | Operational semantics | 12 steps, from one reduction rule to a `while` loop with fuel | Run against tests, including wrong-order and no-fuel cases |
| 4 | Denotational semantics | A `meaning` function built from sub-expressions | Run against tests |
| 5 | Axiomatic semantics | A weakest precondition | Z3 checks it is equivalent to the right one |
| 6 | LLM agents and tools | A tool with a docstring and a structured result | Run against tests |
| 7 | Tools that prove | A reporter that refuses results without a receipt | Run against tests |
| 8 | Sandboxing and security | A path check that blocks `..` escapes | Run against tests |
| 9 | Capstone | An agent of your own | Graded by a person |

A proof passes only when Z3 returns `unsat` for the negation of the claim. A formula like `false` does not count as a proof.

## Run it in a container (Docker)

The container is the safest way to run code you didn't write. It runs as a non-root user with a read-only file system, no added privileges, and caps on memory and processes.

```bash
docker compose up --build
```

Open `http://127.0.0.1:8765`. The compose file also starts Ollama in a second container. Pull the model once from Settings, or with:

```bash
docker compose exec ollama ollama pull qwen2.5:3b
```

To build without the offline voice, which saves about 300 MB:

```bash
docker compose build --build-arg WITH_VOICE=0
```

## Use the checkers from other AI tools (MCP)

Sophia-Labs includes a Model Context Protocol server. Any MCP client can then call `roadmap`, `get_exercise` and `check_exercise`, and the checks are saved to your progress. Add this to your client's config, with your own paths:

```json
{"mcpServers": {"sophia-labs": {
  "command": "/path/to/Sophia-Labs/.venv/bin/python",
  "args": ["-m", "sophia_labs.mcp"],
  "cwd": "/path/to/Sophia-Labs"}}}
```

On Windows the command is `.venv\Scripts\python.exe`.

## Settings and data

| What | Where |
|---|---|
| Progress (SQLite) and settings | `~/.sophia_labs/`, or the folder named in `SOPHIA_DATA` |
| Voice model files | `~/.sophia_labs/voice/`, downloaded once and checked against a SHA-256 hash |
| Port | `--port 9000`, or `SOPHIA_PORT` |

To start over, delete the `~/.sophia_labs` folder.

## Limits, stated plainly

- **The code runner is not a security sandbox.** On Linux and macOS it limits CPU time (5 s), memory (256 MB), file size and process count. On Windows it limits wall-clock time only. It does not block the network or file reads. For code you don't trust, use the Docker container.
- **Phone mode is for your home network.** The pairing code and token stop casual access, but traffic is plain HTTP. Don't use it on public Wi-Fi.
- **Tested on Linux and in Docker.** The Windows and Mac launchers have been checked for syntax and line endings only. They have not yet been run on a real Windows PC or Mac.
- **Small local models make more mistakes.** The checkers decide pass or fail, not the model. A teacher's explanation can still be wrong. The receipt in the reply shows which check it is based on.
- **The capstone is graded by a person.**
- **Planned, not built:** signed learner transcripts that a third party can verify.

## For developers

```bash
pip install -r requirements-dev.txt
PYTHONPATH=. pytest --cov=sophia_labs tests
```

The tests use a stand-in Ollama server (`tests/fake_ollama.py`), so no real model is called. `cloud_adk/` holds the original Agent Studio export, a 21-agent Google ADK tree, wired to the same checkers. It needs Vertex AI access and is not used by the local app.

# Sophia-Labs

A tutor for learning to build AI systems you can verify. It's your Sophia-Labs agent team (exported from Agent Studio), plus the tools and curriculum that let it **check** work instead of describing checks it never ran.

## What's here

| File | What it is |
|---|---|
| `sophia_labs/agent.py` | Your agent tree as exported: a supervisor, 6 specialists, a Search and a URL helper each. Three additions: the curriculum architect gets `roadmap` and `get_exercise`; the assessment agent gets `check_exercise`, `run_python_sandboxed` and `prove_smt2`, and is told to report only verdicts those tools return. |
| `sophia_labs/curriculum.py` | **CS2030**, the path from the "CS2030 AI Architecture" brief: Python and logic → operational → denotational → axiomatic semantics → agents and tools → tools that prove → sandboxing → a capstone. Each exercise has an automatic checker. |
| `sophia_labs/tools.py` | The code runner (CPU, memory, file-size and process limits) and the Z3 prover. Every result carries the SHA-256 of exactly what was checked. |
| `tests/` | 31 tests: each exercise accepts a correct answer and rejects wrong ones, including `false` passed off as a proof; the runner stops infinite loops and memory bombs; the agent tree loads with its tools. No model is called. |

## Run it

```bash
pip install -r requirements.txt
PYTHONPATH=. pytest --cov=sophia_labs tests
```

Talk to the agent (needs Google Cloud access to Vertex AI, because the model is pinned to the `global` location):

```bash
export GOOGLE_GENAI_USE_VERTEXAI=TRUE GOOGLE_CLOUD_PROJECT=<your-project>
gcloud auth application-default login
adk web .
```

Then ask: *"Give me my CS2030 roadmap"*, *"Give me the operational semantics exercise"*, then paste your answer to be checked.

## Limits, stated plainly

- **The code runner is not a security sandbox.** It limits CPU, memory, file size and processes, but it does not block the network or file reads. Run untrusted code only in a container or VM.
- **The model name `gemini-3.8-flash` comes from your export** and hasn't been verified here; we had no Google Cloud access.
- **Instructions the code doesn't back:** the prompts mention syncing a competency vector "asynchronously under 500ms" and summarizing handoffs. No code does either yet. The model will try in words; nothing enforces it.
- **The capstone is graded by a person.**

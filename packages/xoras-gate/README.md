# xoras-gate

Fail-closed **AST Node Allowlist** and **Isolated Container Runner** for autonomous coding agents. Zero runtime dependencies (Python standard library only).

## Verify in 10 Seconds

```bash
pip install -e ".[dev]"
pytest -v
```

## Quickstart

```python
from xoras_gate import screen_payload, SecurityViolation

try:
    screen_payload("import math\nresult = math.floor(42.7)", allow_imports=("math", "json"))
except SecurityViolation as exc:
    print(f"Blocked fail-closed: {exc}")
```

## CLI

```bash
xoras-gate --code 'f = eval; f("1")'
```

## What It Blocks
- Direct & aliased builtins (`eval`, `exec`, `__import__`, `compile`, `open`, `getattr`, `globals`, `locals`, etc.)
- Unallowlisted imports (`os`, `subprocess`, `importlib`, `ctypes`, `pickle`, `sys`, `socket`, `builtins`, etc.)
- Dunder attribute & name traversal (`__class__`, `__base__`, `__subclasses__`, `__dict__`, `__globals__`, `__code__`)
- Format-string & f-string escapes (`f"{(1).__class__}"`, `"{0.__class__}".format(1)`, `format_map`, `bytes.fromhex`)
- AST complexity & payload DoS (`> 64KB` or `> 1024` AST nodes) and disallowed syntax (`lambda`, comprehensions, walrus `:=`, `try/except`)

## License
Apache-2.0 (Open-Core public boundary).

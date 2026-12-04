"""Settings: where data lives and which model and voice to use.

Read in this order (later wins): built-in defaults, ``settings.json`` in the
data folder, then environment variables. The app's Settings panel writes
``settings.json``.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

DEFAULTS = {
    # "ollama" (local, default), "gemini" (hosted, needs a key, opt-in), or "none" (guided mode)
    "provider": "ollama",
    "ollama_url": "http://127.0.0.1:11434",
    "ollama_model": "qwen2.5:3b",
    "gemini_model": "gemini-2.5-flash",
    # Kokoro voice for spoken replies; the browser's own voice is the fallback
    "voice": "af_heart",
    "voice_engine": "auto",  # auto: Kokoro if set up, else the browser
    "host": "127.0.0.1",
    "port": 8765,
}

ENV = {
    "provider": "SOPHIA_PROVIDER", "ollama_url": "OLLAMA_URL", "ollama_model": "SOPHIA_OLLAMA_MODEL",
    "gemini_model": "SOPHIA_GEMINI_MODEL", "voice": "SOPHIA_VOICE", "voice_engine": "SOPHIA_VOICE_ENGINE",
    "host": "SOPHIA_HOST", "port": "SOPHIA_PORT",
}

EDITABLE = {"provider", "ollama_url", "ollama_model", "gemini_model", "voice", "voice_engine"}
PROVIDERS = {"ollama", "gemini", "none"}


def data_dir() -> Path:
    """The folder for progress, settings and voice models (created if missing)."""
    path = Path(os.environ.get("SOPHIA_DATA") or Path.home() / ".sophia_labs")
    path.mkdir(parents=True, exist_ok=True)
    return path


def load() -> dict:
    settings = dict(DEFAULTS)
    file = data_dir() / "settings.json"
    if file.is_file():
        try:
            saved = json.loads(file.read_text(encoding="utf-8"))
            settings.update({k: v for k, v in saved.items() if k in EDITABLE})
        except (ValueError, OSError):
            pass  # a damaged settings file falls back to defaults
    for key, var in ENV.items():
        if os.environ.get(var):
            settings[key] = os.environ[var]
    settings["port"] = int(settings["port"])
    if settings["provider"] not in PROVIDERS:
        settings["provider"] = "none"
    return settings


def save(changes: dict) -> dict:
    """Saves the editable settings that changed; returns the full settings."""
    file = data_dir() / "settings.json"
    current = {}
    if file.is_file():
        try:
            current = json.loads(file.read_text(encoding="utf-8"))
        except ValueError:
            current = {}
    for key, value in changes.items():
        if key not in EDITABLE:
            continue
        if key == "provider" and value not in PROVIDERS:
            raise ValueError(f"provider must be one of {sorted(PROVIDERS)}")
        current[key] = str(value).strip()
    file.write_text(json.dumps(current, indent=2), encoding="utf-8")
    return load()


def gemini_key() -> str:
    """The Gemini key comes only from the environment; it is never written to disk by us."""
    return os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY") or ""

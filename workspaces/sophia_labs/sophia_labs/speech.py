"""Spoken replies with Kokoro (local, default voice af_heart).

Optional: needs ``pip install kokoro-onnx soundfile`` and two model files
(about 120 MB) downloaded once into the data folder. Until then the app
speaks with the browser's built-in voice, which works everywhere.
"""

from __future__ import annotations

import hashlib
import io
import threading
import urllib.request

from . import config

RELEASE = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
# SHA-256 of the files we tested with (downloaded 2026-12-04).
MODEL_FILES = {
    "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}
VOICES = ["af_heart", "af_bella", "af_nicole", "am_michael", "am_adam", "bf_emma", "bm_george"]
MAX_CHARS = 2000

_engine = None
_engine_lock = threading.Lock()
_download = {"state": "idle", "detail": "", "done_bytes": 0}


def model_dir():
    path = config.data_dir() / "models"
    path.mkdir(parents=True, exist_ok=True)
    return path


def kokoro_installed() -> bool:
    try:
        import kokoro_onnx  # noqa: F401
        import soundfile  # noqa: F401
    except ImportError:
        return False
    return True


def models_present() -> bool:
    return all((model_dir() / name).is_file() for name in MODEL_FILES)


def status() -> dict:
    ready = kokoro_installed() and models_present()
    return {"kokoro_ready": ready, "package_installed": kokoro_installed(), "models_present": models_present(),
            "download": dict(_download), "voices": VOICES,
            "fallback": None if ready else "browser voice"}


def _fetch(name: str, want: str, opener=urllib.request.urlopen) -> None:
    target = model_dir() / name
    partial = target.with_suffix(target.suffix + ".part")
    digest = hashlib.sha256()
    with opener(RELEASE + name, timeout=60) as resp, open(partial, "wb") as out:  # noqa: S310 - fixed URL
        while chunk := resp.read(1 << 20):
            digest.update(chunk)
            out.write(chunk)
            _download["done_bytes"] += len(chunk)
    if digest.hexdigest() != want:
        partial.unlink(missing_ok=True)
        raise ValueError(f"{name} did not match its expected SHA-256; deleted")
    partial.replace(target)


def download_models(opener=urllib.request.urlopen) -> dict:
    """Downloads the voice models (blocking). Checks each file's SHA-256 before keeping it."""
    _download.update(state="downloading", detail="", done_bytes=0)
    try:
        for name, want in MODEL_FILES.items():
            if not (model_dir() / name).is_file():
                _fetch(name, want, opener)
        _download.update(state="done", detail="voice models ready")
    except Exception as exc:  # noqa: BLE001 - reported to the UI
        _download.update(state="failed", detail=str(exc))
    return status()


def start_download() -> dict:
    if _download["state"] != "downloading":
        threading.Thread(target=download_models, daemon=True).start()
    return status()


def synthesize(text: str, voice: str = "af_heart") -> bytes:
    """Returns WAV bytes. Raises RuntimeError if Kokoro isn't set up."""
    global _engine
    if not (kokoro_installed() and models_present()):
        raise RuntimeError("Kokoro is not set up; use the browser voice")
    from kokoro_onnx import Kokoro
    import soundfile as sf

    with _engine_lock:
        if _engine is None:
            _engine = Kokoro(str(model_dir() / "kokoro-v1.0.int8.onnx"), str(model_dir() / "voices-v1.0.bin"))
        samples, rate = _engine.create(text[:MAX_CHARS], voice=voice if voice in VOICES else "af_heart",
                                       speed=1.0, lang="en-gb" if voice.startswith("b") else "en-us")
    buf = io.BytesIO()
    sf.write(buf, samples, rate, format="WAV")
    return buf.getvalue()

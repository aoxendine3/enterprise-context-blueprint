"""Build dist/Sophia-Labs-<version>.zip: the folder a learner unzips and double-clicks.

Launchers keep their executable bit (Mac and Linux need it to double-click).
Development files, caches, audio samples and local virtualenvs are left out.
Usage: python tools/make_release.py
"""

from __future__ import annotations

import hashlib
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from sophia_labs import __version__  # noqa: E402

INCLUDE = ["README.md", "requirements.txt", "requirements-voice.txt", "start.sh",
           "Start-Sophia-Labs.command", "Start-Sophia-Labs (phones and tablets).command",
           "Start-Sophia-Labs.bat", "Start-Sophia-Labs (phones and tablets).bat",
           "Dockerfile", "compose.yaml", ".dockerignore", "sophia_labs"]
EXECUTABLE = {".sh", ".command"}
SKIP_PARTS = {"__pycache__", ".pytest_cache"}


def files() -> list[Path]:
    out = []
    for name in INCLUDE:
        p = ROOT / name
        if not p.exists():
            raise SystemExit(f"missing from release: {name}")
        out += [p] if p.is_file() else sorted(f for f in p.rglob("*") if f.is_file()
                                              and not SKIP_PARTS & set(f.parts) and f.suffix != ".pyc")
    return out


def build(dest: Path | None = None) -> Path:
    top = f"Sophia-Labs-{__version__}"
    dest = dest or ROOT / "dist" / f"{top}.zip"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
        for f in files():
            info = zipfile.ZipInfo(f"{top}/{f.relative_to(ROOT).as_posix()}", date_time=(2026, 1, 1, 0, 0, 0))
            mode = 0o755 if f.suffix in EXECUTABLE else 0o644
            info.external_attr = (0o100000 | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            zf.writestr(info, f.read_bytes())
    return dest


if __name__ == "__main__":
    path = build()
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    print(f"{path}  {path.stat().st_size // 1024} KB  sha256 {digest}")

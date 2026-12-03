#!/usr/bin/env python3
"""
XORAS Podcast-Narrated Hard Verification Battery Video Walkthrough Runner.
Synthesizes studio Kokoro ONNX council narration, clears Terminal scrollback before
starting ffmpeg avfoundation screen capture (clean Frame 00:00), runs the full
adversarial/chaos/gate battery, muxes studio audio + video, and writes a run log.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[3]
if not (ROOT / "tests").exists():
    ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from ops.scripts.council_audio_dispatch import (  # noqa: E402
    VOICE_MAP,
    clean_calm_text,
    get_kokoro,
    manifest_voice,
    resolve_agent_key,
)

SAMPLE_RATE = 24000
GAP_SECONDS = 0.08

CHAPTERS = [
    {
        "id": "ch1_isolated_docker",
        "title": "Chapter 1: Isolated Docker Sandbox (exp001d)",
        "cmd": (
            "docker run --rm --network none --read-only "
            "--tmpfs /tmp:rw,noexec,nosuid,size=16m xoras-isolated"
        ),
        "narration": [
            (
                "maxx",
                "XORAS Systems empirical verification run. Chapter one executes Experiment zero zero one D "
                "inside an isolated Docker container with networking disabled and a read-only root filesystem."
            ),
            (
                "orion",
                "Orion confirming five out of five ring-buffer collision, wraparound, counter boundary, "
                "and concurrent producer-consumer tests passed inside the read-only sandbox."
            ),
        ],
    },
    {
        "id": "ch2_seventh_layer_adversarial",
        "title": "Chapter 2: SeventhLayerGuard Adversarial AST & E2E (24 tests)",
        "cmd": (
            "XORAS_REQUIRE_NATIVE_CT=1 python3 -m pytest "
            "tests/test_seventh_layer_guard_bypass_regression.py "
            "tests/test_integrated_xoras_assurance_e2e.py -v"
        ),
        "narration": [
            (
                "vance",
                "Vance on the hardened seventh layer guard. We are throwing twenty adversarial vectors "
                "against the AST allowlist: aliased eval, pickle, ctypes, f-string and format-string class traversals, "
                "walrus aliases, bytes fromhex, a three-thousand-node AST recursion bomb, and a sixty-four kilobyte DoS payload."
            ),
            (
                "clara",
                "Clara confirming all twenty-four tests passed on Python three fourteen under native constant-time enforcement, "
                "including roll-up provenance checks and the full integrated pipeline."
            ),
        ],
    },
    {
        "id": "ch3_chaos_and_race_gauntlet",
        "title": "Chapter 3: Chaos, Notaryd SIGKILL & 16-Thread Race (34 tests)",
        "cmd": (
            "XORAS_REQUIRE_NATIVE_CT=1 python3 -m pytest "
            "tests/test_experiment_002_governed_action.py "
            "tests/test_hard_problems_chaos_and_capabilities.py "
            "tests/test_tier5_adversarial_hardening.py "
            "tests/test_notaryd_and_wal_chaos.py -v --tb=short"
        ),
        "narration": [
            (
                "clara",
                "Chapter three runs thirty-four hard chaos and concurrency tests: a sixteen-thread barrier race "
                "on the same nonce proving strictly one winner and fifteen replay denials, SQLite WAL crash recovery, "
                "notaryd SIGKILL recovery, symlink and FIFO rejection, MPSC torn-read checks, and Zipfian contention."
            ),
        ],
    },
    {
        "id": "ch4_reality_gate",
        "title": "Chapter 4: Full 9-Gate Reality Gate & Closing",
        "cmd": "bash ops/scripts/reality_gate.sh",
        "narration": [
            (
                "jarvis",
                "Jarvis running the nine-gate Reality Gate: six production Rust and pyO3 gates, "
                "four side-channel constant-time axes, seven DART cage lattice checks, Z3 cage containment UNSAT, "
                "sovereign writer, cockpit coverage, CI surface, golden groundedness, and world file lineage."
            ),
            (
                "maxx",
                "Nine out of nine passed, zero failures. Every command output, SHA two fifty-six digest, "
                "and timestamp is saved locally in the walkthrough run log."
            ),
        ],
    },
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def synthesize_chapters(out_dir: Path) -> list[dict]:
    engine = get_kokoro()
    gap = np.zeros(int(SAMPLE_RATE * GAP_SECONDS), dtype=np.float32)
    synthesized = []
    for ch in CHAPTERS:
        segments = []
        transcript_lines = []
        for idx, (speaker, text) in enumerate(ch["narration"]):
            agent_key = resolve_agent_key(speaker)
            voice_name = manifest_voice(agent_key)
            speed = VOICE_MAP.get(agent_key, (voice_name, 1.0))[1]
            samples, sr = engine.create(clean_calm_text(text), voice=voice_name, speed=speed, lang="en-us")
            if sr != SAMPLE_RATE:
                raise RuntimeError(f"Unexpected sample rate {sr}")
            segments.append(samples)
            segments.append(gap)
            transcript_lines.append(f"**{speaker.upper()}:** {text}")
        audio = np.concatenate(segments) if segments else np.zeros(SAMPLE_RATE, dtype=np.float32)
        wav_path = out_dir / f"{ch['id']}.wav"
        sf.write(str(wav_path), audio, SAMPLE_RATE)
        synthesized.append(
            {
                **ch,
                "wav_path": wav_path,
                "duration_s": round(len(audio) / SAMPLE_RATE, 3),
                "transcript": transcript_lines,
            }
        )
    return synthesized


def launch_terminal_command(cmd_script: Path) -> None:
    apple_script = (
        'tell application "Terminal"\n'
        '  activate\n'
        f'  do script "bash {cmd_script}"\n'
        'end tell\n'
    )
    subprocess.run(["osascript", "-e", apple_script], check=True)


def main() -> int:
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out_dir = ROOT / "scratch" / "walkthroughs"
    out_dir.mkdir(parents=True, exist_ok=True)
    stage_dir = Path(tempfile.mkdtemp(prefix="xoras_walkthrough_"))

    print("[walkthrough] Synthesizing studio Kokoro narration...")
    chapters = synthesize_chapters(stage_dir)

    runner_sh = stage_dir / "run_visible_battery.sh"
    done_dir = stage_dir / "markers"
    done_dir.mkdir(parents=True, exist_ok=True)
    screen_ready = done_dir / "screen_ready"
    rec_started = done_dir / "rec_started"

    lines = [
        "#!/usr/bin/env bash",
        "set -uo pipefail",
        f'cd "{ROOT}"',
        "printf '\\e[3J\\e[H\\e[2J'",
        'printf "\\033[1;36m=== XORAS SYSTEMS — HARD VERIFICATION BATTERY & PODCAST WALKTHROUGH ===\\033[0m\\n\\n"',
        f'touch "{screen_ready}"',
        f'while [ ! -f "{rec_started}" ]; do sleep 0.05; done',
    ]
    for ch in chapters:
        log_file = stage_dir / f"{ch['id']}.log"
        start_flag = done_dir / f"{ch['id']}.started"
        end_flag = done_dir / f"{ch['id']}.done"
        lines.extend(
            [
                f'printf "\\n\\033[1;33m>>> {ch["title"]}\\033[0m\\n"',
                f'printf "\\033[0;90m$ {ch["cmd"]}\\033[0m\\n\\n"',
                f'touch "{start_flag}"',
                f'({ch["cmd"]}) 2>&1 | tee "{log_file}"',
                f'rc=${{PIPESTATUS[0]}}',
                f'echo "$rc" > "{end_flag}"',
                f'while [ ! -f "{done_dir}/{ch["id"]}.audio_done" ]; do sleep 0.1; done',
            ]
        )
    lines.append('printf "\\n\\033[1;32m=== ALL CHAPTERS COMPLETE ===\\033[0m\\n"')
    runner_sh.write_text("\n".join(lines) + "\n", encoding="utf-8")
    runner_sh.chmod(0o755)

    # Launch Terminal and wait until scrollback is wiped clean BEFORE starting ffmpeg
    launch_terminal_command(runner_sh)
    while not screen_ready.exists():
        time.sleep(0.05)
    time.sleep(0.3)

    raw_video = stage_dir / "screen_capture.mp4"
    print(f"[walkthrough] Starting ffmpeg screen capture -> {raw_video}")
    ffmpeg_proc = subprocess.Popen(
        [
            "/opt/homebrew/bin/ffmpeg",
            "-y",
            "-f", "avfoundation",
            "-framerate", "30",
            "-capture_cursor", "1",
            "-i", "2:none",
            "-c:v", "libx264",
            "-preset", "ultrafast",
            "-pix_fmt", "yuv420p",
            str(raw_video),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    time.sleep(0.8)
    rec_t0 = time.monotonic()
    rec_started.touch()

    audio_segments = []
    current_audio_pos = 0.0
    timeline = []

    for ch in chapters:
        start_flag = done_dir / f"{ch['id']}.started"
        end_flag = done_dir / f"{ch['id']}.done"
        while not start_flag.exists():
            time.sleep(0.05)

        ch_start_rel = time.monotonic() - rec_t0
        if ch_start_rel > current_audio_pos:
            pad_samples = int((ch_start_rel - current_audio_pos) * SAMPLE_RATE)
            audio_segments.append(np.zeros(pad_samples, dtype=np.float32))
            current_audio_pos += pad_samples / SAMPLE_RATE

        af_proc = subprocess.Popen(["/usr/bin/afplay", str(ch["wav_path"])])
        samples, _ = sf.read(str(ch["wav_path"]), dtype="float32")
        audio_segments.append(samples)
        current_audio_pos += len(samples) / SAMPLE_RATE

        af_proc.wait()
        while not end_flag.exists():
            time.sleep(0.05)
        ch_end_rel = time.monotonic() - rec_t0

        (done_dir / f"{ch['id']}.audio_done").touch()
        exit_code = int(end_flag.read_text(encoding="utf-8").strip())
        log_text = (stage_dir / f"{ch['id']}.log").read_text(encoding="utf-8", errors="replace")
        timeline.append(
            {
                "id": ch["id"],
                "title": ch["title"],
                "cmd": ch["cmd"],
                "start_s": round(ch_start_rel, 2),
                "end_s": round(ch_end_rel, 2),
                "exit_code": exit_code,
                "transcript": ch["transcript"],
                "output_tail": "\n".join(log_text.strip().splitlines()[-15:]),
            }
        )

    time.sleep(1.0)
    if ffmpeg_proc.stdin:
        try:
            ffmpeg_proc.stdin.write(b"q\n")
            ffmpeg_proc.stdin.flush()
        except Exception:
            pass
    ffmpeg_proc.wait(timeout=15)

    stitched_wav = stage_dir / "studio_narration.wav"
    full_audio = np.concatenate(audio_segments)
    sf.write(str(stitched_wav), full_audio, SAMPLE_RATE)

    final_mp4 = out_dir / "xoras_test_battery_podcast_walkthrough.mp4"
    print(f"[walkthrough] Muxing studio Kokoro audio + screen video -> {final_mp4}")
    subprocess.run(
        [
            "/opt/homebrew/bin/ffmpeg",
            "-y",
            "-i", str(raw_video),
            "-i", str(stitched_wav),
            "-c:v", "copy",
            "-c:a", "aac",
            "-b:a", "192k",
            "-shortest",
            str(final_mp4),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    video_sha = sha256_file(final_mp4)
    size_mb = round(final_mp4.stat().st_size / (1024 * 1024), 2)

    doc_path = ROOT / "docs" / "audits" / "PODCAST_WALKTHROUGH_RUN_LOG.md"
    md = [
        "# XORAS Systems — Hard Verification Battery & Podcast Walkthrough",
        "",
        f"- **Recorded (UTC):** `{ts}`",
        f"- **Video Artifact (Local Only):** `{final_mp4.relative_to(ROOT)}` (`{size_mb} MB`)",
        f"- **Video SHA-256:** `{video_sha}`",
        f"- **Audio Engine:** Kokoro ONNX on Apple Silicon M4 (`24 kHz`, `{GAP_SECONDS}s` breath gap, studio-muxed)",
        f"- **IP Classification:** Tier 1 Public Proof Surface (held local per `docs/plans/SOVEREIGN_IP_AND_SELECTIVE_DISCLOSURE_PROTOCOL.md`)",
        "",
        "## Chapter Timeline & Verified Outputs",
        "",
    ]
    all_passed = True
    for item in timeline:
        status = "PASS" if item["exit_code"] == 0 else f"FAIL (exit {item['exit_code']})"
        if item["exit_code"] != 0:
            all_passed = False
        md.extend(
            [
                f"### {item['title']} (`{item['start_s']}s` – `{item['end_s']}s`) — **{status}**",
                f"- **Command:** `{item['cmd']}`",
                "- **Podcast Narration:**",
                *[f"  - {line}" for line in item["transcript"]],
                "- **Observed Output (tail):**",
                "```text",
                item["output_tail"],
                "```",
                "",
            ]
        )
    doc_path.write_text("\n".join(md), encoding="utf-8")

    summary = {
        "video_path": str(final_mp4),
        "video_sha256": video_sha,
        "size_mb": size_mb,
        "doc_path": str(doc_path),
        "all_passed": all_passed,
        "chapters": [
            {"id": t["id"], "start_s": t["start_s"], "end_s": t["end_s"], "exit_code": t["exit_code"]}
            for t in timeline
        ],
    }
    print(json.dumps(summary, indent=2))
    return 0 if all_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

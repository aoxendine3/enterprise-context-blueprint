#!/usr/bin/env python3
"""
Sophia Labs (XORAS Systems) — Longitudinal Learner Memory.
Tracks mastered modules, verification attempts, and friction points locally.
"""

from __future__ import annotations

import json
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


class LearnerMemory:
    def __init__(self, path: Optional[Path] = None):
        base = Path(__file__).resolve().parent / "receipts"
        base.mkdir(parents=True, exist_ok=True)
        self.path = path or (base / "learner_profile.json")
        self._lock = threading.RLock()

    def load(self) -> Dict[str, Any]:
        with self._lock:
            if not self.path.exists():
                return {"mastered": [], "attempts": [], "friction_topics": {}}
            return json.loads(self.path.read_text(encoding="utf-8"))

    def record_attempt(self, module_id: str, chair_id: str, badge: str) -> Dict[str, Any]:
        with self._lock:
            data = self.load()
            entry = {
                "timestamp_utc": datetime.now(timezone.utc).isoformat(),
                "module_id": module_id,
                "chair_id": chair_id,
                "badge": badge,
            }
            data["attempts"] = (data.get("attempts", []) + [entry])[-100:]
            mastered: List[str] = list(data.get("mastered", []))
            friction: Dict[str, int] = dict(data.get("friction_topics", {}))

            if badge == "FORMALLY_VERIFIED" or (badge == "TESTS_PASSED_UNPROVEN" and module_id.startswith("sys-02") or module_id.startswith("sys-03") and badge == "TESTS_PASSED_UNPROVEN"):
                if module_id not in mastered:
                    mastered.append(module_id)
            elif badge in ("FAILED", "BLOCKED"):
                friction[module_id] = friction.get(module_id, 0) + 1

            data["mastered"] = mastered
            data["friction_topics"] = friction
            self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
            return data

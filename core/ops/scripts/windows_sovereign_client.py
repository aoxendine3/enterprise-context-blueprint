import json
import urllib.request
import time
from enum import Enum
from typing import Optional, Dict, Any


class ReadinessState(str, Enum):
    UNINITIALIZED = "UNINITIALIZED"
    MODEL_LOADED = "MODEL_LOADED"
    MODEL_READY = "MODEL_READY"
    FIRST_INFERENCE_COMPLETE = "FIRST_INFERENCE_COMPLETE"
    WARM_INFERENCE_READY = "WARM_INFERENCE_READY"


class WindowsSovereignNodeClient:
    """
    Hardened client for bare-metal Windows Ollama Node (192.168.1.211).
    Enforces resident model pinning, eliminates thrashing, bounds output tokens,
    and handles fail-closed fallback.
    """
    DEFAULT_HOST = "http://192.168.1.211:11434"
    PINNED_FAST_MODEL = "llama3.2:1b"
    PINNED_NUM_CTX = 4096
    
    def __init__(self, host: str = DEFAULT_HOST, model: str = PINNED_FAST_MODEL):
        self.host = host.rstrip('/')
        self.model = model
        self.readiness_state: ReadinessState = ReadinessState.UNINITIALIZED
        self.readiness_metrics: Dict[str, Optional[float]] = {
            "cold_load_s": None,
            "first_inference_s": None,
            "warm_inference_s": None,
        }

    def pin_resident_model(self, keep_alive: str = "24h") -> bool:
        """Warms and pins the target model in host memory with a 24h lease."""
        url = f"{self.host}/api/generate"
        payload = {
            "model": self.model,
            "prompt": "SOVRA_PING_WARM",
            "stream": False,
            "keep_alive": keep_alive,
            "options": {"num_predict": 1, "num_ctx": self.PINNED_NUM_CTX}
        }
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status == 200
        except Exception:
            return False

    def evict_model(self, model_name: str) -> bool:
        """Immediately evicts a secondary model to prevent RAM paging thrash."""
        url = f"{self.host}/api/generate"
        payload = {"model": model_name, "keep_alive": 0}
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                if resp.status == 200:
                    if model_name == self.model:
                        self.readiness_state = ReadinessState.UNINITIALIZED
                        self.readiness_metrics = {
                            "cold_load_s": None,
                            "first_inference_s": None,
                            "warm_inference_s": None,
                        }
                    return True
                return False
        except Exception:
            return False

    def query(self, prompt: str, max_tokens: int = 16, timeout_s: float = 5.0) -> Dict[str, Any]:
        """
        Executes a bounded reasoning pass against the pinned resident model.
        Returns execution latency and raw response.
        """
        url = f"{self.host}/api/generate"
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "keep_alive": "24h",
            "options": {
                "num_predict": max_tokens,
                "num_ctx": self.PINNED_NUM_CTX,
                "temperature": 0.1
            }
        }
        t0 = time.time()
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"}
            )
            with urllib.request.urlopen(req, timeout=timeout_s) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                elapsed = time.time() - t0
                if self.readiness_state == ReadinessState.MODEL_READY:
                    self.readiness_state = ReadinessState.FIRST_INFERENCE_COMPLETE
                elif self.readiness_state == ReadinessState.FIRST_INFERENCE_COMPLETE:
                    self.readiness_state = ReadinessState.WARM_INFERENCE_READY
                return {
                    "ok": True,
                    "response": data.get("response", "").strip(),
                    "elapsed_sec": round(elapsed, 4),
                    "model": self.model,
                    "readiness_state": self.readiness_state.value,
                }
        except Exception as e:
            elapsed = time.time() - t0
            return {
                "ok": False,
                "error": str(e),
                "elapsed_sec": round(elapsed, 4),
                "model": self.model,
                "readiness_state": self.readiness_state.value,
            }

    def readiness_probe(
        self,
        prompt: str = "SOVRA_READINESS_PROBE",
        max_tokens: int = 8,
        timeout_s: float = 30.0,
    ) -> Dict[str, Any]:
        """
        Executes a staged readiness probe:
        1. Cold load / pin -> MODEL_LOADED -> MODEL_READY (records cold_load_s)
        2. First inference -> FIRST_INFERENCE_COMPLETE (records first_inference_s)
        3. Warm inference -> WARM_INFERENCE_READY (records warm_inference_s)
        """
        t0 = time.time()
        loaded = self.pin_resident_model(keep_alive="24h")
        cold_load_s = round(time.time() - t0, 4)
        if not loaded:
            return {
                "ok": False,
                "model": self.model,
                "state": self.readiness_state.value,
                "cold_load_s": None,
                "first_inference_s": None,
                "warm_inference_s": None,
                "error": "cold_load_failed",
            }
        self.readiness_state = ReadinessState.MODEL_LOADED
        self.readiness_state = ReadinessState.MODEL_READY

        first_res = self.query(prompt, max_tokens=max_tokens, timeout_s=timeout_s)
        if not first_res.get("ok"):
            self.readiness_metrics["cold_load_s"] = cold_load_s
            return {
                "ok": False,
                "model": self.model,
                "state": self.readiness_state.value,
                "cold_load_s": cold_load_s,
                "first_inference_s": None,
                "warm_inference_s": None,
                "error": first_res.get("error", "first_inference_failed"),
            }
        first_inference_s = first_res["elapsed_sec"]

        warm_res = self.query(prompt, max_tokens=max_tokens, timeout_s=timeout_s)
        if not warm_res.get("ok"):
            self.readiness_metrics["cold_load_s"] = cold_load_s
            self.readiness_metrics["first_inference_s"] = first_inference_s
            return {
                "ok": False,
                "model": self.model,
                "state": self.readiness_state.value,
                "cold_load_s": cold_load_s,
                "first_inference_s": first_inference_s,
                "warm_inference_s": None,
                "error": warm_res.get("error", "warm_inference_failed"),
            }
        warm_inference_s = warm_res["elapsed_sec"]

        self.readiness_metrics = {
            "cold_load_s": cold_load_s,
            "first_inference_s": first_inference_s,
            "warm_inference_s": warm_inference_s,
        }
        return {
            "ok": True,
            "model": self.model,
            "state": self.readiness_state.value,
            "cold_load_s": cold_load_s,
            "first_inference_s": first_inference_s,
            "warm_inference_s": warm_inference_s,
        }

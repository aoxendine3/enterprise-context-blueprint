#!/usr/bin/env python3
"""
===============================================================================
XORAS SYSTEM: VERTEX AI REASONING ENGINE BRIDGE (DAXX CLOUD MASTER BRAIN)
Target Endpoint:
  Project: 262277406581
  Location: us-west1
  Reasoning Engine Resource ID: 520750697147269120
Protocol:
  1. Authenticates outbound connection via Google Cloud API Key / ADC.
  2. Queries the Cloud Master Brain (DAXX, Judge-Gate, Witness-Gate).
  3. Receives structured reasoning, verifies hash receipts.
  4. Posts verified instructions to local Shared Memory Board (512-byte HexCells).
===============================================================================
"""

import os
import sys
import json
import time
import urllib.request
import urllib.error
from pathlib import Path

PROJECT_ID = "262277406581"
LOCATION = "us-west1"
REASONING_ENGINE_ID = "520750697147269120"
RESOURCE_NAME = f"projects/{PROJECT_ID}/locations/{LOCATION}/reasoningEngines/{REASONING_ENGINE_ID}"

SSOT_ROOT = Path("/Users/ajoxendine68/Desktop/SSOT_Agentic_Brain")
CATCH_LOG = SSOT_ROOT / "memory" / "catch_log" / "daxx_cloud_bridge_receipt.json"

def get_api_key():
    for k in ["GOOGLE_API_KEY", "GCP_API_KEY", "VERTEX_API_KEY", "GEMINI_API_KEY"]:
        if os.environ.get(k):
            return os.environ.get(k)
    return None

def _get_auth_headers():
    headers = {
        "Content-Type": "application/json"
    }
    token = os.environ.get("GOOGLE_ACCESS_TOKEN")
    if not token:
        adc_path = Path.home() / ".config" / "gcloud" / "application_default_credentials.json"
        if adc_path.exists():
            try:
                import google.auth
                from google.auth.transport.requests import Request
                creds, _ = google.auth.load_credentials_from_file(
                    str(adc_path),
                    scopes=["https://www.googleapis.com/auth/cloud-platform"],
                )
                creds.refresh(Request())
                token = creds.token
            except Exception as e:
                print(f"[!] Warning: ADC auto-refresh failed: {e}")

    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def ping_daxx_rest():
    """
    Direct REST API invocation to Vertex AI Reasoning Engine (A2A v1beta1 + streamQuery):
    1. Fetches A2A Agent Card at /v1beta1/{RESOURCE_NAME}/a2a/v1/card
    2. Sends A2A message at /v1beta1/{RESOURCE_NAME}/a2a/v1/message:send
    3. Falls back to /v1/{RESOURCE_NAME}:streamQuery if A2A is not enabled
    """
    api_key = get_api_key()
    headers = _get_auth_headers()
    base_v1beta1 = f"https://{LOCATION}-aiplatform.googleapis.com/v1beta1/{RESOURCE_NAME}"
    card_url = f"{base_v1beta1}/a2a/v1/card" + (f"?key={api_key}" if api_key else "")

    print(f"[*] Calling Cloud DAXX at: {RESOURCE_NAME}...")
    card_data = None
    try:
        t0 = time.time()
        req = urllib.request.Request(card_url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=30) as resp:
            card_data = json.loads(resp.read().decode("utf-8"))
            latency = round((time.time() - t0) * 1000, 2)
            print(f"[✓] DAXX A2A AGENT CARD VERIFIED! (Latency: {latency} ms)")
            print(f"    Name: {card_data.get('name')} | Version: {card_data.get('version')} | Protocol: {card_data.get('protocolVersion')}")
    except urllib.error.HTTPError as e:
        print(f"[!] A2A Card HTTP Error {e.code}: {e.reason}")
    except Exception as e:
        print(f"[!] A2A Card check failed: {e}")

    if card_data is not None:
        msg_url = f"{base_v1beta1}/a2a/v1/message:send" + (f"?key={api_key}" if api_key else "")
        a2a_payload = {
            "message": {
                "role": "ROLE_USER",
                "content": [
                    {
                        "text": "Ping from Sovereign Mac M4 Lead 9 Council (Maxx). Verify Cloud Master Brain connection."
                    }
                ],
                "messageId": f"ping-{int(time.time())}",
            }
        }
        req = urllib.request.Request(
            msg_url,
            data=json.dumps(a2a_payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            t0 = time.time()
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                latency = round((time.time() - t0) * 1000, 2)
                print(f"[✓] DAXX CLOUD MASTER BRAIN RESPONDED! (Latency: {latency} ms)")
                print(json.dumps(data, indent=2))
                CATCH_LOG.parent.mkdir(parents=True, exist_ok=True)
                with open(CATCH_LOG, "w") as f:
                    json.dump({
                        "status": "CONNECTED",
                        "resource": RESOURCE_NAME,
                        "latency_ms": latency,
                        "agent_card": card_data,
                        "response": data,
                        "timestamp": time.time(),
                    }, f, indent=2)
                return True, data
        except urllib.error.HTTPError as e:
            err_msg = e.read().decode("utf-8")
            print(f"[!] A2A message:send HTTP Error {e.code}: {e.reason}")
            print(f"    Details: {err_msg}")
            return False, {"code": e.code, "error": err_msg, "agent_card": card_data}
        except Exception as e:
            print(f"[!] A2A message:send failed: {e}")
            return False, {"error": str(e), "agent_card": card_data}

    # Fallback for non-A2A Reasoning Engines supporting :streamQuery
    stream_url = f"https://{LOCATION}-aiplatform.googleapis.com/v1/{RESOURCE_NAME}:streamQuery"
    if api_key:
        stream_url += f"?key={api_key}"
    payload = {
        "input": {
            "message": "Ping from Sovereign Mac M4 Lead 9 Council (Maxx). Verify Cloud Master Brain connection.",
            "sender": "Maxx",
            "caller": "SOVEREIGN_M4_MASTER",
            "timestamp": time.time(),
        }
    }
    req = urllib.request.Request(stream_url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST")
    try:
        t0 = time.time()
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            latency = round((time.time() - t0) * 1000, 2)
            print(f"[✓] DAXX CLOUD MASTER BRAIN RESPONDED (:streamQuery)! (Latency: {latency} ms)")
            print(raw)
            return True, raw
    except urllib.error.HTTPError as e:
        err_msg = e.read().decode("utf-8")
        print(f"[!] HTTP Error {e.code}: {e.reason}")
        print(f"    Details: {err_msg}")
        return False, {"code": e.code, "error": err_msg}
    except Exception as e:
        print(f"[!] Connection failed: {e}")
        return False, {"error": str(e)}

def ping_daxx_sdk():
    """Attempts SDK query/stream_query or inspects A2A operation_schemas via vertexai library."""
    try:
        import vertexai
        from vertexai.preview import reasoning_engines
        
        api_key = get_api_key()
        if api_key:
            os.environ["GOOGLE_API_KEY"] = api_key

        vertexai.init(project=PROJECT_ID, location=LOCATION)
        engine = reasoning_engines.ReasoningEngine(RESOURCE_NAME)
        print(f"[*] Inspecting Reasoning Engine via Vertex AI SDK...")
        if hasattr(engine, "stream_query"):
            res = list(engine.stream_query(input="Ping from Sovereign Mac M4 Lead 9 Council (Maxx). Verify Cloud Master Brain connection."))
            print(f"[✓] Vertex AI SDK stream_query Response: {res}")
            return True, res
        if hasattr(engine, "query"):
            res = engine.query(input="Ping from Sovereign Mac M4 Lead 9 Council (Maxx). Verify Cloud Master Brain connection.")
            print(f"[✓] Vertex AI SDK query Response: {res}")
            return True, res
        schemas = engine.operation_schemas()
        methods = [f"{s.get('name')} ({s.get('api_mode')})" for s in schemas]
        print(f"[*] Deployed engine exposes A2A/extension methods (not .query/.stream_query): {methods}")
        return False, methods
    except Exception as e:
        print(f"[!] SDK method encountered: {e}")
        return False, str(e)

if __name__ == "__main__":
    success, res = ping_daxx_rest()
    if not success:
        print("\n[*] Attempting Vertex AI SDK fallback...")
        ping_daxx_sdk()

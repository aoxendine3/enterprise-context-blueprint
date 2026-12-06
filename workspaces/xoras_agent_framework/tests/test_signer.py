"""
Unit tests for XORAS Cryptographic Signer.
"""

import pytest
from xoras.signer import CryptographicSigner


def test_evidence_receipt_signing_and_verification():
    signer = CryptographicSigner()
    payload = {"path": "test.txt", "content": "hello world"}
    receipt = signer.sign_receipt("Engineer", "file_write", payload, "SUCCESS")

    assert receipt.version == "xoras.evidence.v1"
    assert receipt.organization == "XORAS Systems LLC"
    assert receipt.status == "SUCCESS"
    assert receipt.signature is not None

    # Verify signature mathematically
    assert signer.verify_receipt(receipt) is True


def test_evidence_receipt_tamper_rejection():
    signer = CryptographicSigner()
    payload = {"path": "test.txt", "content": "hello world"}
    receipt = signer.sign_receipt("Engineer", "file_write", payload, "SUCCESS")

    # Tamper with status
    receipt.status = "FAILED"
    assert signer.verify_receipt(receipt) is False


def test_no_hardcoded_default_hmac_key_fails_closed(monkeypatch):
    monkeypatch.delenv("XORAS_SIGNER_HMAC_KEY", raising=False)
    signer = CryptographicSigner()
    assert signer.secret_key is None

    signer.has_ed25519 = False
    with pytest.raises(ValueError, match="HMAC secret_key is required"):
        signer.sign_receipt("Engineer", "file_write", {"k": "v"}, "SUCCESS")

    receipt = CryptographicSigner(secret_key=b"explicit-test-key").sign_receipt(
        "Engineer", "file_write", {"k": "v"}, "SUCCESS"
    )
    receipt.signature = "hmac_dGVzdA=="
    with pytest.raises(ValueError, match="HMAC secret_key is required"):
        signer.verify_receipt(receipt)


def test_hmac_fallback_uses_explicit_or_env_key(monkeypatch):
    monkeypatch.setenv("XORAS_SIGNER_HMAC_KEY", "runtime-env-hmac-test-material")
    signer = CryptographicSigner()
    signer.has_ed25519 = False
    receipt = signer.sign_receipt("Engineer", "file_write", {"x": 1}, "SUCCESS")
    assert receipt.signature.startswith("hmac_")
    assert signer.verify_receipt(receipt) is True

    other = CryptographicSigner(secret_key=b"different-key")
    other.has_ed25519 = False
    assert other.verify_receipt(receipt) is False

"""AES-256-GCM Encryption at Rest & Key Management for R.I.M.A. IFTER."""
import base64
import json
import os
import secrets
from pathlib import Path
from typing import Any, Dict, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_PATH = PROJECT_ROOT / ".env"
SCHEMA_VERSION = "1.0"


def _persist_env_key(var_name: str, b64_value: str) -> None:
    """Simpan kunci yang di-generate ke .env tanpa menimpa variabel lain."""
    lines = []
    if ENV_PATH.exists():
        lines = ENV_PATH.read_text(encoding="utf-8").splitlines(keepends=True)

    updated = False
    new_lines = []
    for line in lines:
        if line.startswith(f"{var_name}="):
            new_lines.append(f"{var_name}={b64_value}\n")
            updated = True
        else:
            new_lines.append(line)
    if not updated:
        if new_lines and not new_lines[-1].endswith("\n"):
            new_lines[-1] += "\n"
        new_lines.append(f"{var_name}={b64_value}\n")

    ENV_PATH.write_text("".join(new_lines), encoding="utf-8")
    os.environ[var_name] = b64_value


def get_app_mode() -> str:
    """Default ke 'production'; mode 'demo' harus diaktifkan secara eksplisit."""
    return os.getenv("RIMA_APP_MODE", "production").strip().lower()


def get_or_create_key(var_name: str, num_bytes: int = 32) -> bytes:
    """Ambil kunci kriptografi dari environment; di mode produksi gagal tertutup bila kosong."""
    raw_b64 = os.getenv(var_name, "").strip()
    if raw_b64:
        key = base64.b64decode(raw_b64)
        if len(key) != num_bytes:
            raise ValueError(f"Panjang kunci {var_name} tidak valid ({len(key)} bytes).")
        return key

    if get_app_mode() == "production":
        raise EncryptionError(f"Kunci produksi {var_name} tidak ditemukan di environment.")

    key = secrets.token_bytes(num_bytes)
    _persist_env_key(var_name, base64.b64encode(key).decode("ascii"))
    return key


class EncryptionError(Exception):
    """Dilemparkan bila enkripsi atau dekripsi gagal (tanpa fallback plaintext)."""


def encrypt_json(payload: Dict[str, Any], record_id: str, key_id: str = "k1") -> Dict[str, Any]:
    """Enkripsi dictionary JSON menggunakan AES-256-GCM dengan nonce 12 byte unik dan AAD."""
    try:
        key = get_or_create_key("RIMA_AES_KEY_B64", 32)
        aesgcm = AESGCM(key)
        nonce = secrets.token_bytes(12)
        aad = f"{record_id}|{SCHEMA_VERSION}".encode("utf-8")
        plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        ciphertext = aesgcm.encrypt(nonce, plaintext, aad)
        return {
            "v": SCHEMA_VERSION,
            "alg": "AES-256-GCM",
            "key_id": key_id,
            "record_id": record_id,
            "nonce": base64.b64encode(nonce).decode("ascii"),
            "ciphertext": base64.b64encode(ciphertext).decode("ascii"),
        }
    except Exception as exc:
        raise EncryptionError(f"Gagal mengenkripsi {record_id}: {exc}") from exc


def decrypt_json(envelope: Dict[str, Any], expected_record_id: str) -> Dict[str, Any]:
    """Dekripsi envelope AES-256-GCM; menolak modifikasi ciphertext, AAD, atau kunci salah."""
    try:
        if envelope.get("alg") != "AES-256-GCM":
            raise EncryptionError("Algoritma envelope tidak didukung.")
        if envelope.get("record_id") != expected_record_id:
            raise EncryptionError("Record ID pada envelope tidak cocok.")
        key = get_or_create_key("RIMA_AES_KEY_B64", 32)
        aesgcm = AESGCM(key)
        nonce = base64.b64decode(envelope["nonce"])
        ciphertext = base64.b64decode(envelope["ciphertext"])
        aad = f"{expected_record_id}|{envelope.get('v', SCHEMA_VERSION)}".encode("utf-8")
        plaintext = aesgcm.decrypt(nonce, ciphertext, aad)
        return json.loads(plaintext.decode("utf-8"))
    except EncryptionError:
        raise
    except Exception as exc:
        raise EncryptionError(f"Dekripsi gagal / integritas data tidak valid: {exc}") from exc


def save_encrypted_file(file_path: Path, payload: Dict[str, Any], record_id: str) -> None:
    """Simpan konfigurasi/data sensitif terenkripsi AES-256-GCM ke disk."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    envelope = encrypt_json(payload, record_id=record_id)
    file_path.write_text(json.dumps(envelope, indent=2), encoding="utf-8")


def load_encrypted_file(file_path: Path, record_id: str) -> Optional[Dict[str, Any]]:
    """Muat dan dekripsi file JSON terenkripsi; gagal keras jika data rusak."""
    if not file_path.exists():
        return None
    raw = json.loads(file_path.read_text(encoding="utf-8"))
    return decrypt_json(raw, expected_record_id=record_id)

"""Tamper-Evident Audit Trail (SQLite + HMAC-SHA256 Chaining) for R.I.M.A. IFTER."""
import csv
import hashlib
import hmac
import io
import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.security.encryption import get_or_create_key

PROJECT_ROOT = Path(__file__).resolve().parents[2]
AUDIT_DB_PATH = PROJECT_ROOT / "data" / "audit.db"
CHECKPOINT_PATH = PROJECT_ROOT / "data" / "audit_checkpoint.json"
CHECKPOINT_INTERVAL = 10
GENESIS_MAC = "0" * 64
_AUDIT_LOCK = threading.Lock()


def _sanitize_text(val: Optional[str], max_len: int = 512) -> str:
    if val is None:
        return ""
    cleaned = str(val).replace("\r", " ").replace("\n", " ").strip()
    return cleaned[:max_len]


def _sanitize_details(details: Optional[Dict[str, Any]]) -> str:
    if not details:
        return "{}"
    redacted_keys = {
        "password", "pin", "old_pin", "new_pin", "token", "access_token",
        "id_token", "refresh_token", "secret", "cookie", "code", "aes_key",
        "hmac_key", "private_key", "audio", "recording", "authorization", "x-csrf-token",
    }
    safe: Dict[str, Any] = {}
    for k, v in details.items():
        if str(k).lower() in redacted_keys:
            safe[k] = "[REDACTED]"
        else:
            safe[k] = _sanitize_text(str(v), max_len=256) if not isinstance(v, (int, float, bool)) else v
    return json.dumps(safe, separators=(",", ":"), sort_keys=True)


def _compute_mac(hmac_key: bytes, record_fields: Dict[str, Any], previous_mac: str) -> str:
    canonical = json.dumps(
        {"v": 1, "previous_mac": previous_mac, "record": record_fields},
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hmac.new(hmac_key, canonical, hashlib.sha256).hexdigest()


def _ensure_db(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS audit_events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            event_id TEXT NOT NULL UNIQUE,
            timestamp_utc TEXT NOT NULL,
            request_id TEXT NOT NULL,
            actor_id TEXT NOT NULL,
            role TEXT NOT NULL,
            action TEXT NOT NULL,
            resource TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            client_ip TEXT NOT NULL,
            outcome TEXT NOT NULL,
            reason_code TEXT NOT NULL,
            policy_id TEXT NOT NULL,
            details TEXT NOT NULL,
            key_id TEXT NOT NULL,
            previous_mac TEXT NOT NULL,
            current_mac TEXT NOT NULL
        )
        """
    )
    conn.commit()


def init_audit_db() -> None:
    AUDIT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _AUDIT_LOCK:
        conn = sqlite3.connect(str(AUDIT_DB_PATH), timeout=5.0)
        try:
            _ensure_db(conn)
        finally:
            conn.close()


def log_event(
    *,
    actor_id: str,
    role: str,
    action: str,
    resource: str,
    endpoint: str,
    client_ip: str,
    outcome: str,
    reason_code: str = "",
    policy_id: str = "",
    request_id: str = "",
    details: Optional[Dict[str, Any]] = None,
    key_id: str = "hmac-k1",
) -> str:
    """Catat event audit secara atomik dengan HMAC-SHA256 chaining."""
    event_id = str(uuid.uuid4())
    timestamp_utc = datetime.now(timezone.utc).isoformat()
    req_id = _sanitize_text(request_id or str(uuid.uuid4()), 64)
    details_json = _sanitize_details(details)
    hmac_key = get_or_create_key("RIMA_AUDIT_HMAC_KEY_B64", 32)

    record_fields = {
        "event_id": event_id,
        "timestamp_utc": timestamp_utc,
        "request_id": req_id,
        "actor_id": _sanitize_text(actor_id, 128),
        "role": _sanitize_text(role, 32),
        "action": _sanitize_text(action, 64),
        "resource": _sanitize_text(resource, 128),
        "endpoint": _sanitize_text(endpoint, 128),
        "client_ip": _sanitize_text(client_ip, 64),
        "outcome": _sanitize_text(outcome, 32),
        "reason_code": _sanitize_text(reason_code, 64),
        "policy_id": _sanitize_text(policy_id, 32),
        "details": details_json,
        "key_id": key_id,
    }

    AUDIT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _AUDIT_LOCK:
        conn = sqlite3.connect(str(AUDIT_DB_PATH), timeout=5.0)
        try:
            _ensure_db(conn)
            cur = conn.cursor()
            cur.execute("BEGIN IMMEDIATE")
            row = cur.execute("SELECT current_mac FROM audit_events ORDER BY seq DESC LIMIT 1").fetchone()
            previous_mac = row[0] if row else GENESIS_MAC
            current_mac = _compute_mac(hmac_key, record_fields, previous_mac)

            cur.execute(
                """
                INSERT INTO audit_events (
                    event_id, timestamp_utc, request_id, actor_id, role,
                    action, resource, endpoint, client_ip, outcome,
                    reason_code, policy_id, details, key_id, previous_mac, current_mac
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record_fields["event_id"],
                    record_fields["timestamp_utc"],
                    record_fields["request_id"],
                    record_fields["actor_id"],
                    record_fields["role"],
                    record_fields["action"],
                    record_fields["resource"],
                    record_fields["endpoint"],
                    record_fields["client_ip"],
                    record_fields["outcome"],
                    record_fields["reason_code"],
                    record_fields["policy_id"],
                    record_fields["details"],
                    record_fields["key_id"],
                    previous_mac,
                    current_mac,
                ),
            )
            conn.commit()
            seq_row = cur.execute("SELECT last_insert_rowid()").fetchone()
            inserted_seq = seq_row[0] if seq_row else 0
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    if inserted_seq > 0 and inserted_seq % CHECKPOINT_INTERVAL == 0:
        write_checkpoint()
    return event_id


def query_events(
    limit: int = 50,
    offset: int = 0,
    outcome: Optional[str] = None,
    action: Optional[str] = None,
    actor_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Ambil daftar event audit terbaru dengan filter allowlist dan paginasi."""
    init_audit_db()
    limit = max(1, min(200, int(limit)))
    offset = max(0, int(offset))

    clauses = []
    params: List[Any] = []
    if outcome:
        clauses.append("outcome = ?")
        params.append(_sanitize_text(outcome, 32))
    if action:
        clauses.append("action = ?")
        params.append(_sanitize_text(action, 64))
    if actor_id:
        clauses.append("actor_id = ?")
        params.append(_sanitize_text(actor_id, 128))

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with _AUDIT_LOCK:
        conn = sqlite3.connect(str(AUDIT_DB_PATH), timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            total = conn.execute(f"SELECT COUNT(*) FROM audit_events {where_sql}", params).fetchone()[0]
            rows = conn.execute(
                f"SELECT * FROM audit_events {where_sql} ORDER BY seq DESC LIMIT ? OFFSET ?",
                [*params, limit, offset],
            ).fetchall()
            items = [dict(r) for r in rows]
        finally:
            conn.close()
    return {"total": total, "limit": limit, "offset": offset, "items": items}


def write_checkpoint(checkpoint_path: Optional[Path] = None) -> Dict[str, Any]:
    """Simpan checkpoint bertanda tangan HMAC untuk mendeteksi tail truncation."""
    cp_path = checkpoint_path or CHECKPOINT_PATH
    hmac_key = get_or_create_key("RIMA_AUDIT_HMAC_KEY_B64", 32)
    init_audit_db()
    with _AUDIT_LOCK:
        conn = sqlite3.connect(str(AUDIT_DB_PATH), timeout=5.0)
        try:
            row = conn.execute("SELECT seq, current_mac FROM audit_events ORDER BY seq DESC LIMIT 1").fetchone()
        finally:
            conn.close()
    last_seq = row[0] if row else 0
    head_mac = row[1] if row else GENESIS_MAC
    ts = datetime.now(timezone.utc).isoformat()
    body = {"seq": last_seq, "head_mac": head_mac, "timestamp_utc": ts}
    cp_sig = hmac.new(hmac_key, json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8"), hashlib.sha256).hexdigest()
    cp_data = {**body, "checkpoint_mac": cp_sig}
    cp_path.parent.mkdir(parents=True, exist_ok=True)
    cp_path.write_text(json.dumps(cp_data, indent=2), encoding="utf-8")
    return cp_data


def verify_chain(checkpoint_path: Optional[Path] = None) -> Dict[str, Any]:
    """Verifikasi integritas seluruh rantai HMAC-SHA256, urutan seq, dan checkpoint."""
    init_audit_db()
    hmac_key = get_or_create_key("RIMA_AUDIT_HMAC_KEY_B64", 32)
    with _AUDIT_LOCK:
        conn = sqlite3.connect(str(AUDIT_DB_PATH), timeout=5.0)
        conn.row_factory = sqlite3.Row
        try:
            rows = conn.execute("SELECT * FROM audit_events ORDER BY seq ASC").fetchall()
        finally:
            conn.close()

    expected_prev = GENESIS_MAC
    expected_seq = 1
    chain_valid = True
    chain_reason = "Rantai HMAC valid."
    broken_seq = None

    for row in rows:
        r = dict(row)
        if r["seq"] != expected_seq:
            chain_valid = False
            broken_seq = r["seq"]
            chain_reason = f"Urutan seq tidak kontinu (diharapkan {expected_seq}, ditemukan {r['seq']})."
            break
        if r["previous_mac"] != expected_prev:
            chain_valid = False
            broken_seq = r["seq"]
            chain_reason = "previous_mac tidak cocok dengan record sebelumnya."
            break
        record_fields = {
            "event_id": r["event_id"],
            "timestamp_utc": r["timestamp_utc"],
            "request_id": r["request_id"],
            "actor_id": r["actor_id"],
            "role": r["role"],
            "action": r["action"],
            "resource": r["resource"],
            "endpoint": r["endpoint"],
            "client_ip": r["client_ip"],
            "outcome": r["outcome"],
            "reason_code": r["reason_code"],
            "policy_id": r["policy_id"],
            "details": r["details"],
            "key_id": r["key_id"],
        }
        computed = _compute_mac(hmac_key, record_fields, r["previous_mac"])
        if not hmac.compare_digest(computed, r["current_mac"]):
            chain_valid = False
            broken_seq = r["seq"]
            chain_reason = "HMAC mismatch: isi record audit telah dimodifikasi."
            break
        expected_prev = r["current_mac"]
        expected_seq += 1

    # Verifikasi checkpoint terhadap tail truncation (terpisah dari hasil rantai HMAC)
    cp_path = checkpoint_path or CHECKPOINT_PATH
    checkpoint_present = cp_path.exists()
    checkpoint_valid: Optional[bool] = None
    checkpoint_reason = "Checkpoint tidak tersedia."
    if checkpoint_present:
        try:
            cp = json.loads(cp_path.read_text(encoding="utf-8"))
            cp_body = {"seq": cp["seq"], "head_mac": cp["head_mac"], "timestamp_utc": cp["timestamp_utc"]}
            expected_cp_mac = hmac.new(
                hmac_key,
                json.dumps(cp_body, separators=(",", ":"), sort_keys=True).encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            if not hmac.compare_digest(expected_cp_mac, cp.get("checkpoint_mac", "")):
                checkpoint_valid = False
                checkpoint_reason = "Checkpoint audit rusak/dimodifikasi."
            elif len(rows) < cp["seq"]:
                checkpoint_valid = False
                checkpoint_reason = f"Tail truncation terdeteksi: jumlah log ({len(rows)}) lebih kecil dari checkpoint ({cp['seq']})."
            elif cp["seq"] > 0 and dict(rows[cp["seq"] - 1])["current_mac"] != cp["head_mac"]:
                checkpoint_valid = False
                checkpoint_reason = "MAC pada posisi checkpoint tidak cocok."
            else:
                checkpoint_valid = True
                checkpoint_reason = f"Checkpoint valid pada seq {cp['seq']}."
        except Exception as exc:
            checkpoint_valid = False
            checkpoint_reason = f"Gagal membaca checkpoint: {exc}"

    overall_valid = chain_valid and (checkpoint_valid is not False)
    combined_reason = chain_reason if not chain_valid else (checkpoint_reason if checkpoint_valid is False else "OK")
    return {
        "valid": overall_valid,
        "chain_valid": chain_valid,
        "chain_reason": chain_reason,
        "checkpoint_present": checkpoint_present,
        "checkpoint_valid": checkpoint_valid,
        "checkpoint_reason": checkpoint_reason,
        "checked": expected_seq - 1 if not chain_valid else len(rows),
        "broken_seq": broken_seq,
        "head_mac": expected_prev,
        "reason": combined_reason,
    }


def _csv_safe(val: Any) -> str:
    s = str(val if val is not None else "")
    if s and s[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + s
    return s


def export_events(fmt: str = "jsonl") -> str:
    """Ekspor audit log dalam format JSONL atau CSV (dengan mitigasi formula injection)."""
    data = query_events(limit=200, offset=0)
    items = list(reversed(data["items"]))
    if fmt == "csv":
        buf = io.StringIO()
        fieldnames = [
            "seq", "event_id", "timestamp_utc", "request_id", "actor_id", "role",
            "action", "resource", "endpoint", "client_ip", "outcome",
            "reason_code", "policy_id", "details", "key_id", "previous_mac", "current_mac",
        ]
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        for item in items:
            writer.writerow({k: _csv_safe(item.get(k, "")) for k in fieldnames})
        return buf.getvalue()

    return "\n".join(json.dumps(item, separators=(",", ":")) for item in items)

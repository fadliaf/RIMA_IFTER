"""ABAC Policy Engine (Principal, Action, Resource, Context, Decision) for R.I.M.A. IFTER."""
import os
from dataclasses import dataclass
from datetime import datetime, timezone, timedelta
from typing import Optional

JAKARTA_TZ = timezone(timedelta(hours=7))
ALLOWED_LOCAL_PEERS = {"127.0.0.1", "::1", "localhost", "testclient"}


@dataclass
class Principal:
    sub: str
    username: str
    role: str
    authenticated: bool
    auth_time: int = 0


@dataclass
class Action:
    name: str 


@dataclass
class Resource:
    name: str  


@dataclass
class Context:
    client_ip: str
    robot_idle: bool
    simulation_mode: bool
    emergency_latch: bool
    now_utc: Optional[datetime] = None


@dataclass
class Decision:
    allowed: bool
    status_code: int
    policy_id: str
    reason_code: str
    message: str


def _is_within_operational_hours(now_utc: Optional[datetime] = None) -> bool:
    if os.getenv("RIMA_ENFORCE_HOURS", "false").lower() != "true":
        return True
    dt = (now_utc or datetime.now(timezone.utc)).astimezone(JAKARTA_TZ)
    open_h = int(os.getenv("RIMA_OPEN_HOUR", "8"))
    close_h = int(os.getenv("RIMA_CLOSE_HOUR", "17"))
    return open_h <= dt.hour < close_h


def evaluate_policy(principal: Principal, action: Action, resource: Resource, ctx: Context) -> Decision:
    """Evaluasi kebijakan RBAC + ABAC terpusat (deny-by-default untuk aksi sensitif)."""
    # P04: Stop biasa & emergency stop selalu diprioritaskan (tidak terhalang jam/idle)
    if action.name == "stop":
        return Decision(True, 200, "P04", "STOP_ALLOWED", "Penghentian pemutaran diizinkan.")
    if action.name == "emergency_stop":
        if principal.role in ("operator", "admin") and principal.authenticated:
            return Decision(True, 200, "P04", "EMERGENCY_STOP_ALLOWED", "Emergency stop diizinkan.")
        return Decision(False, 401 if not principal.authenticated else 403, "P04", "UNAUTHORIZED_STOP", "Hanya Operator/Admin yang dapat mengaktifkan emergency latch.")

    # P05: Resume setelah emergency stop
    if action.name == "resume":
        if not principal.authenticated:
            return Decision(False, 401, "P05", "AUTH_REQUIRED", "Autentikasi diperlukan untuk resume.")
        if principal.role not in ("operator", "admin"):
            return Decision(False, 403, "P05", "ROLE_DENIED", "Hanya Operator/Admin yang dapat melakukan resume.")
        return Decision(True, 200, "P05", "RESUME_ALLOWED", "Resume diizinkan.")

    # P01 & P07: Konfigurasi port Arduino, MIDI, atau mode simulasi
    if action.name in ("config_write", "midi_write", "ports_read"):
        if not principal.authenticated:
            return Decision(False, 401, "P01", "AUTH_REQUIRED", "Sesi Admin diperlukan.")
        if principal.role != "admin":
            return Decision(False, 403, "P01", "ADMIN_ROLE_REQUIRED", "Akses ditolak: hanya Admin/Teknisi IT.")
        if ctx.client_ip not in ALLOWED_LOCAL_PEERS:
            return Decision(False, 403, "P01", "PEER_NOT_LOCAL", "Konfigurasi hanya diizinkan dari host lokal.")
        if action.name == "config_write" and not ctx.robot_idle:
            return Decision(False, 409, "P01", "ROBOT_BUSY", "Tidak dapat mengubah konfigurasi saat robot/playback aktif.")
        return Decision(True, 200, "P01", "CONFIG_ALLOWED", "Akses konfigurasi diizinkan.")

    # P02: Pengaturan volume operasional
    if action.name == "volume_write":
        if not principal.authenticated:
            return Decision(False, 401, "P02", "AUTH_REQUIRED", "Sesi Operator/Admin diperlukan.")
        if principal.role not in ("operator", "admin"):
            return Decision(False, 403, "P02", "ROLE_DENIED", "Hanya Operator atau Admin yang dapat mengubah volume.")
        return Decision(True, 200, "P02", "VOLUME_ALLOWED", "Perubahan volume diizinkan.")

    # P06: Audit trail read/verify/export
    if action.name in ("audit_read", "audit_verify", "audit_export"):
        if not principal.authenticated:
            return Decision(False, 401, "P06", "AUTH_REQUIRED", "Sesi Admin diperlukan.")
        if principal.role != "admin":
            return Decision(False, 403, "P06", "ADMIN_ROLE_REQUIRED", "Hanya Admin yang dapat mengakses audit trail.")
        return Decision(True, 200, "P06", "AUDIT_ALLOWED", "Akses audit diizinkan.")

    # P03: Pemutaran fisik / fitur publik
    if action.name == "hardware_play":
        if ctx.emergency_latch:
            return Decision(False, 409, "P03", "EMERGENCY_LATCH_ACTIVE", "Sistem dalam kondisi Emergency Stop. Hubungi petugas untuk resume.")
        if not _is_within_operational_hours(ctx.now_utc):
            return Decision(False, 403, "P03", "OUTSIDE_OPERATIONAL_HOURS", "Pemutaran di luar jam operasional museum.")
        return Decision(True, 200, "P03", "PLAY_ALLOWED", "Pemutaran diizinkan.")

    return Decision(False, 403, "DEFAULT_DENY", "UNCLASSIFIED_ACTION", "Aksi tidak terdaftar pada kebijakan keamanan.")

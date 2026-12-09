"""Centralized Hardware Safety Gateway for R.I.M.A. IFTER."""
import os
import threading
from typing import Any, Callable, List, Tuple

from src.security.policies import _is_within_operational_hours

_GATEWAY_LOCK = threading.RLock()
_EMERGENCY_LATCH = False


def is_simulation_locked() -> bool:
    return os.getenv("RIMA_LOCK_SIMULATION", "false").lower() == "true"


def get_emergency_latch() -> bool:
    with _GATEWAY_LOCK:
        return _EMERGENCY_LATCH


def set_emergency_latch(active: bool) -> None:
    global _EMERGENCY_LATCH
    with _GATEWAY_LOCK:
        _EMERGENCY_LATCH = bool(active)


def can_actuate_now() -> Tuple[bool, str]:
    """Periksa kebijakan keselamatan terpusat (emergency latch & jam operasional)."""
    with _GATEWAY_LOCK:
        if _EMERGENCY_LATCH:
            return False, "BLOCKED: Emergency Stop Latch aktif."
        if not _is_within_operational_hours():
            return False, "BLOCKED: Di luar jam operasional museum."
        return True, "OK"


def validate_notes_and_board(notes: List[int], board_id: int) -> Tuple[bool, str]:
    if board_id not in (1, 2, 3):
        return False, f"Board ID {board_id} tidak valid (harus 1, 2, atau 3)."
    if len(notes) > 16:
        return False, "Jumlah nada melebihi batas kanal board (maksimal 16 nada)."
    for n in notes:
        if not isinstance(n, int) or n < 0 or n > 16:
            return False, f"Nomor nada {n} di luar rentang kanal board (0..16)."
    return True, "OK"


def validate_raw_command(command_str: str, board_id: int) -> Tuple[bool, str]:
    """Validasi format perintah raw tanpa mengubah rentang nilai perangkat keras yang belum dikonfirmasi."""
    if board_id not in (1, 3):
        return False, f"Board ID {board_id} tidak valid untuk raw command."
    if not command_str or not command_str.startswith("P"):
        return False, "Hanya perintah kalibrasi durasi 'P<ms>' yang diizinkan."
    try:
        dur = int(command_str[1:])
    except ValueError:
        return False, "Format durasi raw command tidak valid."
    if dur <= 0:
        return False, "Durasi raw command harus bilangan bulat positif."
    return True, "OK"


def guarded_hardware_dispatch(
    notes: List[int],
    board_id: int,
    dispatch_fn: Callable[[List[int], int], dict],
) -> dict:
    """Gerbang tunggal tersinkronisasi sebelum pengiriman sinyal ke Arduino."""
    is_stop_only = len(notes) > 0 and all(n == 0 for n in notes)
    with _GATEWAY_LOCK:
        if not is_stop_only:
            allowed, msg = can_actuate_now()
            if not allowed:
                return {"ok": False, "delivery_status": "blocked", "hardware_dispatched": False, "message": msg}

        ok, msg = validate_notes_and_board(notes, board_id)
        if not ok:
            return {"ok": False, "delivery_status": "blocked", "hardware_dispatched": False, "message": f"BLOCKED: {msg}"}

        return dispatch_fn(notes, board_id)


def guarded_raw_dispatch(
    command_str: str,
    board_id: int,
    dispatch_raw_fn: Callable[[str, int], dict],
) -> dict:
    """Gerbang tunggal tersinkronisasi untuk pengiriman raw command ke Arduino."""
    with _GATEWAY_LOCK:
        allowed, msg = can_actuate_now()
        if not allowed:
            return {"ok": False, "delivery_status": "blocked", "hardware_dispatched": False, "message": msg}
        ok, msg = validate_raw_command(command_str, board_id)
        if not ok:
            return {"ok": False, "delivery_status": "blocked", "hardware_dispatched": False, "message": f"BLOCKED: {msg}"}
        return dispatch_raw_fn(command_str, board_id)

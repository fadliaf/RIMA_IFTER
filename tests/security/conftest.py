import os
import sys
import tempfile
from pathlib import Path
import pytest

# 1. Pastikan root proyek RIMA_IFTER ada di sys.path
PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# 2. Tetapkan environment pengujian SEBELUM mengimpor modul aplikasi (src.api / src.security.*)
_TEST_TEMP_DIR = Path(tempfile.mkdtemp(prefix="rima_ifter_test_"))
os.environ["RIMA_APP_MODE"] = "demo"
os.environ["RIMA_LOCK_SIMULATION"] = "true"
os.environ["RIMA_AES_KEY_B64"] = "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY="
os.environ["RIMA_AUDIT_HMAC_KEY_B64"] = "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA="
os.environ["RIMA_OP1_PASS"] = "TestOp1#2026"
os.environ["RIMA_ADMIN_PASS"] = "TestAdm1#2026"


@pytest.fixture(autouse=True)
def isolate_environment_and_hardware(tmp_path, monkeypatch):
    """
    Mengisolasi seluruh penyimpanan persisten (secure_config.enc, audit.db,
    audit_checkpoint.json, .env), kredensial, serial Arduino, MIDI, mikrofon,
    dan pemutaran audio selama pengujian.
    """
    import src.api as api_module
    from src.hardware_gateway import set_emergency_latch
    from src.security import audit as audit_mod
    from src.security import authentication as auth_mod
    from src.security import encryption as enc_mod

    # Isolasi kredensial & mode simulasi terkunci
    monkeypatch.setenv("RIMA_APP_MODE", "demo")
    monkeypatch.setenv("RIMA_LOCK_SIMULATION", "true")
    monkeypatch.setenv("RIMA_AES_KEY_B64", "MDEyMzQ1Njc4OWFiY2RlZjAxMjM0NTY3ODlhYmNkZWY=")
    monkeypatch.setenv("RIMA_AUDIT_HMAC_KEY_B64", "ZmVkY2JhOTg3NjU0MzIxMGZlZGNiYTk4NzY1NDMyMTA=")
    monkeypatch.setenv("RIMA_OP1_PASS", "TestOp1#2026")
    monkeypatch.setenv("RIMA_ADMIN_PASS", "TestAdm1#2026")
    monkeypatch.setattr(auth_mod, "_USERS_DB", None)

    # Isolasi seluruh file persisten ke tmp_path
    monkeypatch.setattr(enc_mod, "ENV_PATH", tmp_path / ".env.test")
    monkeypatch.setattr(api_module, "SECURE_CONFIG_PATH", tmp_path / "secure_config.enc")
    monkeypatch.setattr(audit_mod, "AUDIT_DB_PATH", tmp_path / "audit.db")
    monkeypatch.setattr(audit_mod, "CHECKPOINT_PATH", tmp_path / "audit_checkpoint.json")

    # Isolasi sesi, rate limiter, emergency latch, dan state playback
    auth_mod.clear_all_sessions()
    auth_mod.rate_limiter.reset()
    set_emergency_latch(False)
    monkeypatch.setattr(api_module, "SIMULATION_MODE", True)
    monkeypatch.setattr(api_module, "song_playback_active", False)
    with api_module.active_midi_notes_lock:
        api_module.active_midi_notes.clear()

    # Blokir serial Arduino fisik secara independen
    if getattr(api_module, "HAS_SERIAL", False) and hasattr(api_module, "serial"):
        def _blocked_serial(*args, **kwargs):
            raise RuntimeError("PHYSICAL SERIAL BLOCKED IN TEST ENVIRONMENT")

        monkeypatch.setattr(api_module.serial, "Serial", _blocked_serial)
    monkeypatch.setattr(api_module, "get_arduino_connection", lambda board_id: None)

    # Blokir MIDI, Mikrofon, dan Pemutaran Audio
    monkeypatch.setattr(api_module, "init_midi", lambda: False)
    monkeypatch.setattr(api_module, "play_local_sound", lambda *args, **kwargs: None)
    if getattr(api_module, "HAS_AI", False) and hasattr(api_module, "sd"):
        def _blocked_mic(*args, **kwargs):
            raise RuntimeError("MICROPHONE ACCESS BLOCKED IN TEST ENVIRONMENT")

        monkeypatch.setattr(api_module.sd, "rec", _blocked_mic)
        monkeypatch.setattr(api_module.sd, "InputStream", _blocked_mic)

    yield
    auth_mod.clear_all_sessions()
    set_emergency_latch(False)

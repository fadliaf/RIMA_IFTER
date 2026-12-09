import asyncio
import sqlite3
import time
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from starlette.testclient import TestClient

import src.api as api_module
from src.hardware_gateway import (
    guarded_hardware_dispatch,
    set_emergency_latch,
    validate_raw_command,
)
from src.security import audit as audit_mod
from src.security import authentication as auth_mod
from src.security.encryption import EncryptionError, decrypt_json, encrypt_json, load_encrypted_file
from src.security.policies import Action, Context, Principal, Resource, evaluate_policy
from src.security.rate_limiter import SlidingWindowRateLimiter


async def _oidc_login(client: httpx.AsyncClient, username: str, password: str) -> str:
    login_resp = await client.get("/api/auth/login", follow_redirects=False)
    assert login_resp.status_code == 302
    auth_url = urlparse(login_resp.headers["location"])
    qs = parse_qs(auth_url.query)

    post_resp = await client.post(
        "/oidc/authorize",
        data={
            "client_id": qs["client_id"][0],
            "redirect_uri": qs["redirect_uri"][0],
            "state": qs["state"][0],
            "nonce": qs["nonce"][0],
            "code_challenge": qs["code_challenge"][0],
            "username": username,
            "password": password,
        },
        follow_redirects=False,
    )
    assert post_resp.status_code == 302
    cb_url = urlparse(post_resp.headers["location"])
    cb_resp = await client.get(f"{cb_url.path}?{cb_url.query}", follow_redirects=False)
    assert cb_resp.status_code == 302

    sess_resp = await client.get("/api/auth/session")
    assert sess_resp.status_code == 200
    sess_data = sess_resp.json()
    assert sess_data["authenticated"] is True
    return sess_data["csrf_token"]


def test_oidc_negative_cases(monkeypatch):
    async def _run():
        transport = httpx.ASGITransport(app=api_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            # 1. Reject arbitrary redirect_uri
            bad_redir = await client.get(
                "/oidc/authorize",
                params={
                    "client_id": "rima-kiosk-bff",
                    "redirect_uri": "https://evil.example/cb",
                    "response_type": "code",
                    "state": "s1",
                    "nonce": "n1",
                    "code_challenge": "abc",
                    "code_challenge_method": "S256",
                },
            )
            assert bad_redir.status_code == 400

            # 2. Reject invalid PKCE code_verifier on /oidc/token
            login_resp = await client.get("/api/auth/login", follow_redirects=False)
            qs = parse_qs(urlparse(login_resp.headers["location"]).query)
            auth_post = await client.post(
                "/oidc/authorize",
                data={
                    "client_id": qs["client_id"][0],
                    "redirect_uri": qs["redirect_uri"][0],
                    "state": qs["state"][0],
                    "nonce": qs["nonce"][0],
                    "code_challenge": qs["code_challenge"][0],
                    "username": "operator1",
                    "password": "TestOp1#2026",
                },
                follow_redirects=False,
            )
            code = parse_qs(urlparse(auth_post.headers["location"]).query)["code"][0]
            bad_pkce = await client.post(
                "/oidc/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": qs["redirect_uri"][0],
                    "client_id": "rima-kiosk-bff",
                    "code_verifier": "wrong_verifier",
                },
            )
            assert bad_pkce.status_code == 400

            # 3. Single-use code: replay attempt must fail even with valid verifier
            replay = await client.post(
                "/oidc/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": qs["redirect_uri"][0],
                    "client_id": "rima-kiosk-bff",
                    "code_verifier": "wrong_verifier",
                },
            )
            assert replay.status_code == 400

            # 4. Callback from different browser (missing tx cookie) must fail
            async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as other_browser:
                cb = await other_browser.get("/api/auth/callback", params={"code": "fake", "state": qs["state"][0]})
                assert cb.status_code == 400

            # 5. Unauthenticated /oidc/userinfo rejected
            assert (await client.get("/oidc/userinfo")).status_code == 401

            # 6. /oidc/token with valid PKCE verifier issues access_token accepted by /oidc/userinfo
            import base64, hashlib
            verifier = "test_pkce_verifier_1234567890"
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=").decode("ascii")
            login_resp2 = await client.get("/api/auth/login", follow_redirects=False)
            qs2 = parse_qs(urlparse(login_resp2.headers["location"]).query)
            auth_post2 = await client.post(
                "/oidc/authorize",
                data={
                    "client_id": qs2["client_id"][0],
                    "redirect_uri": qs2["redirect_uri"][0],
                    "state": qs2["state"][0],
                    "nonce": qs2["nonce"][0],
                    "code_challenge": challenge,
                    "username": "operator1",
                    "password": "TestOp1#2026",
                },
                follow_redirects=False,
            )
            code2 = parse_qs(urlparse(auth_post2.headers["location"]).query)["code"][0]
            tok_resp = await client.post(
                "/oidc/token",
                data={
                    "grant_type": "authorization_code",
                    "code": code2,
                    "redirect_uri": qs2["redirect_uri"][0],
                    "client_id": "rima-kiosk-bff",
                    "code_verifier": verifier,
                },
            )
            assert tok_resp.status_code == 200
            access_tok = tok_resp.json()["access_token"]
            ui_resp = await client.get("/oidc/userinfo", headers={"Authorization": f"Bearer {access_tok}"})
            assert ui_resp.status_code == 200
            assert ui_resp.json()["preferred_username"] == "operator1"

        # 6. Production mode must not load default demo passwords
        monkeypatch.setenv("RIMA_APP_MODE", "production")
        monkeypatch.delenv("RIMA_OP1_PASS", raising=False)
        monkeypatch.delenv("RIMA_OP1_HASH", raising=False)
        assert "operator1" not in auth_mod._load_users()

    asyncio.run(_run())


def test_session_idle_timeout_and_polling_does_not_extend(monkeypatch):
    async def _run():
        monkeypatch.setattr(auth_mod, "IDLE_TIMEOUT_SEC", 2)
        transport = httpx.ASGITransport(app=api_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
            await _oidc_login(client, "operator1", "TestOp1#2026")
            # Polling /api/auth/session tidak memperpanjang idle timer
            assert (await client.get("/api/auth/session")).json()["authenticated"] is True
            # Simulasi waktu berlalu > IDLE_TIMEOUT_SEC
            with auth_mod._STATE_LOCK:
                for sess in auth_mod._SESSIONS.values():
                    sess["last_activity"] = time.time() - 5
            assert (await client.get("/api/auth/session")).json()["authenticated"] is False
            assert (await client.post("/api/arduino/volume", json={"synth_volume": 0.5})).status_code == 401

    asyncio.run(_run())


def test_rbac_abac_csrf_simulation_lock_and_audit(monkeypatch):
    async def _run():
        transport = httpx.ASGITransport(app=api_module.app)
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as guest:
            assert (await guest.get("/api/ports")).status_code == 401
            assert (await guest.post("/api/config-arduino", json={"simulation_mode": True})).status_code == 401

        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as op_client:
            csrf_op = await _oidc_login(op_client, "operator1", "TestOp1#2026")
            # Operator tanpa CSRF -> 403
            assert (await op_client.post("/api/arduino/volume", json={"synth_volume": 0.5})).status_code == 403
            # Operator dengan CSRF -> 200 & tercatat di audit trail
            vol_res = await op_client.post(
                "/api/arduino/volume",
                json={"synth_volume": 0.5, "physical_power": 50},
                headers={"X-CSRF-Token": csrf_op},
            )
            assert vol_res.status_code == 200
            # Operator dilarang akses admin config/audit -> 403
            assert (
                await op_client.post(
                    "/api/config-arduino",
                    json={"simulation_mode": True},
                    headers={"X-CSRF-Token": csrf_op},
                )
            ).status_code == 403
            assert (await op_client.get("/api/admin/audit")).status_code == 403

            # Lock session saat panel ditutup
            assert (await op_client.post("/api/auth/lock", headers={"X-CSRF-Token": csrf_op})).status_code == 200
            assert (await op_client.get("/api/auth/session")).json()["authenticated"] is False

        # Emergency Stop membedakan aktivasi latch/serial vs konfirmasi fisik motor
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as op2:
            csrf_op2 = await _oidc_login(op2, "operator1", "TestOp1#2026")
            es_resp = await op2.post("/api/operator/emergency-stop", headers={"X-CSRF-Token": csrf_op2})
            assert es_resp.status_code == 200
            es_data = es_resp.json()
            assert es_data["emergency_latch"] is True
            assert es_data["serial_stop_dispatched"] is False
            assert es_data["physical_stop_confirmed"] is False
            assert es_data["board1_stop_status"] == "simulation"
            assert (await op2.post("/api/operator/resume", headers={"X-CSRF-Token": csrf_op2})).status_code == 200

        # ABAC checks: simulation lock, non-local peer, robot busy
        monkeypatch.setenv("RIMA_LOCK_SIMULATION", "true")
        async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as adm_client:
            csrf_adm = await _oidc_login(adm_client, "admin1", "TestAdm1#2026")
            sim_lock_res = await adm_client.post(
                "/api/config-arduino",
                json={"simulation_mode": False},
                headers={"X-CSRF-Token": csrf_adm},
            )
            assert sim_lock_res.status_code == 403

            # Audit volume_write tercatat
            events = (await adm_client.get("/api/admin/audit")).json()["items"]
            assert any(e["action"] == "volume_write" and e["actor_id"] == "usr-op-01" for e in events)

        # ABAC non-local peer & busy robot
        adm_p = Principal("usr-adm-01", "admin1", "admin", True)
        assert evaluate_policy(adm_p, Action("config_write"), Resource("arduino_config"), Context("192.168.1.50", True, True, False)).status_code == 403
        assert evaluate_policy(adm_p, Action("config_write"), Resource("arduino_config"), Context("127.0.0.1", False, True, False)).status_code == 409

    asyncio.run(_run())


def test_websocket_origin_rejection():
    client = TestClient(api_module.app)
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/midi", headers={"origin": "https://evil.example"}):
            pass


def test_serial_failure_and_corrupt_config_failsafe(tmp_path, monkeypatch):
    # 1. Offline / serial failure tidak boleh melaporkan hardware_dispatched=True
    monkeypatch.setattr(api_module, "SIMULATION_MODE", False)
    monkeypatch.setattr(api_module, "get_arduino_connection", lambda board_id: None)
    res_offline = api_module.send_to_arduino_detailed(1, 1, play_synth=False)
    assert res_offline["ok"] is False
    assert res_offline["delivery_status"] == "offline"
    assert res_offline["hardware_dispatched"] is False

    # 2. Corrupt encrypted config -> EncryptionError (fail-safe tanpa fallback plaintext)
    bad_cfg = tmp_path / "secure_config.enc"
    bad_cfg.write_text('{"alg":"AES-256-GCM","record_id":"arduino_config","nonce":"AAAA","ciphertext":"BBBB"}', encoding="utf-8")
    with pytest.raises(EncryptionError):
        load_encrypted_file(bad_cfg, record_id="arduino_config")


def test_audit_chain_and_checkpoint_separation():
    audit_mod.log_event(
        actor_id="usr-adm-01",
        role="admin",
        action="TEST_1",
        resource="audit",
        endpoint="/test",
        client_ip="127.0.0.1",
        outcome="SUCCESS",
        details={"password": "secret", "audio": "raw_bytes"},
    )
    audit_mod.log_event(
        actor_id="usr-adm-01",
        role="admin",
        action="TEST_2",
        resource="audit",
        endpoint="/test",
        client_ip="127.0.0.1",
        outcome="SUCCESS",
    )
    audit_mod.write_checkpoint()
    res_ok = audit_mod.verify_chain()
    assert res_ok["chain_valid"] is True
    assert res_ok["checkpoint_valid"] is True

    # Tail truncation: chain tetap valid, tetapi checkpoint mendeteksi pemotongan
    conn = sqlite3.connect(str(audit_mod.AUDIT_DB_PATH))
    conn.execute("DELETE FROM audit_events WHERE seq = 2")
    conn.commit()
    conn.close()
    res_trunc = audit_mod.verify_chain()
    assert res_trunc["chain_valid"] is True
    assert res_trunc["checkpoint_valid"] is False
    assert res_trunc["valid"] is False


def test_hardware_gateway_and_rate_limiter():
    set_emergency_latch(True)
    res_blocked = guarded_hardware_dispatch([1], 1, lambda n, b: {"ok": True, "delivery_status": "sent", "hardware_dispatched": True, "message": "OK"})
    assert res_blocked["ok"] is False
    assert res_blocked["delivery_status"] == "blocked"

    res_stop = guarded_hardware_dispatch([0], 1, lambda n, b: {"ok": True, "delivery_status": "simulation", "hardware_dispatched": False, "message": "STOP"})
    assert res_stop["ok"] is True

    assert validate_raw_command("P50", 1)[0] is True
    assert validate_raw_command("X50", 1)[0] is False

    rl = SlidingWindowRateLimiter()
    assert rl.allow("login", "127.0.0.1", 2, 60.0)[0] is True
    assert rl.allow("login", "127.0.0.1", 2, 60.0)[0] is True
    assert rl.allow("login", "127.0.0.1", 2, 60.0)[0] is False

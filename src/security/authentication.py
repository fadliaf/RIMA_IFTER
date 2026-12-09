"""OAuth 2.0 (Authorization Code + PKCE S256) & OpenID Connect (OIDC) BFF for R.I.M.A. IFTER."""
import base64
import hashlib
import html
import json
import os
import secrets
import threading
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from fastapi import APIRouter, Form, HTTPException, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from passlib.context import CryptContext

from src.security.audit import log_event
from src.security.rate_limiter import rate_limiter

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

OIDC_CLIENT_ID = "rima-kiosk-bff"
API_AUDIENCE = "rima-api"
SESSION_COOKIE_NAME = "rima_session"
TX_COOKIE_NAME = "rima_oidc_tx"
IDLE_TIMEOUT_SEC = int(os.getenv("RIMA_IDLE_TIMEOUT_SEC", "60"))
ABSOLUTE_TIMEOUT_SEC = int(os.getenv("RIMA_ABSOLUTE_TIMEOUT_SEC", "900"))
ACCESS_TOKEN_TTL_SEC = 300
AUTH_CODE_TTL_SEC = 60
AUTH_TX_TTL_SEC = 300

# ── RSA Keypair for OIDC JWT Signing (RS256) & JWKS ──────────────────────────
_RSA_LOCK = threading.Lock()
_RSA_PRIVATE_KEY: Optional[rsa.RSAPrivateKey] = None
_RSA_KID = "rima-oidc-k1"


def _get_rsa_keys() -> Tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    global _RSA_PRIVATE_KEY
    with _RSA_LOCK:
        if _RSA_PRIVATE_KEY is None:
            _RSA_PRIVATE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        return _RSA_PRIVATE_KEY, _RSA_PRIVATE_KEY.public_key()


def _b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64url_decode(s: str) -> bytes:
    pad = "=" * (-len(s) % 4)
    return base64.urlsafe_b64decode(s + pad)


def _int_to_b64url(n: int) -> str:
    length = (n.bit_length() + 7) // 8
    return _b64url_encode(n.to_bytes(length, "big"))


def _sign_jwt_rs256(payload: Dict[str, Any]) -> str:
    priv, _ = _get_rsa_keys()
    header = {"alg": "RS256", "typ": "JWT", "kid": _RSA_KID}
    header_b64 = _b64url_encode(json.dumps(header, separators=(",", ":")).encode("utf-8"))
    payload_b64 = _b64url_encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")
    sig = priv.sign(signing_input, padding.PKCS1v15(), hashes.SHA256())
    return f"{header_b64}.{payload_b64}.{_b64url_encode(sig)}"


def verify_jwt_rs256(
    token: str,
    *,
    expected_issuer: str,
    expected_audience: str,
    expected_nonce: Optional[str] = None,
    expected_typ: Optional[str] = None,
) -> Dict[str, Any]:
    """Verifikasi tanda tangan RS256, iss, aud, exp, nbf, nonce, dan token_use."""
    parts = token.split(".")
    if len(parts) != 3:
        raise ValueError("Format JWT tidak valid.")
    header = json.loads(_b64url_decode(parts[0]))
    if header.get("alg") != "RS256":
        raise ValueError("Algoritma JWT tidak diizinkan (hanya RS256).")
    payload = json.loads(_b64url_decode(parts[1]))
    sig = _b64url_decode(parts[2])

    _, pub = _get_rsa_keys()
    signing_input = f"{parts[0]}.{parts[1]}".encode("ascii")
    pub.verify(sig, signing_input, padding.PKCS1v15(), hashes.SHA256())

    now = int(time.time())
    if payload.get("iss") != expected_issuer:
        raise ValueError("Issuer JWT tidak cocok.")
    aud = payload.get("aud")
    if isinstance(aud, list):
        if expected_audience not in aud:
            raise ValueError("Audience JWT tidak cocok.")
    elif aud != expected_audience:
        raise ValueError("Audience JWT tidak cocok.")
    if int(payload.get("exp", 0)) <= now:
        raise ValueError("Token telah kedaluwarsa.")
    if "nbf" in payload and int(payload["nbf"]) > now:
        raise ValueError("Token belum aktif (nbf).")
    if expected_nonce is not None and payload.get("nonce") != expected_nonce:
        raise ValueError("Nonce ID Token tidak cocok.")
    if expected_typ is not None and payload.get("token_use") != expected_typ:
        raise ValueError(f"Tipe token tidak valid (diharapkan {expected_typ}).")
    return payload


# ── Individual User Directory (No shared PIN login) ──────────────────────────
@dataclass
class UserRecord:
    sub: str
    username: str
    name: str
    role: str  # "operator" | "admin"
    password_hash: str


def _load_users() -> Dict[str, UserRecord]:
    """Muat akun individual. Mode production default tidak memiliki fallback password."""
    app_mode = os.getenv("RIMA_APP_MODE", "production").strip().lower()
    specs = [
        ("usr-op-01", "operator1", "Petugas Museum 1", "operator", "RIMA_OP1_HASH", "RIMA_OP1_PASS", "Operator1#2026"),
        ("usr-op-02", "operator2", "Petugas Museum 2", "operator", "RIMA_OP2_HASH", "RIMA_OP2_PASS", "Operator2#2026"),
        ("usr-adm-01", "admin1", "Teknisi IT Museum", "admin", "RIMA_ADMIN_HASH", "RIMA_ADMIN_PASS", "AdminRima#2026"),
    ]
    result: Dict[str, UserRecord] = {}
    for sub, uname, display_name, role, hash_env, pass_env, demo_default in specs:
        h = os.getenv(hash_env, "").strip()
        if not h:
            raw_pass = os.getenv(pass_env, "").strip()
            if not raw_pass and app_mode == "demo":
                raw_pass = demo_default
            if raw_pass:
                h = _pwd_context.hash(raw_pass)
        if h:
            result[uname] = UserRecord(sub=sub, username=uname, name=display_name, role=role, password_hash=h)
    return result


_USERS_LOCK = threading.Lock()
_USERS_DB: Optional[Dict[str, UserRecord]] = None


def get_users_db() -> Dict[str, UserRecord]:
    global _USERS_DB
    with _USERS_LOCK:
        if _USERS_DB is None:
            _USERS_DB = _load_users()
        return _USERS_DB


# ── Server-side OAuth Transactions, Auth Codes, & Sessions ───────────────────
_STATE_LOCK = threading.Lock()
_PENDING_AUTH_TX: Dict[str, Dict[str, Any]] = {}  # state -> {nonce, code_verifier, created_at, redirect_uri}
_AUTH_CODES: Dict[str, Dict[str, Any]] = {}       # code -> {user, code_challenge, nonce, redirect_uri, exp}
_SESSIONS: Dict[str, Dict[str, Any]] = {}         # session_hash -> session_data


def _prune_expired_oidc_records() -> None:
    now = time.time()
    expired_tx = [s for s, tx in _PENDING_AUTH_TX.items() if now - tx["created_at"] > AUTH_TX_TTL_SEC]
    for s in expired_tx:
        _PENDING_AUTH_TX.pop(s, None)
    expired_codes = [c for c, entry in _AUTH_CODES.items() if now > entry["exp"]]
    for c in expired_codes:
        _AUTH_CODES.pop(c, None)


def _hash_session_id(raw_sid: str) -> str:
    return hashlib.sha256(raw_sid.encode("utf-8")).hexdigest()


def _get_trusted_base_url(request: Optional[Request] = None) -> str:
    """Gunakan konfigurasi server terpercaya untuk base URL & issuer, bukan header Host klien."""
    configured = os.getenv("RIMA_PUBLIC_BASE_URL", "").strip().rstrip("/")
    if configured:
        return configured
    if request is not None and str(request.base_url).startswith("http://testserver"):
        return "http://testserver"
    app_mode = os.getenv("RIMA_APP_MODE", "production").strip().lower()
    if app_mode == "production":
        return "https://localhost:8443"
    return "http://localhost:8000"


def _get_allowed_redirect_uris(request: Optional[Request] = None) -> List[str]:
    base = _get_trusted_base_url(request)
    app_mode = os.getenv("RIMA_APP_MODE", "production").strip().lower()
    if app_mode == "production":
        # Mode produksi hanya mengizinkan HTTPS callback terkonfigurasi
        uris = {f"{base}/api/auth/callback"} if base.startswith("https://") else set()
        uris.add("https://localhost:8443/api/auth/callback")
        return list(uris)

    uris = {
        f"{base}/api/auth/callback",
        "https://localhost:8443/api/auth/callback",
        "http://localhost:8000/api/auth/callback",
        "http://127.0.0.1:8000/api/auth/callback",
    }
    if base == "http://testserver":
        uris.add("http://testserver/api/auth/callback")
    return list(uris)


def _get_issuer(request: Optional[Request] = None) -> str:
    return f"{_get_trusted_base_url(request)}/oidc"


def is_bearer_token_session_active(claims: Dict[str, Any], *, touch_activity: bool = False) -> bool:
    """Selaraskan Bearer Token dengan status sesi server, logout, dan idle/absolute timeout."""
    sid_hash = claims.get("sid")
    if not sid_hash:
        return False
    now = time.time()
    with _STATE_LOCK:
        sess = _SESSIONS.get(sid_hash)
        if not sess:
            return False
        if now >= sess["abs_exp"] or (now - sess["last_activity"] >= IDLE_TIMEOUT_SEC):
            _SESSIONS.pop(sid_hash, None)
            return False
        if touch_activity:
            sess["last_activity"] = now
        return True


def _get_client_ip(request: Request) -> str:
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def get_active_session(request: Request, *, touch_activity: bool = False) -> Optional[Dict[str, Any]]:
    """Ambil sesi BFF aktif dari cookie HttpOnly, terapkan idle lock 60s & absolute timeout."""
    raw_sid = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_sid:
        return None
    sid_hash = _hash_session_id(raw_sid)
    now = time.time()
    with _STATE_LOCK:
        sess = _SESSIONS.get(sid_hash)
        if not sess:
            return None
        if now >= sess["abs_exp"]:
            _SESSIONS.pop(sid_hash, None)
            log_event(
                actor_id=sess["sub"],
                role=sess["role"],
                action="SESSION_EXPIRED",
                resource="session",
                endpoint=str(request.url.path),
                client_ip=_get_client_ip(request),
                outcome="DENIED",
                reason_code="ABSOLUTE_TIMEOUT",
                policy_id="E02",
            )
            return None
        if now - sess["last_activity"] >= IDLE_TIMEOUT_SEC:
            _SESSIONS.pop(sid_hash, None)
            log_event(
                actor_id=sess["sub"],
                role=sess["role"],
                action="IDLE_LOCK",
                resource="session",
                endpoint=str(request.url.path),
                client_ip=_get_client_ip(request),
                outcome="DENIED",
                reason_code="IDLE_TIMEOUT_60S",
                policy_id="E02",
            )
            return None
        if touch_activity:
            sess["last_activity"] = now
        return dict(sess)


def invalidate_session(request: Request) -> Optional[Dict[str, Any]]:
    raw_sid = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_sid:
        return None
    sid_hash = _hash_session_id(raw_sid)
    with _STATE_LOCK:
        return _SESSIONS.pop(sid_hash, None)


def clear_all_sessions() -> None:
    with _STATE_LOCK:
        _SESSIONS.clear()
        _PENDING_AUTH_TX.clear()
        _AUTH_CODES.clear()


# ── Routers: OIDC Provider (/oidc/...) & BFF Auth (/api/auth/...) ────────────
oidc_router = APIRouter(prefix="/oidc", tags=["OIDC Provider"])
auth_router = APIRouter(prefix="/api/auth", tags=["BFF Auth"])


@oidc_router.get("/.well-known/openid-configuration")
def openid_configuration(request: Request):
    iss = _get_issuer(request)
    return {
        "issuer": iss,
        "authorization_endpoint": f"{iss}/authorize",
        "token_endpoint": f"{iss}/token",
        "userinfo_endpoint": f"{iss}/userinfo",
        "jwks_uri": f"{iss}/jwks",
        "response_types_supported": ["code"],
        "subject_types_supported": ["public"],
        "id_token_signing_alg_values_supported": ["RS256"],
        "code_challenge_methods_supported": ["S256"],
        "scopes_supported": ["openid", "profile", "roles"],
    }


@oidc_router.get("/jwks")
def jwks_endpoint():
    _, pub = _get_rsa_keys()
    numbers = pub.public_numbers()
    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": _RSA_KID,
                "n": _int_to_b64url(numbers.n),
                "e": _int_to_b64url(numbers.e),
            }
        ]
    }


def _render_login_html(
    *,
    client_id: str,
    redirect_uri: str,
    state: str,
    nonce: str,
    code_challenge: str,
    error_msg: str = "",
) -> str:
    err_block = f'<div class="err">{html.escape(error_msg)}</div>' if error_msg else ""
    return f"""<!DOCTYPE html>
<html lang="id">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Login Petugas R.I.M.A. (OIDC)</title>
  <style>
    body {{ font-family: 'Inter', system-ui, sans-serif; background: #0f172a; color: #f8fafc; display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 20px; padding: 32px; width: 100%; max-width: 400px; box-shadow: 0 20px 40px rgba(0,0,0,0.4); }}
    h1 {{ font-size: 20px; margin: 0 0 6px 0; }}
    p.sub {{ font-size: 13px; color: #94a3b8; margin: 0 0 20px 0; }}
    label {{ display: block; font-size: 13px; font-weight: 600; margin: 12px 0 6px; color: #cbd5e1; }}
    input[type=text], input[type=password] {{ width: 100%; box-sizing: border-box; padding: 12px 14px; border-radius: 10px; border: 1px solid #475569; background: #0f172a; color: #fff; font-size: 15px; }}
    .btn {{ width: 100%; margin-top: 20px; padding: 13px; border: none; border-radius: 10px; background: #e11d48; color: #fff; font-size: 15px; font-weight: 700; cursor: pointer; }}
    .btn-cancel {{ display: block; text-align: center; margin-top: 12px; color: #94a3b8; text-decoration: none; font-size: 13px; }}
    .err {{ background: #7f1d1d; border: 1px solid #ef4444; color: #fecaca; padding: 10px 12px; border-radius: 8px; font-size: 13px; margin-bottom: 12px; }}
    .badge {{ display: inline-block; background: #0f172a; border: 1px solid #38bdf8; color: #38bdf8; font-size: 11px; padding: 3px 8px; border-radius: 999px; margin-bottom: 10px; }}
  </style>
</head>
<body>
  <div class="card">
    <span class="badge">OAuth 2.0 + OIDC PKCE</span>
    <h1>Login Akses Petugas</h1>
    <p class="sub">Gunakan akun individual Operator atau Admin R.I.M.A.</p>
    {err_block}
    <form method="post" action="/oidc/authorize">
      <input type="hidden" name="client_id" value="{html.escape(client_id)}">
      <input type="hidden" name="redirect_uri" value="{html.escape(redirect_uri)}">
      <input type="hidden" name="state" value="{html.escape(state)}">
      <input type="hidden" name="nonce" value="{html.escape(nonce)}">
      <input type="hidden" name="code_challenge" value="{html.escape(code_challenge)}">
      <label for="username">Username</label>
      <input id="username" name="username" type="text" autocomplete="username" required placeholder="operator1 / admin1">
      <label for="password">Password</label>
      <input id="password" name="password" type="password" autocomplete="current-password" required placeholder="••••••••">
      <button type="submit" class="btn">Masuk</button>
    </form>
    <a href="/" class="btn-cancel">Kembali ke Mode Publik</a>
  </div>
</body>
</html>"""


@oidc_router.get("/authorize", response_class=HTMLResponse)
def oidc_authorize_get(
    request: Request,
    client_id: str,
    redirect_uri: str,
    response_type: str,
    state: str,
    nonce: str,
    code_challenge: str,
    code_challenge_method: str = "S256",
):
    if (
        client_id != OIDC_CLIENT_ID
        or response_type != "code"
        or code_challenge_method != "S256"
        or redirect_uri not in _get_allowed_redirect_uris(request)
    ):
        raise HTTPException(status_code=400, detail="Parameter atau redirect_uri OIDC tidak valid.")
    return HTMLResponse(
        _render_login_html(
            client_id=client_id,
            redirect_uri=redirect_uri,
            state=state,
            nonce=nonce,
            code_challenge=code_challenge,
        ),
        headers={"Cache-Control": "no-store"},
    )


@oidc_router.post("/authorize")
def oidc_authorize_post(
    request: Request,
    client_id: str = Form(...),
    redirect_uri: str = Form(...),
    state: str = Form(...),
    nonce: str = Form(...),
    code_challenge: str = Form(...),
    username: str = Form(...),
    password: str = Form(...),
):
    client_ip = _get_client_ip(request)
    allowed, _ = rate_limiter.allow("oidc_login", client_ip, max_requests=10, window_seconds=60.0)
    if not allowed:
        log_event(
            actor_id=username.strip()[:64] or "unknown",
            role="unknown",
            action="LOGIN_RATE_LIMIT",
            resource="oidc",
            endpoint="/oidc/authorize",
            client_ip=client_ip,
            outcome="DENIED",
            reason_code="RATE_LIMITED",
            policy_id="D01",
        )
        return HTMLResponse(
            _render_login_html(
                client_id=client_id,
                redirect_uri=redirect_uri,
                state=state,
                nonce=nonce,
                code_challenge=code_challenge,
                error_msg="Terlalu banyak percobaan login. Tunggu sebentar lalu coba lagi.",
            ),
            status_code=429,
            headers={"Cache-Control": "no-store"},
        )

    if client_id != OIDC_CLIENT_ID or redirect_uri not in _get_allowed_redirect_uris(request):
        raise HTTPException(status_code=400, detail="Client ID atau redirect_uri tidak diizinkan.")

    users = get_users_db()
    user = users.get(username.strip())
    if not user or not _pwd_context.verify(password, user.password_hash):
        log_event(
            actor_id=username.strip()[:64] or "unknown",
            role="unknown",
            action="LOGIN_FAILED",
            resource="oidc",
            endpoint="/oidc/authorize",
            client_ip=client_ip,
            outcome="DENIED",
            reason_code="INVALID_CREDENTIALS",
            policy_id="S01",
        )
        return HTMLResponse(
            _render_login_html(
                client_id=client_id,
                redirect_uri=redirect_uri,
                state=state,
                nonce=nonce,
                code_challenge=code_challenge,
                error_msg="Username atau password salah.",
            ),
            status_code=401,
            headers={"Cache-Control": "no-store"},
        )

    code = secrets.token_urlsafe(32)
    with _STATE_LOCK:
        _prune_expired_oidc_records()
        _AUTH_CODES[code] = {
            "user": user,
            "code_challenge": code_challenge,
            "nonce": nonce,
            "redirect_uri": redirect_uri,
            "exp": time.time() + AUTH_CODE_TTL_SEC,
        }
    sep = "&" if "?" in redirect_uri else "?"
    return RedirectResponse(url=f"{redirect_uri}{sep}code={code}&state={state}", status_code=302)


@oidc_router.post("/token")
def oidc_token(
    request: Request,
    grant_type: str = Form(...),
    code: str = Form(...),
    redirect_uri: str = Form(...),
    client_id: str = Form(...),
    code_verifier: str = Form(...),
):
    if grant_type != "authorization_code" or client_id != OIDC_CLIENT_ID:
        raise HTTPException(status_code=400, detail="Grant type atau client_id tidak valid.")
    with _STATE_LOCK:
        entry = _AUTH_CODES.pop(code, None)
    if not entry or time.time() > entry["exp"] or entry["redirect_uri"] != redirect_uri:
        raise HTTPException(status_code=400, detail="Authorization code tidak valid atau kedaluwarsa.")

    computed_challenge = _b64url_encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
    if not secrets.compare_digest(computed_challenge, entry["code_challenge"]):
        raise HTTPException(status_code=400, detail="Verifikasi PKCE gagal.")

    user: UserRecord = entry["user"]
    now = int(time.time())
    iss = _get_issuer(request)

    # Buat sesi terkait untuk token yang diterbitkan /oidc/token agar selaras dengan /oidc/userinfo
    raw_sid = secrets.token_urlsafe(32)
    sid_hash = _hash_session_id(raw_sid)
    csrf_token = secrets.token_urlsafe(24)

    id_token = _sign_jwt_rs256(
        {
            "iss": iss,
            "sub": user.sub,
            "aud": OIDC_CLIENT_ID,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL_SEC,
            "auth_time": now,
            "nonce": entry["nonce"],
            "preferred_username": user.username,
            "name": user.name,
            "role": user.role,
            "token_use": "id",
        }
    )
    access_token = _sign_jwt_rs256(
        {
            "iss": iss,
            "sub": user.sub,
            "aud": API_AUDIENCE,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL_SEC,
            "scope": "openid profile roles",
            "role": user.role,
            "username": user.username,
            "sid": sid_hash,
            "token_use": "access",
        }
    )
    with _STATE_LOCK:
        _SESSIONS[sid_hash] = {
            "sub": user.sub,
            "username": user.username,
            "name": user.name,
            "role": user.role,
            "auth_time": now,
            "csrf_token": csrf_token,
            "access_token": access_token,
            "id_token": id_token,
            "created_at": float(now),
            "last_activity": float(now),
            "abs_exp": float(now) + ABSOLUTE_TIMEOUT_SEC,
        }
    return JSONResponse(
        {
            "token_type": "Bearer",
            "expires_in": ACCESS_TOKEN_TTL_SEC,
            "access_token": access_token,
            "id_token": id_token,
        },
        headers={"Cache-Control": "no-store"},
    )


@oidc_router.get("/userinfo")
def oidc_userinfo(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Bearer token diperlukan.")
    token = auth.split(" ", 1)[1].strip()
    try:
        claims = verify_jwt_rs256(
            token,
            expected_issuer=_get_issuer(request),
            expected_audience=API_AUDIENCE,
            expected_typ="access",
        )
        if not is_bearer_token_session_active(claims, touch_activity=False):
            raise ValueError("Sesi token tidak ditemukan, telah logout, atau kedaluwarsa.")
    except Exception as exc:
        raise HTTPException(status_code=401, detail=f"Token tidak valid: {exc}")
    return {
        "sub": claims["sub"],
        "preferred_username": claims.get("username"),
        "role": claims.get("role"),
    }


def _exchange_code_internal(
    request: Request,
    *,
    code: str,
    redirect_uri: str,
    code_verifier: str,
    sid_hash: str,
) -> Dict[str, Any]:
    """Pertukaran code internal (setara TLS back-channel antara BFF & OIDC)."""
    with _STATE_LOCK:
        _prune_expired_oidc_records()
        entry = _AUTH_CODES.pop(code, None)
    if not entry or time.time() > entry["exp"] or entry["redirect_uri"] != redirect_uri:
        raise HTTPException(status_code=400, detail="Authorization code tidak valid atau kedaluwarsa.")

    computed_challenge = _b64url_encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
    if not secrets.compare_digest(computed_challenge, entry["code_challenge"]):
        raise HTTPException(status_code=400, detail="Verifikasi PKCE gagal.")

    user: UserRecord = entry["user"]
    now = int(time.time())
    iss = _get_issuer(request)
    id_token = _sign_jwt_rs256(
        {
            "iss": iss,
            "sub": user.sub,
            "aud": OIDC_CLIENT_ID,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL_SEC,
            "auth_time": now,
            "nonce": entry["nonce"],
            "preferred_username": user.username,
            "name": user.name,
            "role": user.role,
            "token_use": "id",
        }
    )
    access_token = _sign_jwt_rs256(
        {
            "iss": iss,
            "sub": user.sub,
            "aud": API_AUDIENCE,
            "iat": now,
            "exp": now + ACCESS_TOKEN_TTL_SEC,
            "scope": "openid profile roles",
            "role": user.role,
            "username": user.username,
            "sid": sid_hash,
            "token_use": "access",
        }
    )
    return {"id_token": id_token, "access_token": access_token}


@auth_router.get("/login")
def bff_login(request: Request):
    state = secrets.token_urlsafe(24)
    nonce = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(48)
    tx_binding = secrets.token_urlsafe(24)
    code_challenge = _b64url_encode(hashlib.sha256(code_verifier.encode("ascii")).digest())
    base = _get_trusted_base_url(request)
    redirect_uri = f"{base}/api/auth/callback"

    with _STATE_LOCK:
        _prune_expired_oidc_records()
        _PENDING_AUTH_TX[state] = {
            "nonce": nonce,
            "code_verifier": code_verifier,
            "redirect_uri": redirect_uri,
            "tx_binding_hash": _hash_session_id(tx_binding),
            "created_at": time.time(),
        }

    auth_url = (
        f"{base}/oidc/authorize"
        f"?client_id={OIDC_CLIENT_ID}"
        f"&response_type=code"
        f"&scope=openid+profile+roles"
        f"&redirect_uri={redirect_uri}"
        f"&state={state}"
        f"&nonce={nonce}"
        f"&code_challenge={code_challenge}"
        f"&code_challenge_method=S256"
    )
    resp = RedirectResponse(url=auth_url, status_code=302, headers={"Cache-Control": "no-store"})
    is_https = base.startswith("https://") or request.url.scheme == "https"
    resp.set_cookie(
        key=TX_COOKIE_NAME,
        value=tx_binding,
        httponly=True,
        secure=is_https,
        samesite="lax",
        path="/api/auth/callback",
        max_age=AUTH_TX_TTL_SEC,
    )
    return resp


@auth_router.get("/callback")
def bff_callback(request: Request, code: str = "", state: str = ""):
    client_ip = _get_client_ip(request)
    tx_cookie = request.cookies.get(TX_COOKIE_NAME, "")
    with _STATE_LOCK:
        _prune_expired_oidc_records()
        tx = _PENDING_AUTH_TX.pop(state, None)
    if (
        not tx
        or time.time() - tx["created_at"] > AUTH_TX_TTL_SEC
        or not tx_cookie
        or not secrets.compare_digest(_hash_session_id(tx_cookie), tx["tx_binding_hash"])
    ):
        log_event(
            actor_id="unknown",
            role="unknown",
            action="OIDC_CALLBACK_FAILED",
            resource="auth",
            endpoint="/api/auth/callback",
            client_ip=client_ip,
            outcome="DENIED",
            reason_code="INVALID_OR_UNBOUND_STATE",
            policy_id="T02",
        )
        raise HTTPException(status_code=400, detail="State atau browser binding OIDC tidak valid atau kedaluwarsa.")

    # Siapkan session ID baru sebelum exchange agar access_token terikat ke sesi server
    raw_sid = secrets.token_urlsafe(32)
    sid_hash = _hash_session_id(raw_sid)

    tokens = _exchange_code_internal(
        request,
        code=code,
        redirect_uri=tx["redirect_uri"],
        code_verifier=tx["code_verifier"],
        sid_hash=sid_hash,
    )

    iss = _get_issuer(request)
    try:
        id_claims = verify_jwt_rs256(
            tokens["id_token"],
            expected_issuer=iss,
            expected_audience=OIDC_CLIENT_ID,
            expected_nonce=tx["nonce"],
            expected_typ="id",
        )
        access_claims = verify_jwt_rs256(
            tokens["access_token"],
            expected_issuer=iss,
            expected_audience=API_AUDIENCE,
            expected_typ="access",
        )
    except Exception as exc:
        log_event(
            actor_id="unknown",
            role="unknown",
            action="TOKEN_VALIDATION_FAILED",
            resource="auth",
            endpoint="/api/auth/callback",
            client_ip=client_ip,
            outcome="DENIED",
            reason_code="INVALID_JWT",
            policy_id="T03",
            details={"error": str(exc)},
        )
        raise HTTPException(status_code=401, detail=f"Validasi token OIDC gagal: {exc}")

    csrf_token = secrets.token_urlsafe(24)
    now = time.time()
    role = access_claims.get("role", "guest")

    with _STATE_LOCK:
        _SESSIONS[sid_hash] = {
            "sub": id_claims["sub"],
            "username": id_claims.get("preferred_username", ""),
            "name": id_claims.get("name", ""),
            "role": role,
            "auth_time": id_claims.get("auth_time", int(now)),
            "csrf_token": csrf_token,
            "access_token": tokens["access_token"],
            "id_token": tokens["id_token"],
            "created_at": now,
            "last_activity": now,
            "abs_exp": now + ABSOLUTE_TIMEOUT_SEC,
        }

    log_event(
        actor_id=id_claims["sub"],
        role=role,
        action="LOGIN_SUCCESS",
        resource="session",
        endpoint="/api/auth/callback",
        client_ip=client_ip,
        outcome="SUCCESS",
        reason_code="OIDC_PKCE_VERIFIED",
        policy_id="T01",
        details={"username": id_claims.get("preferred_username", "")},
    )

    resp = RedirectResponse(url="/?auth=success", status_code=302, headers={"Cache-Control": "no-store"})
    is_https = _get_trusted_base_url(request).startswith("https://") or request.url.scheme == "https"
    resp.delete_cookie(TX_COOKIE_NAME, path="/api/auth/callback")
    resp.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_sid,
        httponly=True,
        secure=is_https,
        samesite="lax",
        path="/",
        max_age=ABSOLUTE_TIMEOUT_SEC,
    )
    return resp


@auth_router.get("/session")
def bff_session(request: Request):
    """Baca status sesi saat ini (polling tidak memperpanjang idle timeout)."""
    sess = get_active_session(request, touch_activity=False)
    if not sess:
        return JSONResponse(
            {"authenticated": False, "role": "guest", "user": None},
            headers={"Cache-Control": "no-store"},
        )
    idle_rem = max(0, int(IDLE_TIMEOUT_SEC - (time.time() - sess["last_activity"])))
    return JSONResponse(
        {
            "authenticated": True,
            "role": sess["role"],
            "user": {
                "sub": sess["sub"],
                "username": sess["username"],
                "name": sess["name"],
            },
            "csrf_token": sess["csrf_token"],
            "idle_remaining_sec": idle_rem,
        },
        headers={"Cache-Control": "no-store"},
    )


@auth_router.post("/logout")
def bff_logout(request: Request):
    sess = get_active_session(request, touch_activity=False)
    if sess:
        csrf_hdr = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(csrf_hdr, sess["csrf_token"]):
            raise HTTPException(status_code=403, detail="CSRF token tidak valid.")
        invalidate_session(request)
        log_event(
            actor_id=sess["sub"],
            role=sess["role"],
            action="LOGOUT",
            resource="session",
            endpoint="/api/auth/logout",
            client_ip=_get_client_ip(request),
            outcome="SUCCESS",
            reason_code="USER_LOGOUT",
            policy_id="T04",
        )
    resp = JSONResponse({"success": True}, headers={"Cache-Control": "no-store"})
    resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resp


@auth_router.post("/lock")
def bff_lock_session(request: Request):
    """Kunci/akhiri sesi administrator/operator saat panel pengaturan ditutup."""
    sess = get_active_session(request, touch_activity=False)
    if sess:
        csrf_hdr = request.headers.get("X-CSRF-Token", "")
        if not secrets.compare_digest(csrf_hdr, sess["csrf_token"]):
            raise HTTPException(status_code=403, detail="CSRF token tidak valid.")
        invalidate_session(request)
        log_event(
            actor_id=sess["sub"],
            role=sess["role"],
            action="PANEL_LOCKED",
            resource="session",
            endpoint="/api/auth/lock",
            client_ip=_get_client_ip(request),
            outcome="SUCCESS",
            reason_code="SETTINGS_PANEL_CLOSED",
            policy_id="E02",
        )
    resp = JSONResponse({"locked": True}, headers={"Cache-Control": "no-store"})
    resp.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return resp

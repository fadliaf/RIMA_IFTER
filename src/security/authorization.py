"""RBAC & ABAC FastAPI Dependencies for R.I.M.A. IFTER."""
import secrets
from typing import Callable, Tuple

from fastapi import HTTPException, Request

from src.security.audit import log_event
from src.security.authentication import (
    API_AUDIENCE,
    _get_client_ip,
    _get_issuer,
    get_active_session,
    is_bearer_token_session_active,
    verify_jwt_rs256,
)
from src.security.policies import Action, Context, Principal, Resource, evaluate_policy


def extract_principal(request: Request, *, touch_activity: bool = True) -> Tuple[Principal, str]:
    """Ambil identitas Principal hanya dari Cookie Sesi BFF (API administratif terikat ketat ke sesi/logout/timeout)."""
    sess = get_active_session(request, touch_activity=touch_activity)
    if sess:
        return (
            Principal(
                sub=sess["sub"],
                username=sess["username"],
                role=sess["role"],
                authenticated=True,
                auth_time=int(sess.get("auth_time", 0)),
            ),
            sess["csrf_token"],
        )

    return Principal(sub="anonymous", username="guest", role="guest", authenticated=False), ""


def require_policy(
    action_name: str,
    resource_name: str,
    *,
    require_csrf: bool = True,
    is_robot_idle_fn: Callable[[], bool] = lambda: True,
    get_sim_mode_fn: Callable[[], bool] = lambda: True,
    get_latch_fn: Callable[[], bool] = lambda: False,
):
    """Dependency FastAPI untuk menegakkan RBAC + ABAC + CSRF + Audit pada endpoint."""

    def _dependency(request: Request) -> Principal:
        client_ip = _get_client_ip(request)
        principal, csrf_token = extract_principal(request, touch_activity=True)

        # Validasi CSRF untuk mutasi berbasis cookie session
        if require_csrf and principal.authenticated and csrf_token and request.method in ("POST", "PUT", "PATCH", "DELETE"):
            hdr_csrf = request.headers.get("X-CSRF-Token", "")
            if not secrets.compare_digest(hdr_csrf, csrf_token):
                log_event(
                    actor_id=principal.sub,
                    role=principal.role,
                    action=action_name,
                    resource=resource_name,
                    endpoint=str(request.url.path),
                    client_ip=client_ip,
                    outcome="DENIED",
                    reason_code="CSRF_INVALID",
                    policy_id="T13",
                )
                raise HTTPException(status_code=403, detail="CSRF token tidak valid atau tidak disertakan.")

        ctx = Context(
            client_ip=client_ip,
            robot_idle=is_robot_idle_fn(),
            simulation_mode=get_sim_mode_fn(),
            emergency_latch=get_latch_fn(),
        )
        decision = evaluate_policy(principal, Action(action_name), Resource(resource_name), ctx)
        if not decision.allowed:
            log_event(
                actor_id=principal.sub,
                role=principal.role,
                action=action_name,
                resource=resource_name,
                endpoint=str(request.url.path),
                client_ip=client_ip,
                outcome="DENIED",
                reason_code=decision.reason_code,
                policy_id=decision.policy_id,
            )
            raise HTTPException(status_code=decision.status_code, detail=decision.message)
        return principal

    return _dependency

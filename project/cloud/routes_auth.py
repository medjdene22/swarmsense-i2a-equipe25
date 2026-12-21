"""Login endpoints: POST /api/auth/login|logout, GET /api/auth/me.

Sessions are an httpOnly cookie (see security.py). When no admin password
is configured, login is a no-op and `me` reports the open dev mode.
"""
from fastapi import APIRouter, HTTPException, Request, Response

from config import settings
from schemas import LoginIn
from security import (LOGIN_THROTTLE, SESSION_COOKIE, SESSIONS, check_credentials,
                      client_ip, current_user)

router = APIRouter(tags=["auth"])


@router.post("/api/auth/login")
def login(body: LoginIn, request: Request, response: Response):
    if not settings.auth_enabled:
        return {"ok": True, "auth_enabled": False, "user": None}
    ip = client_ip(request)
    if LOGIN_THROTTLE.locked(ip):
        raise HTTPException(status_code=429, detail="too many failed logins, try again later")
    if not check_credentials(body.username, body.password):
        LOGIN_THROTTLE.record_failure(ip)
        raise HTTPException(status_code=401, detail="invalid username or password")
    LOGIN_THROTTLE.record_success(ip)
    token = SESSIONS.create(body.username)
    response.set_cookie(SESSION_COOKIE, token, max_age=settings.session_ttl_s,
                        path="/", httponly=True, samesite="lax",
                        secure=settings.cookie_secure)
    return {"ok": True, "auth_enabled": True, "user": body.username}


@router.post("/api/auth/logout")
def logout(request: Request, response: Response):
    SESSIONS.destroy(request.cookies.get(SESSION_COOKIE))
    response.delete_cookie(SESSION_COOKIE, path="/")
    return {"ok": True}


@router.get("/api/auth/me")
def me(request: Request):
    return {"auth_enabled": settings.auth_enabled, "user": current_user(request)}

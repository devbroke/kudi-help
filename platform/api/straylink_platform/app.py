"""HTTP API and static PWA for the closed platform.

The API is a thin layer: every rule (tiers, zones, rate limits, audit, encryption) is enforced
by the database functions in platform/db. The API authenticates the session and passes the
member id and the point key to the database; it never reads tables directly.

Settings (environment):
  DATABASE_URL   connection string of a login role that is a member of straylink_api
  POINT_KEY      key that encrypts exact points (32+ chars); keep it out of the database host if possible
  SESSION_SECRET secret for signing session cookies (32+ chars)
  SECURE_COOKIES "0" only for local development over http

Nothing is logged about requests: run uvicorn with --no-access-log.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import psycopg
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

SESSION_TTL = 7 * 24 * 3600
COOKIE = "sl_session"
WEB_DIR = Path(__file__).resolve().parents[2] / "web"


class SignupLimiter:
    """Caps new sign-ups per process over a sliding window. Global, so no IP address is kept."""

    def __init__(self, limit: int = 20, window: float = 600.0):
        self.limit, self.window, self.times = limit, window, []

    def allow(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        self.times = [t for t in self.times if now - t < self.window]
        if len(self.times) >= self.limit:
            return False
        self.times.append(now)
        return True


class Config:
    def __init__(self, env: dict[str, str] | None = None):
        env = env if env is not None else dict(os.environ)
        self.database_url = env["DATABASE_URL"]
        self.point_key = env["POINT_KEY"]
        self.session_secret = env["SESSION_SECRET"].encode()
        self.secure_cookies = env.get("SECURE_COOKIES", "1") != "0"
        if len(self.point_key) < 32 or len(self.session_secret) < 32:
            raise ValueError("POINT_KEY and SESSION_SECRET must be at least 32 characters")


# ---------------------------------------------------------------- sessions (stateless, signed)

def sign_session(member_id: str, secret: bytes, now: float | None = None) -> str:
    payload = base64.urlsafe_b64encode(json.dumps({"m": member_id, "e": int((now or time.time()) + SESSION_TTL)}).encode())
    sig = base64.urlsafe_b64encode(hmac.new(secret, payload, hashlib.sha256).digest())
    return f"{payload.decode()}.{sig.decode()}"


def read_session(value: str | None, secret: bytes, now: float | None = None) -> str | None:
    if not value or "." not in value:
        return None
    payload, sig = value.rsplit(".", 1)
    expected = base64.urlsafe_b64encode(hmac.new(secret, payload.encode(), hashlib.sha256).digest()).decode()
    if not hmac.compare_digest(sig, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(payload))
    except ValueError:
        return None
    return data["m"] if data.get("e", 0) > (now or time.time()) else None


# ---------------------------------------------------------------- database access

class Db:
    def __init__(self, cfg: Config):
        self.cfg = cfg

    @contextmanager
    def session(self, member_id: str | None = None):
        with psycopg.connect(self.cfg.database_url, autocommit=True) as conn:
            conn.execute("SET ROLE straylink_api")
            conn.execute("SELECT set_config('app.point_key', %s, false)", (self.cfg.point_key,))
            if member_id:
                conn.execute("SELECT set_config('app.member_id', %s, false)", (member_id,))
            yield conn


ERRORS = {
    psycopg.errors.InvalidAuthorizationSpecification: (401, "not_authenticated"),
    psycopg.errors.InsufficientPrivilege: (403, "forbidden"),
    psycopg.errors.UniqueViolation: (409, "taken"),
    psycopg.errors.CheckViolation: (400, "invalid"),
    psycopg.errors.ForeignKeyViolation: (400, "invalid"),
    psycopg.errors.InvalidTextRepresentation: (400, "invalid"),
}


def error_response(exc: psycopg.Error) -> JSONResponse:
    for cls, (status, code) in ERRORS.items():
        if isinstance(exc, cls):
            return JSONResponse({"error": code}, status_code=status)
    if isinstance(exc, psycopg.errors.RaiseException):
        # Messages from our own functions are safe to show (no data in them).
        return JSONResponse({"error": "rejected", "message": exc.diag.message_primary}, status_code=400)
    return JSONResponse({"error": "server"}, status_code=500)


def _json(v: Any) -> Any:
    if isinstance(v, uuid.UUID):
        return str(v)
    if isinstance(v, (dt.date, dt.datetime)):
        return v.isoformat()
    return v


def rows(cur) -> list[dict[str, Any]]:
    names = [d.name for d in cur.description]
    return [dict(zip(names, (_json(v) for v in r))) for r in cur.fetchall()]


# ---------------------------------------------------------------- app

def create_app(cfg: Config | None = None) -> Starlette:
    cfg = cfg or Config()
    db = Db(cfg)
    signups = SignupLimiter()

    async def body(request: Request) -> dict:
        try:
            data = await request.json()
        except ValueError:
            data = None
        return data if isinstance(data, dict) else {}

    def member_of(request: Request) -> str | None:
        return read_session(request.cookies.get(COOKIE), cfg.session_secret)

    def call(request: Request, sql: str, args: tuple = (), *, auth: bool = True, one: bool = False):
        member = member_of(request)
        if auth and not member:
            return JSONResponse({"error": "not_authenticated"}, status_code=401)
        try:
            with db.session(member if auth else None) as conn:
                cur = conn.execute(sql, args)
                result = rows(cur) if cur.description else []
        except psycopg.Error as exc:
            return error_response(exc)
        return JSONResponse(result[0] if one and result else (None if one else result))

    def with_cookie(resp: JSONResponse, member_id: str) -> JSONResponse:
        resp.set_cookie(COOKIE, sign_session(member_id, cfg.session_secret), max_age=SESSION_TTL,
                        httponly=True, secure=cfg.secure_cookies, samesite="strict", path="/")
        return resp

    async def register(request: Request):
        if not signups.allow():
            return JSONResponse({"error": "rate_limited"}, status_code=429)
        b = await body(request)
        try:
            with db.session() as conn:
                mid, key = conn.execute("SELECT * FROM app.register_with_key(%s)", (str(b.get("pseudonym", "")),)).fetchone()
        except psycopg.Error as exc:
            return error_response(exc)
        return with_cookie(JSONResponse({"access_key": key}), str(mid))

    async def redeem(request: Request):
        b = await body(request)
        try:
            with db.session() as conn:
                mid, key = conn.execute("SELECT * FROM app.redeem_with_key(%s, %s)",
                                        (str(b.get("token", "")), str(b.get("pseudonym", "")))).fetchone()
        except psycopg.Error as exc:
            return error_response(exc)
        return with_cookie(JSONResponse({"access_key": key}), str(mid))

    async def login(request: Request):
        b = await body(request)
        with db.session() as conn:
            mid = conn.execute("SELECT app.login(%s)", (str(b.get("access_key", "")),)).fetchone()[0]
        if not mid:
            return JSONResponse({"error": "not_authenticated"}, status_code=401)
        return with_cookie(JSONResponse({"ok": True}), str(mid))

    async def logout(request: Request):
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE, path="/")
        return resp

    async def me(request: Request):
        return call(request, "SELECT * FROM app.my_profile()", one=True)

    async def zones(request: Request):
        return call(request, "SELECT z AS id FROM app.list_zones() z", auth=False)

    async def public_counts(request: Request):
        return call(request, "SELECT * FROM app.public_counts()", auth=False)

    async def cases(request: Request):
        if request.method == "GET":
            return call(request, "SELECT * FROM app.list_cases()")
        b = await body(request)
        try:
            lat, lon = float(b.get("lat")), float(b.get("lon"))
        except (TypeError, ValueError):
            return JSONResponse({"error": "invalid"}, status_code=400)
        return call(request, "SELECT app.add_case(%s, %s, %s, %s) AS id",
                    (str(b.get("zone", "")), str(b.get("species", "")), lat, lon), one=True)

    async def case_point(request: Request):
        resp = call(request, "SELECT * FROM app.case_point(%s)", (request.path_params["id"],), one=True)
        resp.headers["Cache-Control"] = "no-store"
        if resp.status_code == 200 and resp.body == b"null":
            return JSONResponse({"error": "rate_limited"}, status_code=429)
        return resp

    async def case_action(request: Request):
        fn = {"confirm": "app.confirm_case", "close": "app.close_case"}.get(request.path_params["action"])
        if not fn:
            return JSONResponse({"error": "not_found"}, status_code=404)
        return call(request, f"SELECT {fn}(%s)", (request.path_params["id"],))

    async def invitations(request: Request):
        b = await body(request)
        try:
            tier = int(b.get("tier", 0))
            zones_, cities = [str(z) for z in b.get("zones") or []], [str(c) for c in b.get("cities") or []]
        except (TypeError, ValueError):
            return JSONResponse({"error": "invalid"}, status_code=400)
        return call(request, "SELECT app.create_invitation(%s, %s, %s) AS token", (tier, zones_, cities), one=True)

    async def vouch(request: Request):
        b = await body(request)
        return call(request, "SELECT app.vouch(%s)", (str(b.get("token", "")),))

    async def revoke(request: Request):
        b = await body(request)
        return call(request, "SELECT app.revoke_branch(%s) AS revoked", (str(b.get("member_id", "")),), one=True)

    async def alerts(request: Request):
        return call(request, "SELECT * FROM app.my_alerts()")

    routes = [
        Route("/api/register", register, methods=["POST"]),
        Route("/api/redeem", redeem, methods=["POST"]),
        Route("/api/login", login, methods=["POST"]),
        Route("/api/logout", logout, methods=["POST"]),
        Route("/api/me", me),
        Route("/api/zones", zones),
        Route("/api/public/counts", public_counts),
        Route("/api/cases", cases, methods=["GET", "POST"]),
        Route("/api/cases/{id}/point", case_point),
        Route("/api/cases/{id}/{action:str}", case_action, methods=["POST"]),
        Route("/api/invitations", invitations, methods=["POST"]),
        Route("/api/vouch", vouch, methods=["POST"]),
        Route("/api/revoke", revoke, methods=["POST"]),
        Route("/api/alerts", alerts),
    ]
    if WEB_DIR.is_dir():
        routes.append(Mount("/", StaticFiles(directory=WEB_DIR, html=True)))
    return Starlette(routes=routes, middleware=[Middleware(SecurityHeaders)])


class SecurityHeaders(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        resp = await call_next(request)
        resp.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self'; script-src 'self'; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        resp.headers["Referrer-Policy"] = "no-referrer"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        resp.headers["Permissions-Policy"] = "geolocation=(self), camera=(), microphone=()"
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

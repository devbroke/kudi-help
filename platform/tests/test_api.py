"""HTTP API end to end against a real PostgreSQL (DATABASE_URL, superuser, disposable)."""
import os
import sys
from pathlib import Path

import psycopg
import pytest

DB_URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="DATABASE_URL not set")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "api"))

from starlette.testclient import TestClient  # noqa: E402

from straylink_platform.app import Config, create_app  # noqa: E402

VAKE = (41.7095, 44.7581)


@pytest.fixture
def admin():
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS app CASCADE")
        for f in sorted((ROOT / "db").glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))
        yield conn


@pytest.fixture
def app(admin):
    return create_app(Config({"DATABASE_URL": DB_URL, "POINT_KEY": "p" * 40,
                              "SESSION_SECRET": "s" * 40, "SECURE_COOKIES": "0"}))


def client(app):
    return TestClient(app)


def coordinator_key(admin, name):
    mid = admin.execute("SELECT app.bootstrap_coordinator(%s, %s)", (name, ["tbilisi"])).fetchone()[0]
    return admin.execute("SELECT app.issue_key(%s)", (mid,)).fetchone()[0]


def signed_in(app, key):
    c = client(app)
    assert c.post("/api/login", json={"access_key": key}).status_code == 200
    return c


def test_register_login_logout(app):
    c = client(app)
    r = c.post("/api/register", json={"pseudonym": "fox"})
    assert r.status_code == 200
    key = r.json()["access_key"]
    assert key.startswith("sl-")
    assert "httponly" in r.headers["set-cookie"].lower()
    assert c.get("/api/me").json()["tier"] == 1

    c.post("/api/logout", json={})
    assert c.get("/api/me").status_code == 401
    assert client(app).post("/api/login", json={"access_key": "sl-wrong"}).status_code == 401
    assert signed_in(app, key).get("/api/me").json()["pseudonym"] == "fox"


def test_duplicate_pseudonym_is_rejected(app):
    assert client(app).post("/api/register", json={"pseudonym": "fox"}).status_code == 200
    assert client(app).post("/api/register", json={"pseudonym": "fox"}).status_code == 409


def test_anonymous_and_forged_sessions_are_refused(app):
    c = client(app)
    assert c.get("/api/cases").status_code == 401
    c.cookies.set("sl_session", "eyJtIjoiMSJ9.forged")
    assert c.get("/api/cases").status_code == 401


def test_public_endpoints(app):
    c = client(app)
    zones = [z["id"] for z in c.get("/api/zones").json()]
    assert "tbilisi:vake" in zones
    assert c.get("/api/public/counts").status_code == 200


def test_invited_volunteer_sees_exact_point(admin, app):
    c1 = signed_in(app, coordinator_key(admin, "coord-a"))
    c2 = signed_in(app, coordinator_key(admin, "coord-b"))
    token = c1.post("/api/invitations", json={"tier": 2, "zones": ["tbilisi:vake"]}).json()["token"]
    assert c2.post("/api/vouch", json={"token": token}).status_code == 200

    vol = client(app)
    r = vol.post("/api/redeem", json={"token": token, "pseudonym": "owl"})
    assert r.status_code == 200, r.text
    assert vol.get("/api/me").json()["tier"] == 2

    reporter = client(app)
    reporter.post("/api/register", json={"pseudonym": "hare"})
    r = reporter.post("/api/cases", json={"zone": "tbilisi:vake", "species": "dog", "lat": VAKE[0], "lon": VAKE[1]})
    assert r.status_code == 200, r.text
    case_id = r.json()["id"]

    listed = vol.get("/api/cases").json()
    assert [c["id"] for c in listed] == [case_id]
    assert listed[0]["can_see_point"] is True
    point = vol.get(f"/api/cases/{case_id}/point")
    assert point.headers["cache-control"] == "no-store"
    assert (point.json()["lat"], point.json()["lon"]) == pytest.approx(VAKE)

    # The author may see their own point; another tier-1 member may not.
    assert reporter.get(f"/api/cases/{case_id}/point").status_code == 200
    other = client(app)
    other.post("/api/register", json={"pseudonym": "lynx"})
    assert other.get(f"/api/cases/{case_id}/point").status_code == 403
    assert vol.post(f"/api/cases/{case_id}/close", json={}).status_code == 200
    assert vol.post(f"/api/cases/{case_id}/delete", json={}).status_code == 404


def test_bad_input_is_400(app):
    c = client(app)
    c.post("/api/register", json={"pseudonym": "fox"})
    assert c.post("/api/cases", json={"zone": "tbilisi:vake", "species": "dog", "lat": "x"}).status_code == 400
    assert c.post("/api/invitations", json={"tier": "x"}).status_code == 400


def test_static_app_and_security_headers(app):
    r = client(app).get("/")
    assert r.status_code == 200
    assert "app.js" in r.text
    assert "script-src 'self'" in r.headers["content-security-policy"]
    assert r.headers["referrer-policy"] == "no-referrer"


def test_signup_limiter():
    from straylink_platform.app import SignupLimiter
    lim = SignupLimiter(limit=2, window=10)
    assert lim.allow(0) and lim.allow(1)
    assert not lim.allow(2)
    assert lim.allow(11)

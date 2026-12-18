"""Access rules of the closed platform, tested against a real PostgreSQL.

Run with DATABASE_URL pointing to a disposable database (superuser), e.g. in CI.
"""
import datetime as dt
import os
from pathlib import Path

import psycopg
import pytest

DB_URL = os.environ.get("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DB_URL, reason="DATABASE_URL not set")
SQL_DIR = Path(__file__).resolve().parents[1] / "db"
KEY = "k" * 40
VAKE = (41.7095, 44.7581)


_open: list = []


@pytest.fixture
def admin():
    with psycopg.connect(DB_URL, autocommit=True) as conn:
        conn.execute("DROP SCHEMA IF EXISTS app CASCADE")
        for f in sorted(SQL_DIR.glob("*.sql")):
            conn.execute(f.read_text(encoding="utf-8"))
        yield conn
    while _open:
        _open.pop().close()


class Api:
    """A session of the API role, optionally authenticated as a member."""

    def __init__(self, member=None, key=KEY):
        self.conn = psycopg.connect(DB_URL, autocommit=True)
        _open.append(self.conn)
        self.conn.execute("SET ROLE straylink_api")
        if member:
            self.conn.execute("SELECT set_config('app.member_id', %s, false)", (str(member),))
        if key:
            self.conn.execute("SELECT set_config('app.point_key', %s, false)", (key,))

    def one(self, sql, *args):
        return self.conn.execute(sql, args).fetchone()

    def all(self, sql, *args):
        return self.conn.execute(sql, args).fetchall()


def coordinator(admin, name="coord", cities=("tbilisi",)):
    return admin.execute("SELECT app.bootstrap_coordinator(%s, %s)", (name, list(cities))).fetchone()[0]


def volunteer(admin, zones, name):
    """A tier-2 volunteer invited by a coordinator and vouched by a second coordinator."""
    c1 = coordinator(admin, f"{name}-c1")
    c2 = coordinator(admin, f"{name}-c2")
    token = Api(c1).one("SELECT app.create_invitation(2, %s, '{}')", list(zones))[0]
    Api(c2).one("SELECT app.vouch(%s)", token)
    return Api().one("SELECT app.redeem(%s, %s)", token, name)[0]


def registered(name):
    return Api().one("SELECT app.register(%s)", name)[0]


def test_api_role_cannot_read_tables(admin):
    api = Api()
    for table in ("members", "cases", "view_log", "invitations", "settings"):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            api.all(f"SELECT * FROM app.{table}")


def test_unauthenticated_calls_fail(admin):
    with pytest.raises(psycopg.errors.InvalidAuthorizationSpecification):
        Api().all("SELECT * FROM app.list_cases()")


def test_tier1_cannot_invite(admin):
    m = registered("newbie")
    with pytest.raises(psycopg.errors.RaiseException, match="not allowed"):
        Api(m).one("SELECT app.create_invitation(1, '{}', '{}')")


def test_volunteer_needs_two_vouches(admin):
    c1 = coordinator(admin, "c1")
    token = Api(c1).one("SELECT app.create_invitation(2, %s, '{}')", ["tbilisi:vake"])[0]
    with pytest.raises(psycopg.errors.RaiseException, match="vouches"):
        Api().one("SELECT app.redeem(%s, 'vol1')", token)
    c2 = coordinator(admin, "c2")
    Api(c2).one("SELECT app.vouch(%s)", token)
    v = Api().one("SELECT app.redeem(%s, 'vol1')", token)[0]
    assert admin.execute("SELECT tier, cardinality(invited_by) FROM app.members WHERE id = %s", (v,)).fetchone() == (2, 2)
    with pytest.raises(psycopg.errors.RaiseException, match="invalid"):
        Api().one("SELECT app.redeem(%s, 'again')", token)


def test_volunteer_cannot_invite_outside_own_zones(admin):
    v = volunteer(admin, ["tbilisi:vake"], "vol")
    with pytest.raises(psycopg.errors.RaiseException, match="own zones"):
        Api(v).one("SELECT app.create_invitation(2, %s, '{}')", ["tbilisi:isani"])


def test_exact_point_visible_only_in_own_zone(admin):
    reporter = registered("reporter")
    case = Api(reporter).one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)[0]
    vake = volunteer(admin, ["tbilisi:vake"], "vake")
    isani = volunteer(admin, ["tbilisi:isani"], "isani")
    other = registered("other")

    assert Api(reporter).one("SELECT * FROM app.case_point(%s)", case) == VAKE
    assert Api(vake).one("SELECT * FROM app.case_point(%s)", case) == VAKE
    assert Api(coordinator(admin, "tb")).one("SELECT * FROM app.case_point(%s)", case) == VAKE
    for m in (isani, other, coordinator(admin, "batumi", ["batumi"])):
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            Api(m).one("SELECT * FROM app.case_point(%s)", case)
    assert Api(isani).all("SELECT id FROM app.list_cases()") == []


def test_point_is_encrypted_and_needs_the_key(admin):
    reporter = registered("reporter1")
    case = Api(reporter).one("SELECT app.add_case('tbilisi:vake', 'cat', %s, %s)", *VAKE)[0]
    raw = admin.execute("SELECT exact_point FROM app.cases WHERE id = %s", (case,)).fetchone()[0]
    assert b"41.70" not in bytes(raw)
    with pytest.raises(psycopg.Error):
        Api(reporter, key="w" * 40).one("SELECT * FROM app.case_point(%s)", case)
    with pytest.raises(psycopg.errors.RaiseException, match="key"):
        Api(reporter, key=None).one("SELECT app.add_case('tbilisi:vake', 'cat', %s, %s)", *VAKE)


def test_reads_are_logged_and_rate_limited(admin):
    admin.execute("UPDATE app.settings SET value = 3 WHERE key = 'views_per_hour'")
    reporter = registered("reporter1")
    case = Api(reporter).one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)[0]
    v = volunteer(admin, ["tbilisi:vake"], "vol1")
    api = Api(v)
    for _ in range(3):
        api.one("SELECT * FROM app.case_point(%s)", case)
    assert api.all("SELECT * FROM app.case_point(%s)", case) == []  # limited: no point returned
    assert admin.execute("SELECT count(*) FROM app.view_log WHERE member_id = %s", (v,)).fetchone()[0] == 3
    assert admin.execute("SELECT reason FROM app.alerts WHERE member_id = %s", (v,)).fetchall() == [("rate limit reached",)]


def test_bulk_zone_reading_raises_alert(admin):
    admin.execute("UPDATE app.settings SET value = 2 WHERE key = 'alert_views_per_hour'")
    admin.execute("UPDATE app.settings SET value = 10 WHERE key = 'new_member_cases_per_day'")
    reporter = registered("reporter1")
    cases = [Api(reporter).one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)[0] for _ in range(2)]
    v = volunteer(admin, ["tbilisi:vake"], "vol1")
    for c in cases:
        Api(v).one("SELECT * FROM app.case_point(%s)", c)
    assert admin.execute("SELECT reason FROM app.alerts WHERE member_id = %s", (v,)).fetchall() == [
        ("bulk reading of zone tbilisi:vake",)]


def test_new_members_have_a_daily_limit_and_points_must_be_in_georgia(admin):
    r = registered("reporter1")
    api = Api(r)
    with pytest.raises(psycopg.errors.RaiseException, match="outside"):
        api.one("SELECT app.add_case('tbilisi:vake', 'dog', 55.75, 37.61)")
    for _ in range(3):
        api.one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)
    with pytest.raises(psycopg.errors.RaiseException, match="daily limit"):
        api.one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)


def test_closed_cases_forget_their_point(admin):
    r = registered("reporter1")
    case = Api(r).one("SELECT app.add_case('tbilisi:vake', 'dog', %s, %s)", *VAKE)[0]
    Api(r).one("SELECT app.close_case(%s)", case)
    assert admin.execute("SELECT app.forget_old_points(current_date + 10)").fetchone()[0] == 0
    assert admin.execute("SELECT app.forget_old_points(current_date + 45)").fetchone()[0] == 1
    with pytest.raises(psycopg.errors.RaiseException, match="no longer kept"):
        Api(r).one("SELECT * FROM app.case_point(%s)", case)


def test_public_counts_are_delayed_confirmed_and_thresholded(admin):
    admin.execute("UPDATE app.settings SET value = 100 WHERE key = 'new_member_cases_per_day'")
    r = registered("reporter1")
    c = coordinator(admin, "tb")
    v = volunteer(admin, ["tbilisi:vake", "tbilisi:isani"], "vol1")

    def case(zone, confirmed=True):
        cid = Api(r).one("SELECT app.add_case(%s, 'dog', %s, %s)", zone, *VAKE)[0]
        if confirmed:
            Api(v).one("SELECT app.confirm_case(%s)", cid)
            Api(c).one("SELECT app.confirm_case(%s)", cid)
        return cid

    for _ in range(3):
        case("tbilisi:vake")
    for _ in range(2):
        case("tbilisi:isani")
    case("tbilisi:vake", confirmed=False)

    today = dt.date.today()
    assert Api().all("SELECT * FROM app.public_counts(%s)", today) == []  # not delayed yet
    later = today + dt.timedelta(days=14)
    assert Api().all("SELECT * FROM app.public_counts(%s)", later) == [("tbilisi:vake", 3)]
    case("tbilisi:isani")
    assert Api().all("SELECT * FROM app.public_counts(%s)", later) == [("tbilisi:isani", 3), ("tbilisi:vake", 3)]


def test_revoking_a_member_revokes_their_branch(admin):
    c = coordinator(admin, "boss")
    v = volunteer(admin, ["tbilisi:vake"], "mole")
    v2 = coordinator(admin, "second")
    token = Api(v).one("SELECT app.create_invitation(2, %s, '{}')", ["tbilisi:vake"])[0]
    Api(v2).one("SELECT app.vouch(%s)", token)
    child = Api().one("SELECT app.redeem(%s, 'child')", token)[0]
    assert Api(c).one("SELECT app.revoke_branch(%s)", v)[0] == 2
    for m in (v, child):
        with pytest.raises(psycopg.errors.InvalidAuthorizationSpecification):
            Api(m).all("SELECT * FROM app.list_cases()")
    w = volunteer(admin, ["tbilisi:vake"], "vol2")
    with pytest.raises(psycopg.errors.RaiseException, match="only coordinators"):
        Api(w).one("SELECT app.revoke_branch(%s)", c)


def test_operator_functions_are_not_exposed(admin):
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        Api().one("SELECT app.bootstrap_coordinator('x', '{tbilisi}')")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        Api().one("SELECT app.forget_old_points()")

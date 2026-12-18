import datetime as dt
import json

from straylink_bot.env import load_dotenv
from straylink_bot.store import ReportStore, main, summarise, week_start

TODAY = dt.date(2027, 3, 31)  # a Wednesday


def rows(*items):
    """items: (days_ago, city, district, count)"""
    out = []
    for days_ago, city, district, n in items:
        week = week_start(TODAY - dt.timedelta(days=days_ago)).isoformat()
        out += [(week, city, district)] * n
    return out


def test_recent_reports_are_delayed():
    s = summarise(rows((3, "tbilisi", "vake", 10), (10, "tbilisi", "vake", 10)), TODAY)
    assert s["cities"] == {}


def test_old_reports_fall_out_of_the_window():
    s = summarise(rows((200, "tbilisi", "vake", 10)), TODAY)
    assert s["cities"] == {}


def test_small_districts_merge_into_other_and_small_cities_hide():
    s = summarise(rows(
        (30, "tbilisi", "vake", 4),
        (30, "tbilisi", "isani", 2),
        (30, "tbilisi", None, 1),
        (30, "batumi", None, 2),
    ), TODAY)
    assert s["cities"] == {"tbilisi": {"total": 7, "districts": {"vake": 4}, "other": 3}}
    assert "batumi" not in s["cities"]


def test_summary_period_ends_before_the_delay():
    s = summarise([], TODAY)
    assert dt.date.fromisoformat(s["to"]) <= TODAY - dt.timedelta(days=14)
    assert s["threshold"] == 3


def test_store_keeps_only_coarse_fields(tmp_path):
    store = ReportStore(tmp_path / "r.db")
    store.record(city="tbilisi", district="vake", species="dog", situation="injured", org="catebi",
                 today=dt.date(2027, 3, 3))
    cols = [r[1] for r in store.db.execute("PRAGMA table_info(reports)")]
    assert cols == ["week", "city", "district", "species", "situation", "org"]
    assert store.rows() == [("2027-03-01", "tbilisi", "vake")]


def test_purge_removes_expired(tmp_path):
    store = ReportStore(tmp_path / "r.db")
    store.record(city="tbilisi", district=None, species="dog", situation="injured", org="x",
                 today=dt.date(2026, 1, 5))
    store.record(city="tbilisi", district=None, species="dog", situation="injured", org="x",
                 today=dt.date(2027, 3, 1))
    assert store.purge(today=TODAY) == 1
    assert len(store.rows()) == 1


def test_cli_writes_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("REPORTS_DB", str(tmp_path / "r.db"))
    out = tmp_path / "summary.json"
    assert main(["summary", str(out)]) == 0
    assert json.loads(out.read_text(encoding="utf-8"))["cities"] == {}


def test_cli_refuses_without_db(monkeypatch):
    monkeypatch.delenv("REPORTS_DB", raising=False)
    assert main(["summary", "x.json"]) == 1


def test_load_dotenv_does_not_override(tmp_path, monkeypatch):
    f = tmp_path / ".env"
    f.write_text("# comment\nSTRAYLINK_A=one\nSTRAYLINK_B='two'\n", encoding="utf-8")
    monkeypatch.setenv("STRAYLINK_A", "kept")
    monkeypatch.delenv("STRAYLINK_B", raising=False)
    load_dotenv(f)
    import os
    assert os.environ["STRAYLINK_A"] == "kept"
    assert os.environ["STRAYLINK_B"] == "two"

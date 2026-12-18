"""Optional storage of anonymised report records and the public summary built from them.

Disabled unless REPORTS_DB is set. Do not enable it in production before a lawyer and a
partner organisation have agreed (see docs/en/ROADMAP.md).

What a record holds: the Monday of the report's week, city, district key (or nothing),
species, situation and the receiving organisation. No text, no photo, no user id, no time
of day, no coordinates. Records older than RETENTION_DAYS are deleted.

The public summary follows docs/en/THREAT_MODEL.md:
- only weeks that ended at least DELAY_DAYS ago are counted;
- a district with fewer than THRESHOLD reports is merged into its city's "other";
- a city with fewer than THRESHOLD reports in total is not shown at all.

Usage:
    python -m straylink_bot.store summary out.json   # write the public summary
    python -m straylink_bot.store purge              # delete expired records
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sqlite3
import sys
from collections import Counter
from pathlib import Path

DELAY_DAYS = 14
WINDOW_DAYS = 90
THRESHOLD = 3
RETENTION_DAYS = 180

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reports (
    week TEXT NOT NULL,        -- Monday of the ISO week, YYYY-MM-DD
    city TEXT NOT NULL,
    district TEXT,             -- key from labels.yaml districts, or NULL
    species TEXT NOT NULL,
    situation TEXT NOT NULL,
    org TEXT NOT NULL
);
"""


def week_start(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


class ReportStore:
    def __init__(self, path: str | os.PathLike):
        self.db = sqlite3.connect(path)
        self.db.executescript(_SCHEMA)

    def record(self, *, city: str, district: str | None, species: str, situation: str, org: str,
               today: dt.date | None = None) -> None:
        today = today or dt.date.today()
        self.db.execute(
            "INSERT INTO reports (week, city, district, species, situation, org) VALUES (?, ?, ?, ?, ?, ?)",
            (week_start(today).isoformat(), city, district, species, situation, org),
        )
        self.db.commit()

    def purge(self, today: dt.date | None = None) -> int:
        cutoff = ((today or dt.date.today()) - dt.timedelta(days=RETENTION_DAYS)).isoformat()
        cur = self.db.execute("DELETE FROM reports WHERE week < ?", (cutoff,))
        self.db.commit()
        return cur.rowcount

    def rows(self) -> list[tuple[str, str, str | None]]:
        return self.db.execute("SELECT week, city, district FROM reports").fetchall()


def summarise(rows: list[tuple[str, str, str | None]], today: dt.date,
              delay_days: int = DELAY_DAYS, window_days: int = WINDOW_DAYS,
              threshold: int = THRESHOLD) -> dict:
    """Public counts per city and district. Pure function over (week, city, district) rows."""
    last_week = week_start(today - dt.timedelta(days=delay_days)) - dt.timedelta(days=7)
    first_week = week_start(today - dt.timedelta(days=delay_days + window_days))
    counts: Counter[tuple[str, str | None]] = Counter()
    for week, city, district in rows:
        w = dt.date.fromisoformat(week)
        if first_week <= w <= last_week:
            counts[(city, district)] += 1

    cities: dict[str, dict] = {}
    for (city, district), n in counts.items():
        c = cities.setdefault(city, {"total": 0, "districts": {}, "other": 0})
        c["total"] += n
        if district and n >= threshold:
            c["districts"][district] = n
        else:
            c["other"] += n
    public = {
        city: {"total": c["total"], "districts": dict(sorted(c["districts"].items())), "other": c["other"]}
        for city, c in sorted(cities.items()) if c["total"] >= threshold
    }
    return {
        "generated": today.isoformat(),
        "from": first_week.isoformat(),
        "to": (last_week + dt.timedelta(days=6)).isoformat(),
        "threshold": threshold,
        "cities": public,
    }


def open_from_env() -> ReportStore | None:
    path = os.environ.get("REPORTS_DB")
    return ReportStore(path) if path else None


def main(argv: list[str]) -> int:
    store = open_from_env()
    if not store:
        print("REPORTS_DB is not set: storage is disabled.", file=sys.stderr)
        return 1
    if argv[:1] == ["summary"] and len(argv) == 2:
        data = summarise(store.rows(), dt.date.today())
        Path(argv[1]).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    if argv[:1] == ["purge"]:
        print(f"deleted {store.purge()} records")
        return 0
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

"""Directory loading and organisation matching. Pure functions: no network, no stored data."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from pathlib import Path

import yaml

LANGS = ("en", "ka", "ru")
KINDS = ("organisation", "clinic")
CONTACT_KEYS = {"website", "telegram", "facebook", "instagram", "phone"}
PHONE = re.compile(r"^\+995( \d{2,3}){3,4}$")

DATA_DIR = Path(os.environ.get("DATA_DIR", Path(__file__).resolve().parents[2] / "data"))


@dataclass(frozen=True)
class Directory:
    orgs: list[dict]
    labels: dict

    @classmethod
    def load(cls, data_dir: Path = DATA_DIR) -> "Directory":
        orgs = yaml.safe_load((data_dir / "orgs.yaml").read_text(encoding="utf-8"))
        labels = yaml.safe_load((data_dir / "labels.yaml").read_text(encoding="utf-8"))
        validate(orgs, labels)
        return cls(orgs=orgs, labels=labels)

    def label(self, group: str, key: str, lang: str) -> str:
        return self.labels.get(group, {}).get(key, {}).get(lang, key)

    def districts(self, city: str) -> dict[str, dict]:
        """District keys and labels for a city, or {} if the city is counted as a whole."""
        return self.labels.get("districts", {}).get(city, {})

    def district_label(self, city: str, key: str, lang: str) -> str:
        return self.districts(city).get(key, {}).get(lang, key)

    def cities(self) -> list[str]:
        """Cities with at least one organisation (excluding 'all')."""
        return sorted({c for o in self.orgs for c in o["cities"] if c != "all"})

    def match(self, situation: str, city: str, species: str) -> list[dict]:
        """Organisations for a situation: exact service matches first, otherwise everyone in the city."""
        wanted = set(self.labels["situations"][situation]["services"])
        local = [
            o for o in self.orgs
            if (city in o["cities"] or "all" in o["cities"]) and species in o["species"]
        ]
        exact = [o for o in local if wanted & set(o["services"])]
        # Fallback lists organisations only: a clinic is useful only when vet care was asked for.
        fallback = [o for o in local if o.get("kind", "organisation") == "organisation"]
        # Organisations first, then clinics, each alphabetically.
        return sorted(exact or fallback, key=lambda o: (o.get("kind") == "clinic", o["name"].lower()))


def validate_districts(labels: dict) -> None:
    for city, districts in labels.get("districts", {}).items():
        if city not in labels["cities"]:
            raise ValueError(f"districts: unknown city {city}")
        for key, names in districts.items():
            missing = set(LANGS) - set(names)
            if missing:
                raise ValueError(f"districts: {city}.{key}: missing translation {sorted(missing)}")


def validate(orgs: list[dict], labels: dict) -> None:
    validate_districts(labels)
    """Fail with a clear error on a typo in orgs.yaml, before the bot starts."""
    ids = set()
    for o in orgs:
        where = o.get("id", "?")
        for field in ("id", "name", "cities", "species", "services", "description", "intake", "contacts"):
            if field not in o:
                raise ValueError(f"{where}: missing field {field}")
        if o["id"] in ids:
            raise ValueError(f"{where}: duplicate id")
        ids.add(o["id"])
        for group, field in (("cities", "cities"), ("species", "species"), ("services", "services")):
            unknown = set(o[field]) - set(labels[group])
            if unknown:
                raise ValueError(f"{where}: unknown values in {field}: {sorted(unknown)}")
        if o.get("kind", "organisation") not in KINDS:
            raise ValueError(f"{where}: unknown kind {o['kind']}")
        unknown_contacts = set(o["contacts"]) - CONTACT_KEYS
        if unknown_contacts:
            raise ValueError(f"{where}: unknown contacts {sorted(unknown_contacts)}")
        phone = o["contacts"].get("phone")
        if phone is not None and not PHONE.match(phone):
            raise ValueError(f"{where}: phone must look like +995 5xx xx xx xx, got {phone!r}")
        for url in (v for k, v in o["contacts"].items() if k != "phone"):
            if not str(url).startswith(("https://", "http://")):
                raise ValueError(f"{where}: contact is not a URL: {url}")
        for lang in LANGS:
            for field in ("description", "intake"):
                if lang not in o[field]:
                    raise ValueError(f"{where}: missing translation {field}.{lang}")

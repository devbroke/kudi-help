"""Загрузка справочника и подбор организаций. Чистые функции, без сети и без хранения данных."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

LANGS = ("ka", "en", "ru")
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

    def cities(self) -> list[str]:
        """Города, в которых есть хотя бы одна организация (кроме 'all')."""
        return sorted({c for o in self.orgs for c in o["cities"] if c != "all"})

    def match(self, situation: str, city: str, species: str) -> list[dict]:
        """Организации для ситуации. Сначала точные совпадения по услугам, иначе все в городе."""
        wanted = set(self.labels["situations"][situation]["services"])
        local = [
            o for o in self.orgs
            if (city in o["cities"] or "all" in o["cities"]) and species in o["species"]
        ]
        exact = [o for o in local if wanted & set(o["services"])]
        return sorted(exact or local, key=lambda o: o["name"].lower())


def validate(orgs: list[dict], labels: dict) -> None:
    """Падает с понятной ошибкой, если в orgs.yaml опечатка — до того как бот запустится."""
    ids = set()
    for o in orgs:
        where = o.get("id", "?")
        for field in ("id", "name", "cities", "species", "services", "description", "intake", "contacts"):
            if field not in o:
                raise ValueError(f"{where}: нет поля {field}")
        if o["id"] in ids:
            raise ValueError(f"{where}: повторяющийся id")
        ids.add(o["id"])
        for group, field in (("cities", "cities"), ("species", "species"), ("services", "services")):
            unknown = set(o[field]) - set(labels[group])
            if unknown:
                raise ValueError(f"{where}: неизвестные значения в {field}: {sorted(unknown)}")
        for lang in LANGS:
            for field in ("description", "intake"):
                if lang not in o[field]:
                    raise ValueError(f"{where}: нет перевода {field}.{lang}")

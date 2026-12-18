"""Partner organisations that accept reports through the bot.

The mapping of organisations to private Telegram chats is operational data and is
never committed. It is read from a YAML file given in PARTNERS_FILE, for example:

    catebi:
      chat_id: -1001234567890   # a private group of the organisation
      lang: ka                  # language of the report header, default en

Without the file the bot works as a directory only.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from .data import LANGS


@dataclass(frozen=True)
class Partner:
    org_id: str
    chat_id: int
    lang: str = "en"


def load_partners(path: str | os.PathLike | None, known_org_ids: set[str]) -> dict[str, Partner]:
    if not path:
        return {}
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    partners = {}
    for org_id, cfg in raw.items():
        if org_id not in known_org_ids:
            raise ValueError(f"partners: unknown organisation {org_id}")
        lang = cfg.get("lang", "en")
        if lang not in LANGS:
            raise ValueError(f"partners: {org_id}: unknown language {lang}")
        partners[org_id] = Partner(org_id=org_id, chat_id=int(cfg["chat_id"]), lang=lang)
    return partners

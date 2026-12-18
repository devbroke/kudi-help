"""Telegram bot: matches organisations by situation, city and species.

The bot stores nothing. All dialogue state lives in the buttons' callback_data,
so there is no database, no FSM storage and no logs with user identifiers.
"""
from __future__ import annotations

import asyncio
import html
import logging
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, F
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from . import intake
from .data import LANGS, Directory
from .env import load_dotenv
from .texts import t

if __name__ == "__main__":
    # Read .env before any setting is used; tests import this module without it.
    load_dotenv(Path.cwd() / ".env")
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")

SITE_URL = os.environ.get("SITE_URL", "").rstrip("/")
LANG_NAMES = {"ka": "ქართული", "en": "English", "ru": "Русский"}
CONTACT_NAMES = {"website": "Web", "telegram": "Telegram", "facebook": "Facebook", "instagram": "Instagram"}

directory = Directory.load()
dp = Dispatcher()  # default MemoryStorage: report drafts live in memory only
dp.include_router(intake.setup_from_env(directory))


def kb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    """rows: [[(text, callback_data or https://url), ...], ...]"""
    return InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text=text, url=data) if data.startswith("https://")
            else InlineKeyboardButton(text=text, callback_data=data)
            for text, data in row
        ]
        for row in rows
    ])


def back(lang: str) -> list[tuple[str, str]]:
    return [(t("btn_back", lang), f"M:{lang}")]


def lang_kb() -> InlineKeyboardMarkup:
    return kb([[(LANG_NAMES[l], f"M:{l}") for l in LANGS]])


def menu_kb(lang: str, extra: list[list[tuple[str, str]]] | None = None) -> InlineKeyboardMarkup:
    rows = (extra or []) + [
        [(t("btn_help", lang), f"H:{lang}")],
        [(t("btn_law", lang), f"W:{lang}")],
        [(t("btn_privacy", lang), f"P:{lang}")],
    ]
    if SITE_URL:
        rows.append([(t("btn_site", lang), f"{SITE_URL}/{lang}/")])
    rows.append([(t("btn_lang", lang), "L")])
    return kb(rows)


def format_org(org: dict, lang: str) -> str:
    e = html.escape
    lines = [f"<b>{e(org['name'])}</b>", e(org["description"][lang])]
    if org.get("address"):
        lines.append(f"📍 {e(org['address'])}" + (" · 24/7" if org.get("open_24h") else ""))
    lines.append(f"<i>{e(t('how', lang))}:</i> {e(org['intake'][lang])}")
    if org["contacts"].get("phone"):
        lines.append(f"☎ {e(org['contacts']['phone'])}")
    links = [f'<a href="{e(url)}">{CONTACT_NAMES.get(k, k)}</a>'
             for k, url in org["contacts"].items() if k != "phone"]
    links += [f'<a href="{e(x["url"])}">{e(x["label"])}</a>' for x in org.get("extra_links", [])]
    if links:
        lines.append(" · ".join(links))
    if not org.get("consent"):
        lines.append(f"<i>({e(t('unverified', lang))})</i>")
    return "\n".join(lines)


@dp.message(CommandStart())
async def start(message: Message) -> None:
    await message.answer(t("choose_lang", "en"), reply_markup=lang_kb())


@dp.callback_query(F.data == "L")
async def choose_lang(cb: CallbackQuery) -> None:
    await cb.message.edit_text(t("choose_lang", "en"), reply_markup=lang_kb())
    await cb.answer()


@dp.callback_query(F.data.startswith("M:"))
async def menu(cb: CallbackQuery) -> None:
    lang = cb.data.split(":")[1]
    await cb.message.edit_text(t("menu", lang), reply_markup=menu_kb(lang))
    await cb.answer()


@dp.callback_query(F.data.startswith("W:"))
async def law(cb: CallbackQuery) -> None:
    lang = cb.data.split(":")[1]
    await cb.message.edit_text(t("law", lang), reply_markup=kb([back(lang)]))
    await cb.answer()


@dp.callback_query(F.data.startswith("P:"))
async def privacy(cb: CallbackQuery) -> None:
    lang = cb.data.split(":")[1]
    await cb.message.edit_text(t("privacy", lang), reply_markup=kb([back(lang)]))
    await cb.answer()


@dp.callback_query(F.data.startswith("H:"))
async def ask_situation(cb: CallbackQuery) -> None:
    lang = cb.data.split(":")[1]
    rows = [[(s["label"][lang], f"S:{lang}:{key}")] for key, s in directory.labels["situations"].items()]
    await cb.message.edit_text(t("ask_situation", lang), reply_markup=kb(rows + [back(lang)]))
    await cb.answer()


@dp.callback_query(F.data.startswith("S:"))
async def ask_city(cb: CallbackQuery) -> None:
    _, lang, situation = cb.data.split(":")
    cities = directory.cities()
    rows = [
        [(directory.label("cities", c, lang), f"C:{lang}:{situation}:{c}") for c in cities[i:i + 2]]
        for i in range(0, len(cities), 2)
    ]
    await cb.message.edit_text(t("ask_city", lang), reply_markup=kb(rows + [back(lang)]))
    await cb.answer()


@dp.callback_query(F.data.startswith("C:"))
async def ask_species(cb: CallbackQuery) -> None:
    _, lang, situation, city = cb.data.split(":")
    row = [(directory.label("species", s, lang), f"R:{lang}:{situation}:{city}:{s}") for s in ("dog", "cat")]
    await cb.message.edit_text(t("ask_species", lang), reply_markup=kb([row, back(lang)]))
    await cb.answer()


@dp.callback_query(F.data.startswith("R:"))
async def result(cb: CallbackQuery) -> None:
    _, lang, situation, city, species = cb.data.split(":")
    orgs = directory.match(situation, city, species)
    parts = []
    if situation == "capture":
        parts.append(t("capture_tips", lang))
    if orgs:
        parts.append(t("found", lang))
        parts += [format_org(o, lang) for o in orgs]
    else:
        parts.append(t("none", lang))
    parts.append(f"<i>{t('safety', lang)}</i>")
    # Telegram limits a message to 4096 characters: split long answers between cards.
    chunks, current = [], ""
    for part in parts:
        if current and len(current) + len(part) + 2 > 4000:
            chunks.append(current)
            current = part
        else:
            current = f"{current}\n\n{part}" if current else part
    chunks.append(current)
    final_kb = menu_kb(lang, intake.report_rows(orgs, lang, situation, city, species))
    await cb.message.edit_text(chunks[0], disable_web_page_preview=True,
                               reply_markup=final_kb if len(chunks) == 1 else None)
    for i, chunk in enumerate(chunks[1:], start=2):
        await cb.message.answer(chunk, disable_web_page_preview=True,
                                reply_markup=final_kb if i == len(chunks) else None)
    await cb.answer()


async def run() -> None:
    # WARNING: at INFO level aiogram logs update details, which we do not want.
    logging.basicConfig(level=logging.WARNING)
    token = os.environ.get("BOT_TOKEN") or os.environ["TELEGRAM_BOT_TOKEN"]
    bot = Bot(token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(run())

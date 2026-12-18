"""Report intake: a person describes a case and the bot forwards it to a partner organisation.

Rules (see docs/en/THREAT_MODEL.md):
- the report goes only to the partner's private chat, nothing is published;
- district precision only: coordinates and map links are removed, location pins are refused;
- photo metadata is removed before forwarding;
- no phone number or name is asked; rate limiting uses a salted hash of the user id;
- the reporter's chat id is kept in memory only, only if they agree, for 7 days.
"""
from __future__ import annotations

import html
import io
import logging
import os
import secrets

from aiogram import Bot, F, Router
from aiogram.filters import StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message

from .data import Directory
from .partners import Partner
from .store import ReportStore, open_from_env
from .privacy import RateLimiter, ReplyRelay, report_code, scrub_location, strip_metadata, user_key
from .texts import t

log = logging.getLogger(__name__)

MAX_DISTRICT = 100
MAX_DETAILS = 1000
REPLY_TTL = 7 * 24 * 3600

router = Router(name="intake")


class Report(StatesGroup):
    district = State()
    details = State()
    photo = State()
    contact = State()
    confirm = State()


class _Config:
    directory: Directory | None = None
    partners: dict[str, Partner] = {}
    salt: bytes = secrets.token_bytes(32)
    limiter = RateLimiter(limit=3, window=24 * 3600)
    relay = ReplyRelay(ttl=REPLY_TTL)
    store: ReportStore | None = None


cfg = _Config()


def configure(directory: Directory, partners: dict[str, Partner], salt: str | None = None) -> None:
    cfg.directory = directory
    cfg.partners = partners
    if salt:
        cfg.salt = salt.encode()


def _kb(rows: list[list[tuple[str, str]]]) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=text, callback_data=data) for text, data in row] for row in rows
    ])


def report_rows(orgs: list[dict], lang: str, situation: str, city: str, species: str) -> list[list[tuple[str, str]]]:
    """Buttons to send a report to each matched organisation that accepts reports via the bot."""
    return [
        [(t("btn_report", lang).format(org=o["name"]), f"I:{lang}:{situation}:{city}:{species}:{o['id']}")]
        for o in orgs if o["id"] in cfg.partners
    ]


def _org_name(org_id: str) -> str:
    return next((o["name"] for o in cfg.directory.orgs if o["id"] == org_id), org_id)


def _cancel_row(lang: str) -> list[tuple[str, str]]:
    return [(t("btn_cancel", lang), f"X:{lang}")]


@router.callback_query(F.data.startswith("I:"))
async def start_report(cb: CallbackQuery, state: FSMContext) -> None:
    _, lang, situation, city, species, org_id = cb.data.split(":")
    if org_id not in cfg.partners:
        await cb.answer()
        return
    await state.set_state(Report.district)
    await state.set_data({"lang": lang, "situation": situation, "city": city, "species": species, "org": org_id})
    districts = list(cfg.directory.districts(city))
    rows = [
        [(cfg.directory.district_label(city, k, lang), f"D:{lang}:{k}") for k in districts[i:i + 2]]
        for i in range(0, len(districts), 2)
    ]
    await cb.message.answer(t("report_intro", lang).format(org=html.escape(_org_name(org_id))),
                            reply_markup=_kb(rows + [_cancel_row(lang)]))
    await cb.answer()


@router.callback_query(F.data.startswith("X:"))
async def cancel(cb: CallbackQuery, state: FSMContext) -> None:
    lang = cb.data.split(":")[1]
    await state.clear()
    await cb.message.edit_text(t("report_cancelled", lang))
    await cb.answer()


async def _read_text(message: Message, lang: str, limit: int) -> str | None:
    """Validated, location-scrubbed text from a message, or None after telling the user why not."""
    if message.location or message.venue:
        await message.answer(t("no_location", lang))
        return None
    if not message.text:
        await message.answer(t("send_text", lang))
        return None
    text = message.text.strip()
    if len(text) > limit:
        await message.answer(t("too_long", lang))
        return None
    clean = scrub_location(text)
    if clean != text:
        await message.answer(t("scrubbed", lang))
    return clean


async def _ask_details(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(Report.details)
    await message.answer(t("ask_details", lang), reply_markup=_kb([_cancel_row(lang)]))


@router.callback_query(StateFilter(Report.district), F.data.startswith("D:"))
async def picked_district(cb: CallbackQuery, state: FSMContext) -> None:
    _, lang, key = cb.data.split(":")
    city = (await state.get_data())["city"]
    if key not in cfg.directory.districts(city):
        await cb.answer()
        return
    await state.update_data(district_key=key, district=cfg.directory.district_label(city, key, lang))
    await _ask_details(cb.message, state, lang)
    await cb.answer()


@router.message(StateFilter(Report.district))
async def got_district(message: Message, state: FSMContext) -> None:
    lang = (await state.get_data())["lang"]
    text = await _read_text(message, lang, MAX_DISTRICT)
    if text is None:
        return
    await state.update_data(district=text, district_key=None)
    await _ask_details(message, state, lang)


@router.message(StateFilter(Report.details))
async def got_details(message: Message, state: FSMContext) -> None:
    lang = (await state.get_data())["lang"]
    text = await _read_text(message, lang, MAX_DETAILS)
    if text is None:
        return
    await state.update_data(details=text)
    await state.set_state(Report.photo)
    await message.answer(t("ask_photo", lang),
                         reply_markup=_kb([[(t("btn_skip", lang), f"K:{lang}")], _cancel_row(lang)]))


async def _ask_contact(message: Message, state: FSMContext, lang: str) -> None:
    await state.set_state(Report.contact)
    await message.answer(t("ask_contact", lang), reply_markup=_kb([
        [(t("btn_contact_yes", lang), f"Y:{lang}"), (t("btn_contact_no", lang), f"N:{lang}")],
        _cancel_row(lang),
    ]))


@router.message(StateFilter(Report.photo))
async def got_photo(message: Message, state: FSMContext) -> None:
    lang = (await state.get_data())["lang"]
    if message.location or message.venue:
        await message.answer(t("no_location", lang))
        return
    file_id = None
    if message.photo:
        file_id = message.photo[-1].file_id
    elif message.document and (message.document.mime_type or "").startswith("image/"):
        file_id = message.document.file_id
    if not file_id:
        await message.answer(t("ask_photo", lang))
        return
    await state.update_data(photo=file_id)
    await _ask_contact(message, state, lang)


@router.callback_query(StateFilter(Report.photo), F.data.startswith("K:"))
async def skip_photo(cb: CallbackQuery, state: FSMContext) -> None:
    lang = cb.data.split(":")[1]
    await _ask_contact(cb.message, state, lang)
    await cb.answer()


def partner_text(data: dict, code: str, lang: str) -> str:
    """The report as the organisation sees it. User text is escaped."""
    d = cfg.directory
    e = html.escape
    situation = d.labels["situations"][data["situation"]]["label"][lang]
    key = data.get("district_key")
    district = d.district_label(data["city"], key, lang) if key else data["district"]
    lines = [
        f"<b>{e(t('p_new', lang).format(code=code))}</b>",
        f"<b>{e(t('p_situation', lang))}:</b> {e(situation)}",
        f"<b>{e(t('p_place', lang))}:</b> {e(d.label('cities', data['city'], lang))}, {e(district)}",
        f"<b>{e(t('p_species', lang))}:</b> {e(d.label('species', data['species'], lang))}",
        f"<b>{e(t('p_details', lang))}:</b> {e(data['details'])}",
        "",
        f"<i>{e(t('p_contact_yes' if data.get('contact') else 'p_contact_no', lang))}</i>",
    ]
    return "\n".join(lines)


@router.callback_query(StateFilter(Report.contact), F.data.regexp(r"^[YN]:"))
async def got_contact(cb: CallbackQuery, state: FSMContext) -> None:
    choice, lang = cb.data.split(":")
    await state.update_data(contact=choice == "Y")
    await state.set_state(Report.confirm)
    data = await state.get_data()
    preview = partner_text(data, "······", lang)
    await cb.message.answer(f"{t('preview', lang)}\n\n{preview}", reply_markup=_kb([
        [(t("btn_send", lang), f"G:{lang}"), (t("btn_cancel", lang), f"X:{lang}")],
    ]))
    await cb.answer()


@router.callback_query(StateFilter(Report.confirm), F.data.startswith("G:"))
async def send_report(cb: CallbackQuery, state: FSMContext, bot: Bot) -> None:
    data = await state.get_data()
    lang = data["lang"]
    await state.clear()
    partner = cfg.partners.get(data["org"])
    org = html.escape(_org_name(data["org"]))
    if not partner:
        await cb.message.edit_text(t("report_failed", lang))
        await cb.answer()
        return
    if not cfg.limiter.allow(user_key(cb.from_user.id, cfg.salt)):
        await cb.message.edit_text(t("rate_limited", lang))
        await cb.answer()
        return
    code = report_code()
    try:
        if data.get("photo"):
            buf = io.BytesIO()
            await bot.download(data["photo"], destination=buf)
            clean = strip_metadata(buf.getvalue())
            await bot.send_photo(partner.chat_id, BufferedInputFile(clean, filename=f"{code}.jpg"))
        sent = await bot.send_message(partner.chat_id, partner_text(data, code, partner.lang))
    except Exception:  # noqa: BLE001 - never leak report contents into logs
        log.warning("report delivery failed")
        await cb.message.edit_text(t("report_failed", lang))
        await cb.answer()
        return
    if cfg.store:
        try:
            cfg.store.record(city=data["city"], district=data.get("district_key"), species=data["species"],
                             situation=data["situation"], org=data["org"])
        except Exception:  # noqa: BLE001 - the report was delivered; statistics are secondary
            log.warning("could not record report statistics")
    if data.get("contact"):
        cfg.relay.add(partner.chat_id, sent.message_id, cb.message.chat.id, code, lang)
    await cb.message.edit_text(t("report_sent", lang).format(org=org, code=code))
    await cb.answer()


@router.message(F.reply_to_message, F.text)
async def partner_reply(message: Message, bot: Bot) -> None:
    """A partner answers a report by replying to it; the bot passes the text on."""
    partner = next((p for p in cfg.partners.values() if p.chat_id == message.chat.id), None)
    if not partner or not message.reply_to_message.from_user or message.reply_to_message.from_user.id != bot.id:
        return
    route = cfg.relay.get(message.chat.id, message.reply_to_message.message_id)
    if not route:
        await message.reply(t("p_unreachable", partner.lang))
        return
    reporter_chat, code, lang = route
    header = t("reply_from", lang).format(org=html.escape(_org_name(partner.org_id)), code=code)
    try:
        await bot.send_message(reporter_chat, f"<b>{header}</b>\n\n{html.escape(message.text[:3500])}")
    except Exception:  # noqa: BLE001
        await message.reply(t("p_unreachable", partner.lang))
        return
    await message.reply(t("p_delivered", partner.lang))


def setup_from_env(directory: Directory) -> Router:
    from .partners import load_partners

    partners = load_partners(os.environ.get("PARTNERS_FILE"), {o["id"] for o in directory.orgs})
    configure(directory, partners, os.environ.get("REPORT_SALT"))
    cfg.store = open_from_env()
    return router

"""End-to-end report flow through the dispatcher with a fake Telegram session (no network)."""
import asyncio
import datetime as dt
import itertools

import pytest
from aiogram import Bot, Dispatcher
from aiogram.client.session.base import BaseSession
from aiogram.methods import AnswerCallbackQuery, EditMessageText, SendMessage, TelegramMethod
from aiogram.types import CallbackQuery, Chat, Message, Update, User

from straylink_bot import intake
from straylink_bot.data import Directory
from straylink_bot.partners import Partner

USER = User(id=1001, is_bot=False, first_name="Reporter")
STAFF = User(id=2002, is_bot=False, first_name="Staff")
PRIVATE = Chat(id=1001, type="private")
PARTNER_CHAT = Chat(id=-500, type="supergroup", title="Catebi intake")
TOKEN = "123456:TEST-token"
BOT_USER = User(id=123456, is_bot=True, first_name="Straylink")
_ids = itertools.count(100)


class FakeSession(BaseSession):
    def __init__(self):
        super().__init__()
        self.sent: list[TelegramMethod] = []

    async def make_request(self, bot, method, timeout=None):
        self.sent.append(method)
        if isinstance(method, SendMessage):
            chat = PARTNER_CHAT if method.chat_id == PARTNER_CHAT.id else Chat(id=method.chat_id, type="private")
            return Message(message_id=next(_ids), date=dt.datetime.now(), chat=chat, from_user=BOT_USER, text=method.text)
        if isinstance(method, (AnswerCallbackQuery, EditMessageText)):
            return True
        raise AssertionError(f"unexpected method {type(method).__name__}")

    async def close(self):
        pass

    async def stream_content(self, *a, **kw):  # pragma: no cover
        raise NotImplementedError


def msg(text, chat=PRIVATE, user=USER, reply_to=None, **extra):
    return Message(message_id=next(_ids), date=dt.datetime.now(), chat=chat, from_user=user, text=text,
                   reply_to_message=reply_to, **extra)


def cb(data):
    bot_msg = Message(message_id=next(_ids), date=dt.datetime.now(), chat=PRIVATE, from_user=BOT_USER, text="…")
    return CallbackQuery(id=str(next(_ids)), from_user=USER, chat_instance="x", data=data, message=bot_msg)


@pytest.fixture(scope="module")
def dispatcher():
    dp = Dispatcher()
    dp.include_router(intake.router)
    yield dp
    intake.router._parent_router = None  # let other test modules attach it again


@pytest.fixture
def env(dispatcher):
    d = Directory.load()
    intake.configure(d, {"catebi": Partner("catebi", PARTNER_CHAT.id, "en")})
    intake.cfg.limiter._events.clear()
    dp = dispatcher
    session = FakeSession()
    bot = Bot(TOKEN, session=session)
    yield dp, bot, session
    intake.configure(d, {})


def feed(dp, bot, obj):
    update = Update(update_id=next(_ids), message=obj) if isinstance(obj, Message) else \
        Update(update_id=next(_ids), callback_query=obj)
    asyncio.run(dp.feed_update(bot, update))


def texts(session, chat_id):
    out = []
    for m in session.sent:
        if isinstance(m, SendMessage) and m.chat_id == chat_id:
            out.append(m.text)
        if isinstance(m, EditMessageText) and m.chat_id == chat_id:
            out.append(m.text)
    return out


def test_report_reaches_partner_and_reply_comes_back(env):
    dp, bot, session = env
    feed(dp, bot, cb("I:en:injured:tbilisi:cat:catebi"))
    feed(dp, bot, msg("Vake"))
    feed(dp, bot, msg("Cat with a hurt paw at 41.7151, 44.8271, very thin"))
    feed(dp, bot, cb("K:en"))
    feed(dp, bot, cb("Y:en"))
    feed(dp, bot, cb("G:en"))

    partner_msgs = texts(session, PARTNER_CHAT.id)
    assert len(partner_msgs) == 1
    report = partner_msgs[0]
    assert "Vake" in report and "hurt paw" in report
    assert "41.7151" not in report and "[location removed]" in report
    assert "Reply to this message" in report
    user_msgs = texts(session, PRIVATE.id)
    assert any("Exact coordinates" in t for t in user_msgs)
    assert any("Report code" in t for t in user_msgs)

    # The organisation replies to the forwarded report; the reporter receives it.
    sent_report = next(m for m in session.sent if isinstance(m, SendMessage) and m.chat_id == PARTNER_CHAT.id)
    report_msg = Message(message_id=[*intake.cfg.relay._routes][0][1], date=dt.datetime.now(),
                         chat=PARTNER_CHAT, from_user=BOT_USER, text=sent_report.text)
    feed(dp, bot, msg("We are on our way, please wait", chat=PARTNER_CHAT, user=STAFF, reply_to=report_msg))
    assert any("We are on our way" in t for t in texts(session, PRIVATE.id))
    assert any("Delivered" in t for t in texts(session, PARTNER_CHAT.id))


def test_no_contact_means_no_relay(env):
    dp, bot, session = env
    intake.cfg.relay._routes.clear()
    for step in [cb("I:ru:injured:tbilisi:cat:catebi"), msg("Ваке"), msg("Кошка хромает"), cb("K:ru"),
                 cb("N:ru"), cb("G:ru")]:
        feed(dp, bot, step)
    assert "asked not to be contacted" in texts(session, PARTNER_CHAT.id)[0]
    assert intake.cfg.relay._routes == {}


def test_location_pin_is_refused(env):
    from aiogram.types import Location

    dp, bot, session = env
    feed(dp, bot, cb("I:en:injured:tbilisi:cat:catebi"))
    feed(dp, bot, Message(message_id=next(_ids), date=dt.datetime.now(), chat=PRIVATE, from_user=USER,
                          location=Location(latitude=41.7, longitude=44.8)))
    assert any("location pin" in t for t in texts(session, PRIVATE.id))
    assert texts(session, PARTNER_CHAT.id) == []


def test_rate_limit(env):
    dp, bot, session = env
    for _ in range(4):
        for step in [cb("I:en:injured:tbilisi:cat:catebi"), msg("Vake"), msg("details"), cb("K:en"),
                     cb("N:en"), cb("G:en")]:
            feed(dp, bot, step)
    assert len(texts(session, PARTNER_CHAT.id)) == 3
    assert any("Too many reports" in t for t in texts(session, PRIVATE.id))


def test_cancel_sends_nothing(env):
    dp, bot, session = env
    feed(dp, bot, cb("I:en:injured:tbilisi:cat:catebi"))
    feed(dp, bot, msg("Vake"))
    feed(dp, bot, cb("X:en"))
    feed(dp, bot, msg("more text after cancel"))
    assert texts(session, PARTNER_CHAT.id) == []
    assert any("Nothing was sent" in t for t in texts(session, PRIVATE.id))


def test_district_button_is_used_and_recorded(env, tmp_path):
    from straylink_bot.store import ReportStore

    dp, bot, session = env
    intake.cfg.store = ReportStore(tmp_path / "r.db")
    try:
        for step in [cb("I:ru:injured:tbilisi:cat:catebi"), cb("D:ru:vake"), msg("Кошка хромает"),
                     cb("K:ru"), cb("N:ru"), cb("G:ru")]:
            feed(dp, bot, step)
        report = texts(session, PARTNER_CHAT.id)[0]
        assert "Vake" in report  # partner language is English
        assert [r[1:] for r in intake.cfg.store.rows()] == [("tbilisi", "vake")]
    finally:
        intake.cfg.store = None


def test_free_text_district_is_not_stored(env, tmp_path):
    from straylink_bot.store import ReportStore

    dp, bot, session = env
    intake.cfg.store = ReportStore(tmp_path / "r.db")
    try:
        for step in [cb("I:en:injured:tbilisi:cat:catebi"), msg("near the old bridge"), msg("thin cat"),
                     cb("K:en"), cb("N:en"), cb("G:en")]:
            feed(dp, bot, step)
        assert "near the old bridge" in texts(session, PARTNER_CHAT.id)[0]
        assert [r[1:] for r in intake.cfg.store.rows()] == [("tbilisi", None)]
    finally:
        intake.cfg.store = None

import io

import pytest
from PIL import Image

from straylink_bot import intake
from straylink_bot.data import Directory
from straylink_bot.partners import Partner, load_partners
from straylink_bot.privacy import (
    LOCATION_REMOVED,
    RateLimiter,
    ReplyRelay,
    report_code,
    scrub_location,
    strip_metadata,
    user_key,
)
from straylink_bot.texts import T


@pytest.fixture(scope="module")
def d():
    return Directory.load()


@pytest.mark.parametrize("text", [
    "dog near 41.7151, 44.8271 hurt",
    "dog near 41.715123 44.827198",
    "see https://maps.app.goo.gl/AbCdEf123",
    "https://www.google.com/maps/place/@41.7,44.8,17z",
    "yandex.ru/maps/?ll=44.8%2C41.7",
    "https://go.2gis.com/abc",
    "https://www.openstreetmap.org/#map=18/41.71/44.82",
])
def test_scrub_location_removes_points(text):
    clean = scrub_location(text)
    assert LOCATION_REMOVED in clean
    assert "41.71" not in clean.replace(LOCATION_REMOVED, "")


def test_scrub_location_keeps_ordinary_text():
    text = "Saburtalo, near the park. Dog, about 3 years, limping. Call 2 times."
    assert scrub_location(text) == text


def test_strip_metadata_drops_exif():
    img = Image.new("RGB", (40, 30), "red")
    exif = Image.Exif()
    exif[0x010F] = "SecretCam"  # Make
    exif[0x8825] = {1: "N", 2: (41.0, 42.0, 43.0)}  # GPS IFD
    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)
    assert b"SecretCam" in buf.getvalue()

    clean = strip_metadata(buf.getvalue())
    assert b"SecretCam" not in clean
    with Image.open(io.BytesIO(clean)) as out:
        assert not out.getexif()
        assert out.size == (40, 30)


def test_strip_metadata_downscales_large_images():
    buf = io.BytesIO()
    Image.new("RGB", (4000, 1000)).save(buf, format="PNG")
    with Image.open(io.BytesIO(strip_metadata(buf.getvalue()))) as out:
        assert max(out.size) == 1600


def test_user_key_is_salted_and_stable():
    assert user_key(42, b"a") == user_key(42, b"a")
    assert user_key(42, b"a") != user_key(42, b"b")
    assert "42" not in user_key(42, b"a")


def test_report_code_shape():
    codes = {report_code() for _ in range(50)}
    assert len(codes) > 45
    assert all(len(c) == 6 and c.isalnum() and c.isupper() for c in codes)


def test_rate_limiter():
    rl = RateLimiter(limit=2, window=10)
    assert rl.allow("u", now=0)
    assert rl.allow("u", now=1)
    assert not rl.allow("u", now=2)
    assert rl.allow("other", now=2)
    assert rl.allow("u", now=11)


def test_reply_relay_expires():
    relay = ReplyRelay(ttl=10)
    relay.add(-100, 5, 777, "ABC123", "ru", now=0)
    assert relay.get(-100, 5, now=9) == (777, "ABC123", "ru")
    assert relay.get(-100, 6, now=9) is None
    assert relay.get(-100, 5, now=10) is None


def test_load_partners(tmp_path, d):
    f = tmp_path / "partners.yaml"
    f.write_text("catebi:\n  chat_id: -1001\n  lang: ka\n", encoding="utf-8")
    assert load_partners(f, {o["id"] for o in d.orgs}) == {"catebi": Partner("catebi", -1001, "ka")}
    assert load_partners(None, set()) == {}
    f.write_text("nobody:\n  chat_id: 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="nobody"):
        load_partners(f, {o["id"] for o in d.orgs})


def test_report_buttons_only_for_partners_and_fit_limit(d):
    intake.configure(d, {"catebi": Partner("catebi", -1001)})
    try:
        orgs = d.match("injured", "tbilisi", "cat")
        rows = intake.report_rows(orgs, "ru", "injured", "tbilisi", "cat")
        assert [r[0][1].split(":")[-1] for r in rows] == ["catebi"]
        # Worst case over all organisations and situations: callback_data must fit 64 bytes.
        longest = max(
            len(f"I:ru:{s}:{c}:dog:{o['id']}".encode())
            for s in d.labels["situations"] for c in d.cities() for o in d.orgs
        )
        assert longest <= 64
    finally:
        intake.configure(d, {})


def test_partner_text_escapes_user_input(d):
    intake.configure(d, {})
    data = {"situation": "injured", "city": "tbilisi", "species": "dog",
            "district": "<b>Vake</b>", "details": "a & b", "contact": False}
    text = intake.partner_text(data, "ABC123", "en")
    assert "&lt;b&gt;Vake&lt;/b&gt;" in text
    assert "a &amp; b" in text
    assert "ABC123" in text
    assert "asked not to be contacted" in text


def test_report_texts_have_all_languages():
    keys = [k for k in T if k.startswith(("p_", "report_", "ask_", "btn_report", "btn_contact"))]
    assert keys
    for k in keys:
        assert set(T[k]) == {"en", "ru", "ka"}, k

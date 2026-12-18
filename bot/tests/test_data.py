import pytest

from straylink_bot.data import Directory, validate


@pytest.fixture(scope="module")
def d():
    return Directory.load()


def test_data_is_valid(d):
    assert len(d.orgs) >= 5


def test_cat_sterilization_in_tbilisi(d):
    names = [o["name"] for o in d.match("sterilize", "tbilisi", "cat")]
    assert "Catebi" in names
    assert all("cat" in o["species"] for o in d.match("sterilize", "tbilisi", "cat"))


def test_capture_routes_to_documentation(d):
    ids = [o["id"] for o in d.match("capture", "zugdidi", "dog")]
    assert ids == ["zero-strays-georgia"]


def test_fallback_to_all_local_orgs(d):
    # В Батуми нет организаций со стерилизацией: показываем всех в городе.
    ids = [o["id"] for o in d.match("sterilize", "batumi", "cat")]
    assert ids == ["dogcat-batumi"]


def test_unknown_city_gives_nothing(d):
    assert d.match("injured", "gori", "dog") == []


def test_validate_catches_typos(d):
    bad = [dict(d.orgs[0], cities=["tbilissi"])]
    with pytest.raises(ValueError, match="tbilissi"):
        validate(bad, d.labels)


def test_callback_data_fits_telegram_limit(d):
    longest = max(
        len(f"R:ru:{s}:{c}:dog".encode()) for s in d.labels["situations"] for c in d.cities()
    )
    assert longest <= 64

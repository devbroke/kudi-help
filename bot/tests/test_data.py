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
    # No sterilization orgs in Batumi: show everyone in the city.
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


def test_every_city_has_a_map_centre(d):
    import re
    from pathlib import Path

    map_ts = (Path(__file__).resolve().parents[2] / "site" / "src" / "lib" / "map.ts").read_text(encoding="utf-8")
    centres = set(re.findall(r"^\s+(\w+): \[\d", map_ts, re.M))
    assert set(d.labels["cities"]) - {"all"} <= centres


def test_injured_animal_lists_clinics_after_organisations(d):
    found = d.match("injured", "kutaisi", "dog")
    assert found and all(o.get("kind") == "clinic" for o in found)
    tbilisi = d.match("injured", "tbilisi", "dog")
    kinds = [o.get("kind", "organisation") for o in tbilisi]
    assert kinds == sorted(kinds, key=lambda k: k == "clinic")
    assert "clinic" in kinds


def test_clinics_do_not_appear_in_unrelated_fallback(d):
    assert all(o.get("kind") != "clinic" for o in d.match("adopt", "batumi", "dog"))


def test_validate_rejects_bad_phone(d):
    bad = [dict(d.orgs[0], contacts={"phone": "12345"})]
    with pytest.raises(ValueError, match="phone"):
        validate(bad, d.labels)

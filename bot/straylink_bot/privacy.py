"""Privacy helpers for reports. Pure functions and in-memory structures only: nothing touches disk."""
from __future__ import annotations

import hashlib
import hmac
import io
import re
import secrets
import time
from dataclasses import dataclass, field

from PIL import Image

LOCATION_REMOVED = "[location removed]"

# Decimal coordinates such as "41.7151, 44.8271" or "41.7151 44.8271".
_COORDS = re.compile(r"-?\d{1,3}\.\d{3,}\s*[,;\s]\s*-?\d{1,3}\.\d{3,}")
# Links to map services and Telegram location shares.
_MAP_LINKS = re.compile(
    r"(?:https?://)?(?:www\.)?"
    r"(?:maps\.app\.goo\.gl|goo\.gl/maps|google\.[a-z.]+/maps|maps\.google\.[a-z.]+|"
    r"yandex\.[a-z]+/maps|go\.2gis\.com|2gis\.[a-z]+|openstreetmap\.org|osm\.org|"
    r"maps\.apple\.com|waze\.com|what3words\.com|w3w\.co)\S*",
    re.IGNORECASE,
)


def scrub_location(text: str) -> str:
    """Remove exact coordinates and map links: reports carry a district, never a point."""
    text = _MAP_LINKS.sub(LOCATION_REMOVED, text)
    return _COORDS.sub(LOCATION_REMOVED, text)


def strip_metadata(image_bytes: bytes, max_side: int = 1600) -> bytes:
    """Re-encode an image without EXIF/GPS or any other metadata."""
    with Image.open(io.BytesIO(image_bytes)) as img:
        img = img.convert("RGB")
        img.thumbnail((max_side, max_side))
        clean = Image.new("RGB", img.size)
        clean.paste(img)
        out = io.BytesIO()
        clean.save(out, format="JPEG", quality=85, optimize=True)
        return out.getvalue()


def user_key(user_id: int, salt: bytes) -> str:
    """A salted hash of a Telegram user id, for rate limiting without keeping the id."""
    return hmac.new(salt, str(user_id).encode(), hashlib.sha256).hexdigest()[:16]


def report_code() -> str:
    """A short random code so an organisation and a reporter can refer to the same report."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    return "".join(secrets.choice(alphabet) for _ in range(6))


@dataclass
class RateLimiter:
    """At most `limit` events per key in `window` seconds. Memory only."""

    limit: int
    window: float
    _events: dict[str, list[float]] = field(default_factory=dict)

    def allow(self, key: str, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        recent = [t for t in self._events.get(key, []) if now - t < self.window]
        if len(recent) >= self.limit:
            self._events[key] = recent
            return False
        recent.append(now)
        self._events[key] = recent
        return True


@dataclass
class ReplyRelay:
    """Maps a report message in a partner chat to the reporter's chat, for a limited time.

    Kept in memory only and only when the reporter agreed to be contacted.
    A restart forgets everything, which is the intended behaviour.
    """

    ttl: float
    _routes: dict[tuple[int, int], tuple[int, str, str, float]] = field(default_factory=dict)

    def add(self, partner_chat: int, message_id: int, reporter_chat: int, code: str, lang: str = "en",
            now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        self._purge(now)
        self._routes[(partner_chat, message_id)] = (reporter_chat, code, lang, now + self.ttl)

    def get(self, partner_chat: int, message_id: int,
            now: float | None = None) -> tuple[int, str, str] | None:
        """(reporter chat id, report code, reporter language) or None if unknown or expired."""
        now = time.monotonic() if now is None else now
        self._purge(now)
        route = self._routes.get((partner_chat, message_id))
        return route[:3] if route else None

    def _purge(self, now: float) -> None:
        for k in [k for k, route in self._routes.items() if route[3] <= now]:
            del self._routes[k]

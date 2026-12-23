"""YouTube-URL -> Video-ID. Alles Weitere arbeitet nur noch mit der ID."""

import re
from urllib.parse import parse_qs, urlsplit

from .errors import TranscriptError

VIDEO_ID = re.compile(r"[A-Za-z0-9_-]{11}", re.ASCII)
_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
_PATH_PREFIXES = {"shorts", "live", "embed"}


def parse_video_id(url: str) -> str:
    error = TranscriptError("invalid_url", "Das ist keine gültige YouTube-Video-URL.")
    if len(url) > 2048:
        raise error
    try:
        parts = urlsplit(url.strip())
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        raise error from None
    if parts.scheme not in ("http", "https") or port or parts.username or parts.password:
        raise error

    segments = parts.path.strip("/").split("/")
    candidate = ""
    if host == "youtu.be" and len(segments) == 1:
        candidate = segments[0]
    elif host in _HOSTS:
        if segments == ["watch"]:
            values = parse_qs(parts.query).get("v", [])
            candidate = values[0] if len(values) == 1 else ""
        elif len(segments) == 2 and segments[0] in _PATH_PREFIXES:
            candidate = segments[1]
    if not VIDEO_ID.fullmatch(candidate):
        raise error
    return candidate


def canonical_url(video_id: str) -> str:
    if not VIDEO_ID.fullmatch(video_id):
        raise ValueError("ungültige Video-ID")
    return f"https://www.youtube.com/watch?v={video_id}"

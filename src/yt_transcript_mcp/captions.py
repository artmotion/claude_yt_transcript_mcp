"""Auswahl der Untertitelspur und Parser für YouTubes json3-Format."""

import json
import re
from itertools import pairwise
from typing import Any

Segment = dict[str, Any]  # {"start": float, "duration": float, "text": str}

_TRACK_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,80}", re.ASCII)
_ORIGINAL_PREFERENCE = 10  # yt-dlp: language_preference der Original-Tonspur


def base_lang(code: str | None) -> str | None:
    return code.split("-")[0].lower() if code else None


def _auto_originals(info: dict[str, Any]) -> list[str]:
    return [
        key
        for key in (info.get("automatic_captions") or {})
        if key.endswith("-orig") and _TRACK_KEY.fullmatch(key)
    ]


def _manual_keys(info: dict[str, Any]) -> list[str]:
    return [
        key
        for key in (info.get("subtitles") or {})
        if key != "live_chat" and _TRACK_KEY.fullmatch(key)
    ]


def original_language(info: dict[str, Any]) -> str | None:
    """Sprache der Original-Tonspur, `None` wenn YouTube sie nicht verrät.

    Bei synchronisierten Videos gibt es mehrere `-orig`-Spuren (eine je Tonspur).
    Darum hat die Kennzeichnung der Tonspur selbst Vorrang.
    """
    for fmt in info.get("formats") or []:
        if fmt.get("language") and fmt.get("language_preference") == _ORIGINAL_PREFERENCE:
            return base_lang(fmt["language"])
    originals = _auto_originals(info)
    if len(originals) == 1:
        return base_lang(originals[0])
    if info.get("language"):
        return base_lang(info["language"])
    if originals:
        return base_lang(originals[0])
    manual = {base_lang(key) for key in _manual_keys(info)}
    return manual.pop() if len(manual) == 1 else None


def choose_track(info: dict[str, Any], lang: str | None) -> tuple[str, str] | None:
    """(`manual`|`auto`, Spur-Schlüssel), nie eine maschinell übersetzte Spur."""
    if not lang:
        return None
    manual = [key for key in _manual_keys(info) if base_lang(key) == lang]
    if manual:
        # Exakter Code zuerst ("de" vor "de-DE" vor benannten Zusatzspuren)
        return "manual", min(manual, key=lambda key: (key.lower() != lang, len(key), key))
    auto = [key for key in _auto_originals(info) if base_lang(key) == lang]
    return ("auto", min(auto, key=len)) if auto else None


def list_tracks(info: dict[str, Any]) -> list[dict[str, str]]:
    tracks = [{"kind": "manual", "lang": key} for key in _manual_keys(info)]
    return tracks + [
        {"kind": "auto", "lang": key.removesuffix("-orig")} for key in _auto_originals(info)
    ]


def parse_json3(raw: str | bytes) -> list[Segment]:
    """json3-Events -> Segmente. Leere und reine Zeilenumbruch-Events entfallen."""
    data = json.loads(raw)
    segments: list[Segment] = []
    for event in data.get("events") or []:
        text = "".join(seg.get("utf8") or "" for seg in event.get("segs") or [])
        text = " ".join(text.replace("\u200b", "").split())
        if not text:
            continue
        start = (event.get("tStartMs") or 0) / 1000
        segments.append(
            {"start": start, "duration": (event.get("dDurationMs") or 0) / 1000, "text": text}
        )
    # Auto-Untertitel überlappen sich in der Anzeige: Ende auf den nächsten Start kürzen.
    for current, following in pairwise(segments):
        gap = following["start"] - current["start"]
        if 0 < gap < current["duration"]:
            current["duration"] = round(gap, 3)
    return segments

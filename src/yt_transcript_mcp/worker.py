"""Einmal-Prozess um yt-dlp: Video-ID als Argument, Ergebnis als JSON auf stdout.

Eigener Prozess, damit der Server ihn bei Timeout hart beenden kann und fremde
Daten nicht im langlebigen Serverprozess verarbeitet werden.
"""

import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, YoutubeDLError

from .captions import choose_track, list_tracks, original_language, parse_json3
from .urls import canonical_url

MAX_SUBTITLE_BYTES = 20 * 1024 * 1024

# Reihenfolge zählt: "Sign in to confirm" kommt bei Alter und Bot-Check vor.
_PATTERNS = (
    ("age_restricted", ("confirm your age", "age-restricted", "inappropriate for some users")),
    (
        "bot_check",
        # Letzteres schickt YouTube gesperrten IPs, auch wenn das Video existiert.
        ("not a bot", "http error 429", "too many requests", "this content isn't available"),
    ),
    ("members_only", ("members-only", "members only", "join this channel", "available to this ch")),
    ("private", ("private video", "video is private")),
    ("live_in_progress", ("live event will begin", "premieres in", "premiere will begin")),
    ("unavailable", ("video unavailable", "not available", "has been removed", "been terminated")),
)
_AVAILABILITY = {
    "private": "private",
    "needs_auth": "age_restricted",
    "subscriber_only": "members_only",
    "premium_only": "members_only",
}


class Log:
    """Sammelt Meldungen zur Fehlererkennung. PO-Token stehen nur in Debug-Zeilen."""

    def __init__(self) -> None:
        self.messages: list[str] = []

    def debug(self, message: str) -> None:
        pass

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        self.messages.append(message)

    error = warning


def classify(messages: list[str]) -> str | None:
    text = "\n".join(messages).lower().replace("\u2019", "'")
    for code, needles in _PATTERNS:
        if any(needle in text for needle in needles):
            return code
    return None


def options(log: Log, workdir: str, pot_url: str, proxy: str) -> dict[str, Any]:
    opts: dict[str, Any] = {
        "logger": log,
        "quiet": True,
        "noprogress": True,
        "skip_download": True,
        "noplaylist": True,
        "ignore_no_formats_error": True,
        "writesubtitles": True,
        "writeautomaticsub": True,
        "subtitlesformat": "json3",
        "allowed_extractors": ["^youtube$"],
        "paths": {"home": workdir},
        "cachedir": False,
        "socket_timeout": 20,
        "retries": 2,
        "extractor_retries": 2,
        "max_filesize": MAX_SUBTITLE_BYTES,
        "extractor_args": {"youtube": {"skip": ["translated_subs"]}},
    }
    if proxy:
        opts["proxy"] = proxy
    if pot_url:
        opts["extractor_args"]["youtubepot-bgutilhttp"] = {"base_url": [pot_url]}
    return opts


def summarize(info: dict[str, Any]) -> dict[str, Any]:
    return {
        "video_id": info.get("id"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "duration": info.get("duration"),
        "upload_date": info.get("upload_date"),
        "description": (info.get("description") or "")[:5000],
        "chapters": [
            {"start": c.get("start_time") or 0, "title": c.get("title")}
            for c in (info.get("chapters") or [])[:500]
        ],
        "language": original_language(info),
        "tracks": list_tracks(info),
    }


def _fetch(ydl: YoutubeDL, track: dict[str, Any], workdir: str) -> list[dict[str, Any]]:
    target = Path(workdir) / "track.json3"
    ydl.dl(str(target), dict(track), subtitle=True)
    if not target.exists():
        raise DownloadError("subtitle file missing")
    return parse_json3(target.read_bytes())


def extract(video_id: str, allowed: tuple[str, ...], max_seconds: int) -> dict[str, Any]:
    log = Log()
    with tempfile.TemporaryDirectory() as workdir:
        opts = options(
            log, workdir, os.environ.get("POT_PROVIDER_URL", ""), os.environ.get("HTTPS_PROXY", "")
        )
        with YoutubeDL(opts) as ydl:
            try:
                info = ydl.extract_info(canonical_url(video_id), download=False)
            except DownloadError as exc:
                log.warning(str(exc))
                _debug(log)
                return {"error": classify(log.messages) or "upstream_error"}
            if not info:
                return {"error": classify(log.messages) or "upstream_error"}

            meta = summarize(info)
            result: dict[str, Any] = {"meta": meta}
            if info.get("live_status") in ("is_live", "is_upcoming"):
                return {**result, "error": "live_in_progress"}
            if blocked := _AVAILABILITY.get(info.get("availability") or ""):
                return {**result, "error": blocked}
            if (meta["duration"] or 0) > max_seconds:
                return {**result, "error": "too_long"}
            if meta["language"] and meta["language"] not in allowed:
                return {**result, "error": "unsupported_language"}

            track = choose_track(info, meta["language"])
            if track is None:
                # Keine Spur gefunden: echter Befund oder nur blockiert?
                _debug(log)
                blocked = classify(log.messages) if not info.get("formats") else None
                # Nur Meldungen zu Untertiteln: PO-Token-Hinweise zu Videoformaten sind normal.
                hints = [m.lower() for m in log.messages]
                pot = any("po token" in m and "subtitles" in m for m in hints)
                return {**result, "error": blocked or ("bot_check" if pot else "no_captions")}
            kind, key = track
            source = info["subtitles"] if kind == "manual" else info["automatic_captions"]
            json3 = next((f for f in source[key] if f.get("ext") == "json3"), None)
            try:
                segments = _fetch(ydl, json3, workdir) if json3 else []
            except (YoutubeDLError, ValueError, OSError) as exc:
                log.warning(str(exc))
                _debug(log)
                return {**result, "error": classify(log.messages) or "upstream_error"}
            if not segments:
                # Leere Antwort trotz vorhandener Spur: typisch für fehlenden PO-Token
                _debug(log)
                return {**result, "error": "bot_check"}
            return {**result, "source": f"{kind}_captions", "segments": segments}


def _debug(log: Log) -> None:
    for message in log.messages[-10:]:
        print(message[:500].replace("\n", " "), file=sys.stderr)


def main() -> None:
    video_id, langs, max_seconds = sys.argv[1:4]
    # yt-dlp und Plugins dürfen nicht in die JSON-Ausgabe schreiben.
    out, sys.stdout = sys.stdout, sys.stderr
    json.dump(extract(video_id, tuple(langs.split(",")), int(max_seconds)), out)


if __name__ == "__main__":
    main()

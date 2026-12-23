"""Ablauf: Cache -> yt-dlp (Stage A) -> Gemini (Stage B)."""

import asyncio
import contextlib
import json
import logging
import os
import sys
import time
from collections import deque
from typing import Any

from .cache import DAY, Cache
from .captions import Segment, base_lang
from .config import Config
from .errors import TranscriptError
from .gemini import CHUNK_SECONDS, Gemini

log = logging.getLogger("yt_transcript_mcp")

MESSAGES = {
    "unsupported_language": "Die Originalsprache ist weder Deutsch noch Englisch.",
    "no_captions": "Das Video hat keine Untertitel in der Originalsprache.",
    "private": "Das Video ist privat.",
    "age_restricted": "Das Video ist altersbeschränkt oder verlangt eine Anmeldung.",
    "members_only": "Das Video ist nur für Kanalmitglieder oder Premium.",
    "live_in_progress": "Livestream oder Premiere läuft noch oder hat noch nicht begonnen.",
    "too_long": "Das Video ist länger als das eingestellte Limit.",
    "bot_check": "YouTube blockt den Abruf gerade (Bot-Check oder PO-Token). Später versuchen.",
    "unavailable": "Das Video ist nicht verfügbar.",
    "upstream_error": "YouTube hat den Abruf nicht beantwortet.",
}
# Dauerhafte Befunde länger merken, vorübergehende gar nicht.
_NEGATIVE_TTL = {"unsupported_language": 30 * DAY, "too_long": DAY, "no_captions": DAY}
_POSITIVE_TTL = 90 * DAY
_PAUSE = 2.0
_MAX_OUTPUT = 64 * 1024 * 1024
# Der Worker bekommt nur, was er braucht, insbesondere keinen Gemini-Key.
_WORKER_ENV = (
    "PATH", "HOME", "LANG", "TMPDIR", "HTTPS_PROXY", "NO_PROXY", "POT_PROVIDER_URL",
    "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "XDG_CACHE_HOME", "VIRTUAL_ENV",
)  # fmt: skip


def failure(code: str) -> TranscriptError:
    return TranscriptError(code, MESSAGES.get(code, MESSAGES["upstream_error"]))


class Service:
    def __init__(self, config: Config, cache: Cache, gemini: Gemini | None = None) -> None:
        self._config = config
        self._cache = cache
        self._gemini = gemini
        self._lock = asyncio.Lock()
        self._gemini_lock = asyncio.Lock()
        self._recent: deque[float] = deque()
        self._jobs: dict[str, asyncio.Task[dict[str, Any]]] = {}

    # --- Stage A -----------------------------------------------------------

    async def lookup(self, video_id: str) -> dict[str, Any]:
        """Ergebnis des Workers: `meta`, dazu `segments`+`source` oder `error`."""
        key = f"yt:{video_id}"
        if (hit := self._cache.get(key)) is not None:
            return hit
        async with self._lock:  # YouTube nie parallel abfragen
            if (hit := self._cache.get(key)) is not None:
                return hit
            await self._throttle()
            result = await self._run_worker(video_id)
        error = result.get("error")
        ttl = _NEGATIVE_TTL.get(error, 0) if error else _POSITIVE_TTL
        if ttl:
            self._cache.put(key, result, ttl)
        log.info("video=%s result=%s", video_id, error or result.get("source"))
        return result

    async def _throttle(self) -> None:
        now = time.monotonic()
        while self._recent and self._recent[0] < now - 3600:
            self._recent.popleft()
        if len(self._recent) >= self._config.max_extractions_per_hour:
            raise TranscriptError("rate_limited", "Stundenlimit für YouTube-Abrufe erreicht.")
        if self._recent and (wait := self._recent[-1] + _PAUSE - now) > 0:
            await asyncio.sleep(wait)
        self._recent.append(time.monotonic())

    async def _run_worker(self, video_id: str) -> dict[str, Any]:
        process = await asyncio.create_subprocess_exec(
            sys.executable, "-m", "yt_transcript_mcp.worker",
            video_id, ",".join(self._config.allowed_langs), str(self._config.max_video_seconds),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            env={k: os.environ[k] for k in _WORKER_ENV if k in os.environ},
            start_new_session=True,
        )  # fmt: skip
        try:
            stdout, _ = await asyncio.wait_for(
                process.communicate(), timeout=self._config.extract_timeout
            )
        except TimeoutError:
            log.warning("video=%s worker timeout", video_id)
            return {"error": "upstream_error"}
        finally:
            # Ganze Prozessgruppe, sonst überlebt ein von yt-dlp gestartetes Deno.
            with contextlib.suppress(ProcessLookupError):
                os.killpg(process.pid, 9)
            await process.wait()
        if process.returncode != 0 or len(stdout) > _MAX_OUTPUT:
            log.error("video=%s worker exit=%s", video_id, process.returncode)
            return {"error": "upstream_error"}
        return json.loads(stdout)

    # --- Stage B -----------------------------------------------------------

    async def _gemini_transcript(self, video_id: str, meta: dict[str, Any]) -> dict[str, Any]:
        key = f"gemini:{video_id}"
        if (hit := self._cache.get(key)) is not None:
            return hit
        job = self._jobs.get(video_id)
        if job is None:
            job = asyncio.create_task(self._run_gemini(video_id, meta))
            self._jobs[video_id] = job
            job.add_done_callback(lambda task: self._finish(video_id, task))
        done, _ = await asyncio.wait({job}, timeout=self._config.gemini_wait)
        if not done:
            raise TranscriptError(
                "in_progress",
                "Gemini transkribiert noch. In etwa einer Minute mit denselben Parametern "
                "erneut aufrufen, fertige Abschnitte bleiben gespeichert.",
            )
        return job.result()

    def _finish(self, video_id: str, task: asyncio.Task[dict[str, Any]]) -> None:
        self._jobs.pop(video_id, None)
        if not task.cancelled() and (exc := task.exception()):
            log.warning("video=%s gemini failed: %s", video_id, exc)

    async def _run_gemini(self, video_id: str, meta: dict[str, Any]) -> dict[str, Any]:
        if self._gemini is None:
            raise failure("no_captions")
        duration = int(meta.get("duration") or 0)
        if duration <= 0:
            raise failure("upstream_error")
        lang = meta.get("language")
        segments: list[Segment] = []
        async with self._gemini_lock:
            for offset in range(0, duration, CHUNK_SECONDS):
                length = min(CHUNK_SECONDS, duration - offset)
                part_key = f"gemini:{video_id}:{offset}"
                if (part := self._cache.get(part_key)) is None:
                    part = await self._gemini.chunk(video_id, offset, length)
                    self._cache.put(part_key, part, DAY)
                found, rows = part
                if lang is None and rows:
                    lang = base_lang(found)
                    if lang not in self._config.allowed_langs:
                        raise failure("unsupported_language")
                segments.extend(rows)
        if not segments:
            raise TranscriptError("no_speech", "Gemini hat im Video keine Sprache erkannt.")
        result = {"source": "gemini", "language": lang, "segments": segments}
        self._cache.put(f"gemini:{video_id}", result, _POSITIVE_TTL)
        return result

    # --- Öffentlich --------------------------------------------------------

    async def info(self, video_id: str) -> dict[str, Any]:
        result = await self.lookup(video_id)
        if "meta" not in result:
            raise failure(result["error"])
        return result["meta"]

    async def transcript(self, video_id: str, source: str) -> dict[str, Any]:
        result = await self.lookup(video_id)
        error, meta = result.get("error"), result.get("meta")
        if source != "gemini" and not error:
            return {
                "meta": meta,
                "source": result["source"],
                "language": meta["language"],
                "segments": result["segments"],
            }
        # Gemini nur bei öffentlichen Videos mit bekannter Länge und erlaubter Sprache.
        possible = error in (None, "no_captions", "bot_check", "upstream_error")
        if source == "captions" or not possible or not meta or self._gemini is None:
            if source == "gemini" and self._gemini is None:
                raise TranscriptError("gemini_disabled", "Es ist kein GEMINI_API_KEY gesetzt.")
            raise failure(error or "upstream_error")
        return {"meta": meta, **await self._gemini_transcript(video_id, meta)}

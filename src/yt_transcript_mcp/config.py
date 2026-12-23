"""Konfiguration aus Umgebungsvariablen."""

import os
from dataclasses import dataclass, field


def _int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name, "").strip()
    if not raw:
        return default
    value = int(raw)
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} muss zwischen {minimum} und {maximum} liegen")
    return value


@dataclass(frozen=True)
class Config:
    pot_provider_url: str = ""
    proxy: str = ""
    cache_path: str = "/data/cache.sqlite"
    gemini_api_key: str = field(default="", repr=False)
    gemini_model: str = "gemini-3.8-flash"
    allowed_langs: tuple[str, ...] = ("de", "en")
    max_video_seconds: int = 4 * 3600
    extract_timeout: int = 150
    max_extractions_per_hour: int = 60
    gemini_wait: int = 90
    allowed_hosts: tuple[str, ...] = ("127.0.0.1:8010", "localhost:8010")
    host: str = "127.0.0.1"
    port: int = 8010

    @classmethod
    def from_env(cls) -> "Config":
        env = os.environ
        hosts = tuple(h.strip() for h in env.get("ALLOWED_HOSTS", "").split(",") if h.strip())
        return cls(
            pot_provider_url=env.get("POT_PROVIDER_URL", ""),
            proxy=env.get("HTTPS_PROXY", ""),
            cache_path=env.get("CACHE_PATH", cls.cache_path),
            gemini_api_key=env.get("GEMINI_API_KEY", "").strip(),
            gemini_model=env.get("GEMINI_MODEL", "").strip() or cls.gemini_model,
            max_video_seconds=_int("MAX_VIDEO_SECONDS", cls.max_video_seconds, 60, 12 * 3600),
            extract_timeout=_int("EXTRACT_TIMEOUT", cls.extract_timeout, 10, 600),
            max_extractions_per_hour=_int(
                "MAX_EXTRACTIONS_PER_HOUR", cls.max_extractions_per_hour, 1, 1000
            ),
            allowed_hosts=cls.allowed_hosts + hosts,
            host=env.get("LISTEN_HOST", cls.host),
            port=_int("LISTEN_PORT", cls.port, 1, 65535),
        )

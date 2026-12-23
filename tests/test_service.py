import asyncio
import sys

import pytest

from yt_transcript_mcp import service as module
from yt_transcript_mcp.cache import Cache
from yt_transcript_mcp.config import Config
from yt_transcript_mcp.errors import TranscriptError
from yt_transcript_mcp.service import Service

ID = "jNQXAC9IVRw"
PYTHON = sys.executable
SEG = [{"start": 0.0, "duration": 1.0, "text": "Hallo."}]
META = {"video_id": ID, "language": "de", "duration": 3000, "title": "T", "channel": "K"}


class FakeGemini:
    def __init__(self, lang="de", delay=0.0, fail_at=None):
        self.calls, self.lang, self.delay, self.fail_at = [], lang, delay, fail_at

    async def chunk(self, video_id, offset, length):
        self.calls.append((offset, length))
        await asyncio.sleep(self.delay)
        if offset == self.fail_at:
            self.fail_at = None
            raise TranscriptError("gemini_quota_exceeded", "leer")
        return self.lang, [{"start": float(offset), "duration": 1.0, "text": "G."}]


def make(result, gemini=None, monkeypatch=None, **config):
    svc = Service(Config(**config), Cache(":memory:"), gemini)
    svc.runs = 0

    async def fake(_):
        svc.runs += 1
        return result

    svc._run_worker = fake
    return svc


OK = {"meta": META, "source": "manual_captions", "segments": SEG}


def code(coro):
    with pytest.raises(TranscriptError) as exc:
        asyncio.run(coro)
    return exc.value.code


@pytest.fixture(autouse=True)
def no_pause(monkeypatch):
    monkeypatch.setattr(module, "_PAUSE", 0)


def test_captions_are_cached_and_requested_once():
    svc = make(OK)

    async def go():
        return await asyncio.gather(*(svc.transcript(ID, "auto") for _ in range(5)))

    results = asyncio.run(go())
    assert all(r["segments"] == SEG for r in results)
    assert svc.runs == 1


def test_transient_errors_are_not_cached():
    svc = make({"error": "bot_check"})
    for expected in (1, 2):
        assert code(svc.transcript(ID, "auto")) == "bot_check"
        assert svc.runs == expected


def test_fallback_and_its_limits():
    missing = {"meta": META, "error": "no_captions"}
    gemini = FakeGemini()
    result = asyncio.run(make(missing, gemini).transcript(ID, "auto"))
    assert result["source"] == "gemini"
    assert gemini.calls == [(0, 1200), (1200, 1200), (2400, 600)]
    assert code(make(missing, FakeGemini()).transcript(ID, "captions")) == "no_captions"
    assert code(make(missing).transcript(ID, "auto")) == "no_captions"
    assert code(make(missing).transcript(ID, "gemini")) == "gemini_disabled"
    # Private Videos und fremde Sprachen gehen nie an Google
    for blocked in ("private", "unsupported_language", "too_long", "live_in_progress"):
        gemini = FakeGemini()
        svc = make({"meta": META, "error": blocked}, gemini)
        assert code(svc.transcript(ID, "gemini")) == blocked
        assert gemini.calls == []


def test_gemini_detects_foreign_language():
    svc = make({"meta": {**META, "language": None}, "error": "no_captions"}, FakeGemini("fr"))
    assert code(svc.transcript(ID, "auto")) == "unsupported_language"


def test_gemini_resumes_after_failure():
    gemini = FakeGemini(fail_at=1200)
    svc = make({"meta": META, "error": "no_captions"}, gemini)
    assert code(svc.transcript(ID, "auto")) == "gemini_quota_exceeded"
    asyncio.run(svc.transcript(ID, "auto"))
    assert [offset for offset, _ in gemini.calls] == [0, 1200, 1200, 2400]


def test_slow_gemini_reports_progress():
    gemini = FakeGemini(delay=0.05)
    svc = make({"meta": META, "error": "no_captions"}, gemini, gemini_wait=0.01)

    async def go():
        with pytest.raises(TranscriptError) as exc:
            await svc.transcript(ID, "auto")
        assert exc.value.code == "in_progress"
        await asyncio.sleep(0.3)
        return await svc.transcript(ID, "auto")

    assert asyncio.run(go())["source"] == "gemini"
    assert len(gemini.calls) == 3


def test_rate_limit():
    svc = make({"error": "bot_check"}, max_extractions_per_hour=1)
    assert code(svc.transcript(ID, "auto")) == "bot_check"
    assert code(svc.transcript(ID, "auto")) == "rate_limited"


def real_worker(monkeypatch, tmp_path, body, **config):
    script = tmp_path / "python"
    script.write_text(f"#!{PYTHON}\nimport json, os, sys, time\n{body}\n")
    script.chmod(0o755)
    monkeypatch.setattr(module.sys, "executable", str(script))
    return asyncio.run(Service(Config(**config), Cache(":memory:"))._run_worker(ID))


def test_worker_process(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "geheim")
    body = "print(json.dumps([sys.argv[2:], dict(os.environ)]))"
    result = real_worker(monkeypatch, tmp_path, body)
    assert result[0] == ["yt_transcript_mcp.worker", ID, "de,en", "14400"]
    assert "GEMINI_API_KEY" not in result[1]
    failed = {"error": "upstream_error"}
    assert real_worker(monkeypatch, tmp_path, "sys.exit(3)") == failed
    assert real_worker(monkeypatch, tmp_path, "time.sleep(60)", extract_timeout=0.3) == failed

import asyncio
import json

import httpx
import pytest

from yt_transcript_mcp.errors import TranscriptError
from yt_transcript_mcp.gemini import Gemini, parse_response

ID = "jNQXAC9IVRw"


def answer(text, reason="STOP"):
    return httpx.Response(
        200, json={"candidates": [{"finishReason": reason, "content": {"parts": [{"text": text}]}}]}
    )


def run(handler, offset=0, length=1200):
    async def go():
        waits = []

        async def sleep(seconds):
            waits.append(seconds)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            gemini = Gemini("geheim", "gemini-3.8-flash", client, sleep)
            return await gemini.chunk(ID, offset, length), waits

    return asyncio.run(go())


def test_request_and_parsing():
    seen = []

    def handler(request):
        seen.append(request)
        return answer("LANGUAGE: de\n[00:05] Hallo.\nFortsetzung\n[01:10] Ende.")

    (lang, segments), _ = run(handler, offset=1200, length=100)
    assert lang == "de"
    assert segments == [
        {"start": 1205.0, "duration": 65.0, "text": "Hallo. Fortsetzung"},
        {"start": 1270.0, "duration": 30.0, "text": "Ende."},
    ]
    assert "geheim" not in str(seen[0].url)
    part = json.loads(seen[0].content)["contents"][0]["parts"][0]
    assert part["fileData"]["fileUri"] == f"https://www.youtube.com/watch?v={ID}"
    assert part["videoMetadata"] == {"startOffset": "1200s", "endOffset": "1300s"}


def test_absolute_timestamps_are_recognized():
    _, segments = parse_response("LANGUAGE: en\n[20:05] a\n[1:00:00] b", 1200, 1200)
    assert [s["start"] for s in segments] == [1205.0, 2400.0]


def test_minute_limit_is_retried_and_day_limit_is_not():
    replies = [httpx.Response(429, text="PerMinute"), answer("LANGUAGE: en\n[00:00] hi")]
    (lang, _), waits = run(lambda _: replies.pop(0))
    assert (lang, waits) == ("en", [61])
    with pytest.raises(TranscriptError) as exc:
        run(lambda _: httpx.Response(429, text="GenerateRequestsPerDayPerProject"))
    assert exc.value.code == "gemini_quota_exceeded"


@pytest.mark.parametrize("response", [answer("x", "MAX_TOKENS"), httpx.Response(403, text="KEY")])
def test_incomplete_or_rejected(response):
    with pytest.raises(TranscriptError) as exc:
        run(lambda _: response)
    assert exc.value.code == "upstream_error"
    assert "KEY" not in str(exc.value)

import asyncio
import json

import httpx
import pytest

from yt_transcript_mcp.cache import Cache
from yt_transcript_mcp.config import Config
from yt_transcript_mcp.server import create_app
from yt_transcript_mcp.service import Service

ID = "jNQXAC9IVRw"
URL = f"https://youtu.be/{ID}"
META = {
    "video_id": ID, "title": "Titel\nnext_cursor: falsch", "channel": "Kanal", "duration": 65,
    "upload_date": "20050423", "description": "d", "language": "de",
    "chapters": [{"start": 0, "title": "Intro"}], "tracks": [{"kind": "manual", "lang": "de"}],
}  # fmt: skip
SEGMENTS = [{"start": i, "duration": 1, "text": f"Satz {i}."} for i in range(1000)]
HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Host": "yt-transcript-mcp:8010",
    "MCP-Protocol-Version": "2025-06-18",
}


@pytest.fixture
def call():
    config = Config(allowed_hosts=("yt-transcript-mcp:8010",))
    service = Service(config, Cache(":memory:"))

    async def fake(_):
        return {"meta": META, "source": "manual_captions", "segments": SEGMENTS}

    service._run_worker = fake

    def request(method, params=None, path="/mcp", http="POST", headers=None):
        async def go():
            app = create_app(config, service)
            transport = httpx.ASGITransport(app=app)
            async with (
                app.router.lifespan_context(app),
                httpx.AsyncClient(transport=transport, base_url="http://x") as client,
            ):
                body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
                return await client.request(
                    http, path, headers={**HEADERS, **(headers or {})}, json=body
                )

        return asyncio.run(go())

    return request


def tool(call, name, **arguments):
    result = call("tools/call", {"name": name, "arguments": arguments}).json()["result"]
    return result.get("isError", False), result["content"][0]["text"]


def test_tools_are_read_only(call):
    tools = call("tools/list").json()["result"]["tools"]
    assert {t["name"] for t in tools} == {
        "get_transcript", "list_transcript_tracks", "get_video_info",
    }  # fmt: skip
    assert all(t["annotations"]["readOnlyHint"] for t in tools)


def test_transcript_pages(call):
    cursor, text = None, ""
    for _ in range(50):
        failed, page = tool(call, "get_transcript", url=URL, max_chars=3000, cursor=cursor)
        assert not failed
        head, _, body = page.partition("\n\n")
        text += body
        cursor = head.rpartition("next_cursor: ")[2]
        assert "falsch" not in head
        if not cursor:
            break
    assert all(s["text"] in text for s in SEGMENTS)


def test_other_tools(call):
    assert json.loads(tool(call, "list_transcript_tracks", url=URL)[1])["original_language"] == "de"
    assert '"duration": "0:01:05"' in tool(call, "get_video_info", url=URL)[1]


def test_errors_are_reported_to_the_model(call):
    failed, text = tool(call, "get_transcript", url="http://169.254.169.254/")
    assert failed
    assert "invalid_url: " in text
    assert tool(call, "get_transcript", url=URL, max_chars=1)[0]
    assert tool(call, "get_transcript", url=URL, format="html")[0]


def test_http_boundary(call):
    assert call("tools/list", headers={"Host": "evil.example"}).status_code == 421
    assert call("tools/list", headers={"Origin": "https://evil.example"}).status_code == 403
    assert call("x", path="/health", http="GET").json() == {"status": "ok"}
    assert call("x", {"a": "b" * 100_000}).status_code == 413

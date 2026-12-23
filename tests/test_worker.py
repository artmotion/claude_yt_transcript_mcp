import json

import pytest
from yt_dlp.utils import DownloadError

from yt_transcript_mcp import worker

ID = "jNQXAC9IVRw"
JSON3 = json.dumps({"events": [{"tStartMs": 0, "dDurationMs": 1000, "segs": [{"utf8": "Hi"}]}]})


def video(**extra):
    return {
        "id": ID,
        "title": "T",
        "duration": 60,
        "formats": [{"format_id": "1"}],
        "subtitles": {},
        "automatic_captions": {"en-orig": [{"ext": "json3", "url": "https://www.youtube.com/x"}]},
        **extra,
    }


@pytest.fixture
def fake(monkeypatch):
    def install(info=None, error=None, subtitle=JSON3, warning=None):
        class FakeYDL:
            def __init__(self, opts):
                self.log = opts["logger"]

            def __enter__(self):
                return self

            def __exit__(self, *_):
                return None

            def extract_info(self, url, download):
                assert url == f"https://www.youtube.com/watch?v={ID}"
                assert download is False
                if warning:
                    self.log.warning(warning)
                if error:
                    raise DownloadError(error)
                return info

            def dl(self, name, info, subtitle):
                with open(name, "w") as handle:
                    handle.write(content)

        content = subtitle
        monkeypatch.setattr(worker, "YoutubeDL", FakeYDL)
        return worker.extract(ID, ("de", "en"), 3600)

    return install


def test_success(fake):
    result = fake(video())
    assert result["source"] == "auto_captions"
    assert result["segments"] == [{"start": 0.0, "duration": 1.0, "text": "Hi"}]
    assert result["meta"]["language"] == "en"


@pytest.mark.parametrize(
    ("changes", "code"),
    [
        ({"live_status": "is_live"}, "live_in_progress"),
        ({"live_status": "is_upcoming"}, "live_in_progress"),
        ({"availability": "subscriber_only"}, "members_only"),
        ({"duration": 9999}, "too_long"),
        ({"automatic_captions": {"fr-orig": []}}, "unsupported_language"),
        ({"automatic_captions": {}}, "no_captions"),
    ],
)
def test_findings(fake, changes, code):
    assert fake(video(**changes))["error"] == code


@pytest.mark.parametrize(
    ("message", "code"),
    [
        ("Private video. Sign in if you've been granted access", "private"),
        ("Sign in to confirm your age. This video may be inappropriate", "age_restricted"),
        ("Sign in to confirm you\u2019re not a bot", "bot_check"),
        ("HTTP Error 429: Too Many Requests", "bot_check"),
        ("Join this channel to get access to members-only content", "members_only"),
        ("This live event will begin in 3 hours", "live_in_progress"),
        ("Video unavailable", "unavailable"),
        ("Video unavailable. This content isn\u2019t available", "bot_check"),
        ("irgendwas", "upstream_error"),
    ],
)
def test_download_errors(fake, message, code):
    assert fake(error=message) == {"error": code}


def test_empty_subtitle_and_missing_token(fake):
    assert fake(video(), subtitle='{"events": []}')["error"] == "bot_check"
    assert fake(video(), subtitle="")["error"] == "upstream_error"
    missing = "There are missing subtitles languages because a PO token was not provided."
    assert fake(video(automatic_captions={}), warning=missing)["error"] == "bot_check"
    harmless = "mweb client https formats require a GVS PO Token"
    assert fake(video(automatic_captions={}), warning=harmless)["error"] == "no_captions"


def test_ytdlp_accepts_the_options(tmp_path):
    """Mit dem echten YoutubeDL, ohne Netz: Optionen gültig, Plugin geladen."""
    opts = worker.options(worker.Log(), str(tmp_path), "http://pot-provider:4416", "")
    from yt_dlp import YoutubeDL

    with YoutubeDL(opts) as ydl:
        assert not ydl.params.get("exec_cmd")
        from yt_dlp.extractor.youtube.pot._registry import _pot_providers

        assert "BgUtilHTTP" in _pot_providers.value

import pytest

from yt_transcript_mcp.errors import TranscriptError
from yt_transcript_mcp.urls import canonical_url, parse_video_id

ID = "jNQXAC9IVRw"


@pytest.mark.parametrize(
    "url",
    [
        f"https://www.youtube.com/watch?v={ID}",
        f"http://youtube.com/watch?v={ID}&t=42s&list=PL123&index=3",
        f"https://m.youtube.com/watch?app=desktop&v={ID}",
        f"https://music.youtube.com/watch?v={ID}",
        f"https://youtu.be/{ID}?si=abc",
        f"https://www.youtube.com/shorts/{ID}",
        f"https://www.youtube.com/live/{ID}/",
        f"https://WWW.YouTube.com/embed/{ID}",
        f"  https://youtu.be/{ID} ",
    ],
)
def test_valid(url):
    assert parse_video_id(url) == ID


@pytest.mark.parametrize(
    "url",
    [
        "",
        ID,
        f"ftp://youtu.be/{ID}",
        f"https://evil.example/watch?v={ID}",
        f"https://youtube.com.evil.example/watch?v={ID}",
        f"https://www.youtube.com@evil.example/watch?v={ID}",
        f"https://user:pw@www.youtube.com/watch?v={ID}",
        f"https://www.youtube.com:8080/watch?v={ID}",
        f"https://www.youtube.com:abc/watch?v={ID}",
        f"https://www.youtube.com/watch?v={ID}&v=aaaaaaaaaaa",
        "https://www.youtube.com/watch?v=--exec=xyz1",
        f"https://www.youtube.com/watch?v={ID}%0a",
        f"https://www.youtube.com/redirect?q=http://169.254.169.254/&v={ID}",
        "https://www.youtube.com/playlist?list=PL123",
        "https://www.youtube.com/@kanal",
        "http://[::1",
        "https://youtu.be/" + "a" * 3000,
    ],
)
def test_invalid(url):
    with pytest.raises(TranscriptError) as exc:
        parse_video_id(url)
    assert exc.value.code == "invalid_url"


def test_canonical_rejects_foreign_input():
    assert canonical_url(ID) == f"https://www.youtube.com/watch?v={ID}"
    with pytest.raises(ValueError):
        canonical_url("x/../../evil")

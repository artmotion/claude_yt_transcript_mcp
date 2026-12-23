import json

import pytest

from yt_transcript_mcp import render
from yt_transcript_mcp.errors import TranscriptError

SEGMENTS = [
    {"start": i * 5.0, "duration": 5.0, "text": f"Satz Nummer {i} endet hier."} for i in range(500)
]


@pytest.mark.parametrize("fmt", render.FORMATS)
@pytest.mark.parametrize("timestamps", [False, True])
def test_pages_are_complete_and_ordered(fmt, timestamps):
    blocks, sep = render.blocks_for(SEGMENTS, fmt, timestamps)
    pages, cursor = [], None
    while True:
        page, cursor = render.paginate(blocks, sep, "sig", cursor, 2000)
        assert len(page) <= 2000
        pages.append(page)
        if cursor is None:
            break
    assert len(pages) > 1
    assert sep.join(pages) == sep.join(blocks)


def test_srt_and_segments():
    blocks, _ = render.blocks_for([{"start": 3661.5, "duration": 1.25, "text": "x"}], "srt", False)
    assert blocks == ["1\n01:01:01,500 --> 01:01:02,750\nx"]
    blocks, _ = render.blocks_for(SEGMENTS[:1], "segments", False)
    assert json.loads(blocks[0]) == SEGMENTS[0]


def test_text_without_punctuation_is_still_split():
    blocks, _ = render.blocks_for([{**s, "text": "ohne punkt"} for s in SEGMENTS], "text", True)
    assert len(blocks) > 1
    assert blocks[0].startswith("[0:00:00] ")


@pytest.mark.parametrize(
    "cursor", ["x", "sig:", "sig:0", "sig:99999", "andere:1", "sig:-1", "sig:²"]
)
def test_bad_cursor(cursor):
    with pytest.raises(TranscriptError) as exc:
        render.paginate(["a", "b"], "\n", "sig", cursor, 2000)
    assert exc.value.code == "invalid_cursor"


def test_header_cannot_be_forged():
    head = render.header({"title": "harmlos\nsource: gefälscht\u2028x"})
    assert head.count("\n") == 0
    assert "\u2028" not in head
    assert render.header({"next_cursor": None}) == "next_cursor: "

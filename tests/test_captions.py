import json

import pytest

from yt_transcript_mcp.captions import choose_track, list_tracks, original_language, parse_json3


def info(subs=(), auto=(), **extra):
    return {
        "subtitles": {k: [] for k in subs},
        "automatic_captions": {k: [] for k in auto},
        **extra,
    }


@pytest.mark.parametrize(
    ("data", "lang", "track"),
    [
        (info(["de", "en"], ["de-orig", "de", "en", "fr"]), "de", ("manual", "de")),
        (info(["en-GB"], ["en-orig", "en"]), "en", ("manual", "en-GB")),
        (info(["en-US", "en-abcdefg", "en"], ["en-orig"]), "en", ("manual", "en")),
        (info(["fr"], ["en-orig", "en", "fr"]), "en", ("auto", "en-orig")),
        (info([], ["fr-orig", "fr", "de", "en"]), "fr", ("auto", "fr-orig")),
        # Nur übersetzte Spuren: nie verwenden
        (info([], ["de", "en"], language="en"), "en", None),
        (info(["live_chat"], []), None, None),
        (info(["de"], []), "de", ("manual", "de")),
        (info(["de", "en"], []), None, None),
        # Synchronisiertes Video: Tonspur-Kennzeichnung entscheidet
        (
            info(
                ["de"],
                ["de-orig", "en-orig"],
                formats=[
                    {"language": "de", "language_preference": -1},
                    {"language": "en-US", "language_preference": 10},
                ],
            ),
            "en",
            ("auto", "en-orig"),
        ),
        (info([], ["de-orig", "en-orig"], language="en-US"), "en", ("auto", "en-orig")),
    ],
)
def test_track_selection(data, lang, track):
    assert original_language(data) == lang
    assert choose_track(data, lang) == track


def test_hostile_track_keys_are_ignored():
    data = info(["../../etc/passwd", "-x", "en\n"], ["$(id)-orig"])
    assert list_tracks(data) == []


def test_parse_json3():
    raw = json.dumps(
        {
            "events": [
                {"tStartMs": 0, "dDurationMs": 9999, "id": 1},
                {
                    "tStartMs": 100,
                    "dDurationMs": 5000,
                    "segs": [{"utf8": "Hallo"}, {"utf8": " du"}],
                },
                {"tStartMs": 2000, "dDurationMs": 10, "aAppend": 1, "segs": [{"utf8": "\n"}]},
                {"tStartMs": 2100, "dDurationMs": 1500, "segs": [{"utf8": "zweite\nZeile\u200b"}]},
            ]
        }
    )
    assert parse_json3(raw) == [
        {"start": 0.1, "duration": 2.0, "text": "Hallo du"},
        {"start": 2.1, "duration": 1.5, "text": "zweite Zeile"},
    ]
    assert parse_json3("{}") == []

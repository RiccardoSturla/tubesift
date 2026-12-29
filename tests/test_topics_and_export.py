import csv
import io
import json
from datetime import UTC, datetime, timedelta

import pytest

from tubesift import cli
from tubesift.export import render
from tubesift.models import Video
from tubesift.topics import Match, highlight, match_topic
from tubesift.youtube import YouTubeClient


def video(title: str, minutes: float = 10, description: str = "", *tags: str) -> Video:
    return Video(
        id=str(abs(hash(title))),
        title=title,
        channel="Channel",
        published_at=datetime(2024, 5, 1, tzinfo=UTC),
        duration=timedelta(minutes=minutes),
        description=description,
        tags=tags,
    )


@pytest.mark.parametrize(
    ("title", "term"),
    [
        ("GIAPPONE: cosa vedere", "giappone"),
        ("Una settimana a Kyōto", "kyoto"),
        ("New  York di notte", "new york"),
        ("#giappone in treno", "Giappone"),
    ],
)
def test_matches_ignore_case_accents_and_spacing(title: str, term: str) -> None:
    assert match_topic([video(title)], [term])


def test_matches_whole_words_only() -> None:
    assert not match_topic([video("Il panorama")], ["roma"])


def test_any_term_is_enough_and_the_reason_is_kept() -> None:
    videos = [video("Tokyo"), video("Vlog 12", 10, "", "viaggio in giappone"), video("Oslo")]
    found = match_topic(videos, ["giappone", "tokyo"])
    assert [(m.term, m.field) for m in found] == [("tokyo", "title"), ("giappone", "tags")]


def test_descriptions_are_opt_in() -> None:
    videos = [video("Oslo", 10, "Guarda anche: Giappone")]
    assert not match_topic(videos, ["giappone"])
    assert match_topic(videos, ["giappone"], in_description=True)[0].field == "description"


MATCHES = [Match(video(f"Video, {n}"), "giappone", "title") for n in range(5)]


def test_links_are_split_into_batches() -> None:
    groups = render(MATCHES, "links", 2).strip().split("\n\n")
    assert [len(group.split("\n")) for group in groups] == [2, 2, 1]


def test_csv_and_json_hold_the_same_rows() -> None:
    from_csv = list(csv.DictReader(io.StringIO(render(MATCHES, "csv", 50))))
    from_json = json.loads(render(MATCHES, "json", 50))
    assert from_csv == [{key: str(value) for key, value in row.items()} for row in from_json]
    assert from_csv[0]["title"] == "Video, 0"


def test_command_line(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    videos = [video("Giappone in treno"), video("Giappone short", 0.5), video("Oslo")]
    monkeypatch.setenv(cli.KEY_VARIABLE, "secret")
    monkeypatch.setattr(YouTubeClient, "channel_videos", lambda self, channel: videos)
    assert cli.main(["channel", "@known", "-t", "giappone", "--min-minutes", "4"]) == 0
    captured = capsys.readouterr()
    assert captured.out == videos[0].url + "\n"
    assert "Selected 1 of 3 videos" in captured.err


def test_command_line_without_a_key(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv(cli.KEY_VARIABLE, raising=False)
    assert cli.main(["search", "japan"]) == 2
    assert cli.KEY_VARIABLE in capsys.readouterr().err


@pytest.mark.parametrize(
    ("text", "term", "parts"),
    [
        ("Una notte a Kyōto, da soli", "kyoto", ("Una notte a ", "Kyōto", ", da soli")),
        ("Perche\u0301 il Giappone", "perché", ("", "Perche\u0301", " il Giappone")),
        ("Große Straße", "strasse", ("Große ", "Straße", "")),
        ("New  York", "new york", ("", "New  York", "")),
    ],
)
def test_highlight_keeps_the_text_as_it_is_written(
    text: str, term: str, parts: tuple[str, str, str]
) -> None:
    assert highlight(text, term) == parts


def test_highlight_shortens_long_texts_at_a_space() -> None:
    before, hit, after = highlight("one two three Japan four five six", "japan", 10) or ("",) * 3
    assert (before, hit, after) == ("…three ", "Japan", " four…")
    assert highlight("Peru", "japan") is None

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from tubesift.models import Video
from tubesift.snapshot import Snapshot, dump, load
from tubesift.youtube import YouTubeClient, YouTubeError

APP = str(Path(__file__).parent.parent / "app.py")
NOW = datetime(2026, 5, 1, tzinfo=UTC)


def video(number: int, title: str) -> Video:
    return Video(f"v{number}", title, "Channel", NOW, timedelta(minutes=10), "Text", ("tag",))


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    return AppTest.from_file(APP, default_timeout=20).run()


def links(app: AppTest) -> list[str]:
    return [line for block in app.code for line in block.value.splitlines()]


def ask(app: AppTest, channel: str) -> AppTest:
    app.text_input[1].input(channel)
    app.text_input[2].input("secret")
    return app.button[0].click().run()


def answer(
    monkeypatch: pytest.MonkeyPatch, reply: Callable[[YouTubeClient, str], list[Video]]
) -> None:
    monkeypatch.setattr(YouTubeClient, "channel_videos", reply)


def test_the_example_opens_with_results(app: AppTest) -> None:
    assert not app.exception
    assert len(links(app)) == 9  # Ten videos about Japan, and one is a Short


def test_filters_change_the_links(app: AppTest) -> None:
    app.toggle(key="example-descriptions").set_value(False).run()
    assert len(links(app)) == 2
    app.slider(key="example-minutes").set_value(0).run()
    assert len(links(app)) == 3
    app.text_input(key="example-topic").input("nothing like this").run()
    assert not links(app)
    assert not app.exception


def test_links_are_split_by_notebook(app: AppTest) -> None:
    app.number_input(key="example-batch").set_value(4).run()
    assert [len(block.value.splitlines()) for block in app.code] == [4, 4, 1]


def test_a_search_reads_youtube_once(app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def reply(_: YouTubeClient, channel: str) -> list[Video]:
        asked.append(channel)
        return [video(1, "Japan"), video(2, "Peru")]

    answer(monkeypatch, reply)
    ask(app, "someone")
    app.text_input(key="channel-topic").input("peru").run()
    assert links(app)[-1].endswith("v2")
    app.text_input(key="channel-topic").input("japan, peru").run()
    assert [link[-2:] for link in links(app)[-2:]] == ["v1", "v2"]
    assert asked == ["someone"]


def test_errors_from_youtube_are_shown(app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    def reply(_: YouTubeClient, channel: str) -> list[Video]:
        raise YouTubeError(f"No channel found for {channel!r}.")

    answer(monkeypatch, reply)
    ask(app, "nobody")
    assert [error.value for error in app.error] == ["No channel found for 'nobody'."]


def test_a_search_needs_a_key(app: AppTest) -> None:
    app.text_input[1].input("someone")
    app.button[0].click().run()
    assert len(app.warning) == 1


def test_a_snapshot_survives_the_round_trip_and_expires() -> None:
    snapshot = Snapshot([video(1, "Kyōto")], NOW)
    assert load(dump(snapshot)) == snapshot
    assert snapshot.is_fresh(NOW + timedelta(days=29))
    assert not snapshot.is_fresh(NOW + timedelta(days=30))

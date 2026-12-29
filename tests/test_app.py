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

Reply = Callable[..., list[Video]]


def video(number: int, title: str, minutes: int = 10) -> Video:
    length = timedelta(minutes=minutes)
    return Video(f"v{number}", title, "Channel", NOW, length, "Text", ("tag",))


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch) -> AppTest:
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    return AppTest.from_file(APP, default_timeout=20).run()


def links(app: AppTest) -> list[str]:
    return [line for block in app.code for line in block.value.splitlines()]


def go_to(app: AppTest, where: str) -> AppTest:
    app.segmented_control(key="where").set_value(where).run()
    return app


def ask(app: AppTest, field: str, text: str, key: str = "secret") -> AppTest:
    app.text_input(key=field).input(text)
    app.text_input(key="key").input(key)
    return app.button[0].click().run()


def test_the_example_opens_with_results(app: AppTest) -> None:
    assert not app.exception
    assert len(links(app)) == 15  # Seventeen videos about Japan, and two are Shorts


def test_filters_change_the_links(app: AppTest) -> None:
    app.slider(key="minutes").set_value(0).run()
    assert len(links(app)) == 17
    app.pills(key="example-places").set_value(["title"]).run()
    assert 0 < len(links(app)) < 17
    app.multiselect(key="example-words").set_value(["nothing like this"]).run()
    assert not links(app)
    assert len(app.info) == 1
    assert not app.exception


def test_the_order_of_the_links_can_change(app: AppTest) -> None:
    newest = links(app)
    app.selectbox(key="order-0").set_value("Oldest first").run()
    assert links(app) == newest[::-1]


def test_links_are_split_by_notebook(app: AppTest) -> None:
    app.number_input(key="size").set_value(6).run()
    assert [len(block.value.splitlines()) for block in app.code] == [6, 6, 3]


def test_videos_left_out_by_hand_lose_their_link(app: AppTest) -> None:
    first = links(app)[0]
    app.session_state["dropped"] = {first.partition("v=")[2]}
    app.run()
    assert len(links(app)) == 14
    assert first not in links(app)


def test_a_channel_is_read_once(app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[str] = []

    def reply(_: YouTubeClient, channel: str, progress: Callable[[int, int], None]) -> list[Video]:
        asked.append(channel)
        progress(0, 2)
        return [video(1, "Japan"), video(2, "Peru")]

    monkeypatch.setattr(YouTubeClient, "channel_videos", reply)
    ask(go_to(app, "Any channel"), "channel", " someone ")
    assert not links(app)
    app.multiselect(key="channel-words").set_value(["peru"]).run()
    assert [link[-2:] for link in links(app)] == ["v2"]
    app.multiselect(key="channel-words").set_value(["peru", "japan"]).run()
    assert [link[-2:] for link in links(app)] == ["v1", "v2"]
    assert asked == ["someone"]


def test_a_search_keeps_the_order_of_youtube(app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    def reply(_: YouTubeClient, query: str) -> list[Video]:
        return [video(1, query, 5), video(2, "Short", 1), video(3, "Long", 60)]

    monkeypatch.setattr(YouTubeClient, "search", reply)
    ask(go_to(app, "All of YouTube"), "query", "japan")
    assert [link[-2:] for link in links(app)] == ["v1", "v3"]
    app.selectbox(key="order-1").set_value("Longest first").run()
    assert [link[-2:] for link in links(app)] == ["v3", "v1"]


def test_errors_from_youtube_are_shown(app: AppTest, monkeypatch: pytest.MonkeyPatch) -> None:
    def reply(_: YouTubeClient, channel: str, progress: object) -> list[Video]:
        raise YouTubeError(f"No channel found for {channel!r}.")

    monkeypatch.setattr(YouTubeClient, "channel_videos", reply)
    ask(go_to(app, "Any channel"), "channel", "nobody")
    assert [error.value for error in app.error] == ["No channel found for 'nobody'."]
    assert not app.exception


def test_a_channel_needs_a_key(app: AppTest) -> None:
    ask(go_to(app, "Any channel"), "channel", "someone", key="")
    assert len(app.warning) == 1


def test_a_snapshot_survives_the_round_trip_and_expires() -> None:
    snapshot = Snapshot([video(1, "Kyōto")], NOW)
    assert load(dump(snapshot)) == snapshot
    assert snapshot.is_fresh(NOW + timedelta(days=29))
    assert not snapshot.is_fresh(NOW + timedelta(days=30))

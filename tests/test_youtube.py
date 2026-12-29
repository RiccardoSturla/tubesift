from datetime import timedelta
from typing import Any

import httpx
import pytest

from tubesift.youtube import YouTubeClient, YouTubeError, channel_filter, parse_duration

CHANNEL_ID = "UC" + "a" * 22


def video(number: int, **snippet: str) -> dict[str, Any]:
    return {
        "id": f"v{number}",
        "snippet": {
            "title": f"Video {number}",
            "channelTitle": "Channel",
            "publishedAt": "2024-05-01T10:00:00Z",
            "liveBroadcastContent": "none",
            **snippet,
        },
        "contentDetails": {"duration": "PT10M"},
        "status": {"privacyStatus": "public"},
    }


class FakeYouTube:
    """Answers like the API, with pages of 50 uploads."""

    def __init__(self, videos: list[dict[str, Any]]) -> None:
        self.videos = {item["id"]: item for item in videos}
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        params = request.url.params
        ids = list(self.videos)
        match request.url.path.rsplit("/", 1)[-1]:
            case "channels" if params.get("forHandle") == "@known":
                playlists = {"relatedPlaylists": {"uploads": "UU1"}}
                return httpx.Response(200, json={"items": [{"contentDetails": playlists}]})
            case "channels":
                return httpx.Response(200, json={"pageInfo": {"totalResults": 0}})
            case "playlistItems" | "search" as endpoint:
                start = int(params.get("pageToken", "0"))
                key = "contentDetails" if endpoint == "playlistItems" else "id"
                page: dict[str, Any] = {
                    "items": [{key: {"videoId": i}} for i in ids[start : start + 50]]
                }
                if start + 50 < len(ids):
                    page["nextPageToken"] = str(start + 50)
                return httpx.Response(200, json=page)
            case _:
                wanted = params["id"].split(",")
                assert len(wanted) <= 50
                return httpx.Response(200, json={"items": [self.videos[i] for i in wanted]})


def client(handler: Any) -> YouTubeClient:
    return YouTubeClient("secret", httpx.MockTransport(handler))


def test_reads_every_page_of_a_channel() -> None:
    fake = FakeYouTube([video(n) for n in range(120)])
    found = client(fake).channel_videos("@known")
    assert [v.id for v in found] == [f"v{n}" for n in range(120)]
    assert len(fake.requests) == 1 + 3 + 3


def test_key_travels_in_the_header_only() -> None:
    fake = FakeYouTube([video(1)])
    client(fake).channel_videos("@known")
    assert all(r.headers["X-Goog-Api-Key"] == "secret" for r in fake.requests)
    assert not any("secret" in str(r.url) for r in fake.requests)


def test_leaves_out_private_videos_and_unfinished_streams() -> None:
    private = video(1)
    private["status"]["privacyStatus"] = "private"
    fake = FakeYouTube([private, video(2, liveBroadcastContent="upcoming"), video(3)])
    assert [v.id for v in client(fake).channel_videos("@known")] == ["v3"]


def test_search_stops_at_the_limit() -> None:
    fake = FakeYouTube([video(n) for n in range(120)])
    assert len(client(fake).search("japan", limit=60)) == 60
    assert sum(r.url.path.endswith("/search") for r in fake.requests) == 2


def test_unknown_channel() -> None:
    with pytest.raises(YouTubeError, match="No channel found"):
        client(FakeYouTube([])).channel_videos("@nobody")


@pytest.mark.parametrize(
    ("status", "body", "message"),
    [
        (403, {"error": {"message": "x", "errors": [{"reason": "quotaExceeded"}]}}, "quota"),
        (400, {"error": {"message": "API key not valid.", "errors": []}}, "API key not valid"),
        (502, "<html>", "HTTP 502"),
    ],
)
def test_errors_are_explained(status: int, body: Any, message: str) -> None:
    with pytest.raises(YouTubeError, match=message):
        client(lambda _: httpx.Response(status, json=body)).channel_videos("@known")


@pytest.mark.parametrize(
    ("channel", "expected"),
    [
        ("@known", {"forHandle": "@known"}),
        ("known", {"forHandle": "@known"}),
        (CHANNEL_ID, {"id": CHANNEL_ID}),
        ("https://www.youtube.com/@known/videos", {"forHandle": "@known"}),
        ("youtube.com/@known?si=abc", {"forHandle": "@known"}),
        (f"https://www.youtube.com/channel/{CHANNEL_ID}", {"id": CHANNEL_ID}),
    ],
)
def test_channel_filter(channel: str, expected: dict[str, str]) -> None:
    assert channel_filter(channel) == expected


def test_a_video_link_is_not_a_channel() -> None:
    with pytest.raises(YouTubeError, match="handle"):
        channel_filter("https://www.youtube.com/watch?v=abc")


def test_parse_duration() -> None:
    assert parse_duration("PT1H2M3S") == timedelta(hours=1, minutes=2, seconds=3)
    assert parse_duration("P1DT5M") == timedelta(days=1, minutes=5)
    assert parse_duration("P0D") == timedelta()
    with pytest.raises(ValueError, match="not a duration"):
        parse_duration("10 minutes")


def test_a_channel_reports_its_progress() -> None:
    steps: list[tuple[int, int]] = []
    youtube = FakeYouTube([video(number) for number in range(120)])
    client(youtube).channel_videos("known", lambda done, total: steps.append((done, total)))
    assert steps == [(0, 120), (50, 120), (100, 120)]

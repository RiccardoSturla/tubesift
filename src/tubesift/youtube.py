"""A small client for the parts of the YouTube Data API v3 that tubesift needs."""

import re
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime, timedelta
from itertools import batched
from typing import Any
from urllib.parse import unquote, urlparse

import httpx

from tubesift.models import Video

BASE_URL = "https://www.googleapis.com/youtube/v3/"
PAGE_SIZE = 50  # The maximum the API accepts, for pages and for lists of ids

_CHANNEL_ID = re.compile(r"UC[\w-]{22}")
_DURATION = re.compile(
    r"P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?(?:(?P<seconds>\d+)S)?)?"
)


class YouTubeError(Exception):
    """A request that YouTube refused, or that found nothing, in words for the user."""


def parse_duration(text: str) -> timedelta:
    """Convert an ISO 8601 duration such as ``PT1H2M3S``."""
    match = _DURATION.fullmatch(text)
    if match is None:
        raise ValueError(f"not a duration: {text!r}")
    return timedelta(**{unit: int(value) for unit, value in match.groupdict("0").items()})


def channel_filter(channel: str) -> dict[str, str]:
    """Turn a handle, a channel id or a channel link into an API filter."""
    name = channel.strip()
    if "youtube.com/" in name:
        path = urlparse(name if "://" in name else f"https://{name}").path
        parts = unquote(path).strip("/").split("/")
        if parts[0] == "channel" and len(parts) > 1:
            name = parts[1]
        elif parts[0].startswith("@"):
            name = parts[0]
        else:
            raise YouTubeError(
                f"No channel in {channel!r}. Use its handle, such as GoogleDevelopers."
            )
    if _CHANNEL_ID.fullmatch(name):
        return {"id": name}
    return {"forHandle": name if name.startswith("@") else f"@{name}"}


class YouTubeClient:
    """Reads public videos with an API key."""

    def __init__(self, api_key: str, transport: httpx.BaseTransport | None = None) -> None:
        """Open a session. Tests pass a transport that answers without the network."""
        # The key goes in a header, so that it never shows up in a URL or an error message
        self._http = httpx.Client(
            base_url=BASE_URL,
            headers={"X-Goog-Api-Key": api_key},
            timeout=30,
            transport=transport,
        )

    def channel_videos(
        self, channel: str, on_progress: Callable[[int, int], None] | None = None
    ) -> list[Video]:
        """Return every public video of a channel, newest first.

        ``on_progress`` receives how many videos were read, and how many there are.
        """
        found = self._get("channels", part="contentDetails", **channel_filter(channel))
        if not found.get("items"):
            raise YouTubeError(f"No channel found for {channel!r}. Check the handle.")
        # Every channel has a hidden playlist with all its uploads. Reading it is complete,
        # while the search endpoint stops at a few hundred results.
        uploads = found["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        items = self._pages("playlistItems", part="contentDetails", playlistId=uploads)
        ids = [item["contentDetails"]["videoId"] for item in items]
        return self._videos(ids, on_progress)

    def search(self, query: str, limit: int = PAGE_SIZE) -> list[Video]:
        """Return up to ``limit`` videos from all of YouTube, most relevant first."""
        ids: list[str] = []
        for item in self._pages("search", part="id", type="video", q=query):
            ids.append(item["id"]["videoId"])
            if len(ids) == limit:
                break
        return self._videos(ids)

    def _videos(
        self, ids: Iterable[str], on_progress: Callable[[int, int], None] | None = None
    ) -> list[Video]:
        videos = []
        unique = list(dict.fromkeys(ids))
        for number, batch in enumerate(batched(unique, PAGE_SIZE)):
            if on_progress:
                on_progress(number * PAGE_SIZE, len(unique))
            answer = self._get("videos", part="snippet,contentDetails,status", id=",".join(batch))
            videos += [_to_video(item) for item in answer.get("items", []) if _is_watchable(item)]
        return videos

    def _pages(self, endpoint: str, **params: str) -> Iterator[dict[str, Any]]:
        token = ""
        while True:
            page = {"pageToken": token} if token else {}
            answer = self._get(endpoint, maxResults=str(PAGE_SIZE), **params, **page)
            yield from answer.get("items", [])
            token = answer.get("nextPageToken", "")
            if not token:
                return

    def _get(self, endpoint: str, **params: str) -> dict[str, Any]:
        try:
            response = self._http.get(endpoint, params=params)
        except httpx.HTTPError as error:
            raise YouTubeError(f"Could not reach YouTube: {error}") from error
        if response.is_error:
            raise YouTubeError(_explain(response))
        answer: dict[str, Any] = response.json()
        return answer


def _is_watchable(item: dict[str, Any]) -> bool:
    """Leave out private videos, and live streams that have not finished."""
    return (
        item["status"]["privacyStatus"] != "private"
        and item["snippet"].get("liveBroadcastContent", "none") == "none"
        and "duration" in item["contentDetails"]
    )


def _to_video(item: dict[str, Any]) -> Video:
    snippet = item["snippet"]
    return Video(
        id=item["id"],
        title=snippet["title"],
        channel=snippet["channelTitle"],
        published_at=datetime.fromisoformat(snippet["publishedAt"]),
        duration=parse_duration(item["contentDetails"]["duration"]),
        description=snippet.get("description", ""),
        tags=tuple(snippet.get("tags", ())),
    )


def _explain(response: httpx.Response) -> str:
    try:
        error = response.json()["error"]
        message = str(error["message"])
        reasons = {detail.get("reason") for detail in error.get("errors", [])}
    except (ValueError, KeyError, TypeError):
        return f"YouTube answered with an error (HTTP {response.status_code})."
    if reasons & {"quotaExceeded", "rateLimitExceeded"}:
        return "The free daily quota is used up. It resets at midnight Pacific Time."
    return f"YouTube refused the request: {message}"

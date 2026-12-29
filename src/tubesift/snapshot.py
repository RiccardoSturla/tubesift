"""Save a channel's videos to a file, so that the web app can show an example without a key."""

import argparse
import json
import os
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path

from tubesift.models import Video
from tubesift.youtube import YouTubeClient, YouTubeError

# YouTube's developer policies allow keeping public API data for 30 days, then it must be renewed
MAX_AGE = timedelta(days=30)


@dataclass(frozen=True, slots=True)
class Snapshot:
    """The videos of one channel, as they were when they were read."""

    videos: list[Video]
    read_at: datetime

    def is_fresh(self, now: datetime) -> bool:
        """Say whether the videos may still be shown."""
        return now - self.read_at < MAX_AGE


def dump(snapshot: Snapshot) -> str:
    """Write a snapshot as JSON."""
    videos = [
        {
            "id": video.id,
            "title": video.title,
            "channel": video.channel,
            "published_at": video.published_at.isoformat(),
            "seconds": int(video.duration.total_seconds()),
            "description": video.description,
            "tags": video.tags,
        }
        for video in snapshot.videos
    ]
    document = {"read_at": snapshot.read_at.isoformat(), "videos": videos}
    return json.dumps(document, ensure_ascii=False)


def load(text: str) -> Snapshot:
    """Read back what ``dump`` wrote."""
    document = json.loads(text)
    videos = [
        Video(
            id=item["id"],
            title=item["title"],
            channel=item["channel"],
            published_at=datetime.fromisoformat(item["published_at"]),
            duration=timedelta(seconds=item["seconds"]),
            description=item["description"],
            tags=tuple(item["tags"]),
        )
        for item in document["videos"]
    ]
    return Snapshot(videos, datetime.fromisoformat(document["read_at"]))


def main(argv: Sequence[str] | None = None) -> int:
    """Read a channel and save it."""
    parser = argparse.ArgumentParser(prog="python -m tubesift.snapshot", description=__doc__)
    parser.add_argument("channel")
    parser.add_argument("output", type=Path)
    args = parser.parse_args(argv)
    try:
        videos = YouTubeClient(os.environ["YOUTUBE_API_KEY"]).channel_videos(args.channel)
    except YouTubeError as error:
        print(error, file=sys.stderr)
        return 1
    args.output.write_text(dump(Snapshot(videos, datetime.now(UTC))), encoding="utf-8")
    print(f"Saved {len(videos)} videos to {args.output}.", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

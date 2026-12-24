"""Write the videos found as links, a table or JSON."""

import csv
import io
import json
from collections.abc import Sequence
from itertools import batched

from tubesift.topics import Match

FORMATS = ("links", "csv", "json")


def render(matches: Sequence[Match], fmt: str, batch_size: int) -> str:
    """Render the matches in one of ``FORMATS``."""
    if fmt == "links":
        return _links(matches, batch_size)
    rows = [_row(match) for match in matches]
    if fmt == "json":
        return json.dumps(rows, ensure_ascii=False, indent=2) + "\n"
    if fmt == "csv":
        buffer = io.StringIO()
        columns = ("title", "url", "channel", "published", "minutes", "term", "found_in")
        writer = csv.DictWriter(buffer, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return buffer.getvalue()
    raise ValueError(f"unknown format: {fmt}")


def _links(matches: Sequence[Match], batch_size: int) -> str:
    """One link per line, with a blank line between one notebook's worth and the next."""
    groups = batched((match.video.url for match in matches), batch_size)
    return "\n\n".join("\n".join(group) for group in groups) + "\n"


def _row(match: Match) -> dict[str, str | float]:
    video = match.video
    return {
        "title": video.title,
        "url": video.url,
        "channel": video.channel,
        "published": video.published_at.date().isoformat(),
        "minutes": round(video.duration.total_seconds() / 60, 1),
        "term": match.term,
        "found_in": match.field,
    }

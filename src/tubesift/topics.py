"""Decide whether a video is about a topic, and say why."""

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from tubesift.models import Video


@dataclass(frozen=True, slots=True)
class Match:
    """A video, with the term that selected it and the field where it was found."""

    video: Video
    term: str
    field: str


def normalise(text: str) -> str:
    """Lower the case and drop the accents, so that ``Kyōto`` equals ``kyoto``."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def match_topic(
    videos: Iterable[Video], terms: Sequence[str], *, in_description: bool = False
) -> list[Match]:
    """Keep the videos that contain at least one term as a whole word.

    Descriptions are off by default: many channels repeat the same links and hashtags under
    every video, which would select videos about something else.
    """
    patterns = [(term, _pattern(term)) for term in terms]
    matches = []
    for video in videos:
        fields = {"title": video.title, "tags": "\n".join(video.tags)}
        if in_description:
            fields["description"] = video.description
        match = _first_match(video, fields, patterns)
        if match is not None:
            matches.append(match)
    return matches


def _pattern(term: str) -> re.Pattern[str]:
    words = normalise(term).split()
    if not words:
        raise ValueError("a topic cannot be empty")
    return re.compile(r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)")


def _first_match(
    video: Video, fields: dict[str, str], patterns: list[tuple[str, re.Pattern[str]]]
) -> Match | None:
    for field, text in fields.items():
        clean = normalise(text)
        for term, pattern in patterns:
            if pattern.search(clean):
                return Match(video, term, field)
    return None

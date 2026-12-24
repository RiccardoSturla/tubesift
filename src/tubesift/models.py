"""The video record shared by every module."""

from dataclasses import dataclass
from datetime import datetime, timedelta


@dataclass(frozen=True, slots=True)
class Video:
    """A public YouTube video, with the fields needed to filter and export it."""

    id: str
    title: str
    channel: str
    published_at: datetime
    duration: timedelta
    description: str = ""
    tags: tuple[str, ...] = ()

    @property
    def url(self) -> str:
        """The canonical link, without tracking parameters."""
        return f"https://www.youtube.com/watch?v={self.id}"

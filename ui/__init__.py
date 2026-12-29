"""The parts of the web app that Streamlit does not have, written as components."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import streamlit as st

HERE = Path(__file__).parent


def _read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def _component(name: str) -> Callable[..., Any]:
    renderer: Callable[..., Any] = st.components.v2.component(
        f"tubesift_{name}", css=_read(f"{name}.css"), js=_read(f"{name}.js")
    )
    return renderer


@dataclass(frozen=True, slots=True)
class Hole:
    """One video in the sieve: ``kept``, ``dropped`` by hand, or not found (``out``)."""

    title: str
    state: str


@dataclass(frozen=True, slots=True)
class Card:
    """A video to check.

    ``title`` and ``excerpt`` are split around the word found. ``tag`` is that word, when only the
    tags have it.
    """

    id: str
    title: tuple[str, str, str]
    excerpt: tuple[str, str, str] | None
    tag: str | None
    date: str
    length: str
    url: str | None
    image: str | None


def style() -> None:
    """Add the page's own style on top of the theme."""
    st.html(f"<style>{_read('page.css')}</style>")


def sieve(holes: Sequence[Hole]) -> None:
    """Draw every video as a hole, and light up those that are kept."""
    _component("sieve")(
        key="sieve",
        data={"titles": [hole.title for hole in holes], "states": [hole.state for hole in holes]},
    )


def picker(cards: Sequence[Card], dropped: Sequence[str], key: str) -> set[str]:
    """Show the videos as cards, and return the ids of those the user left out."""
    data = {
        "cards": [
            {
                "id": card.id,
                "title": card.title,
                "excerpt": card.excerpt,
                "tag": card.tag,
                "date": card.date,
                "length": card.length,
                "url": card.url,
                "image": card.image,
            }
            for card in cards
        ],
        "dropped": list(dropped),
    }
    result = _component("picker")(key=key, data=data, on_dropped_change=lambda: None)
    chosen = result.dropped
    return set(dropped) if chosen is None else set(chosen)


def copy_links(groups: Sequence[Sequence[str]]) -> None:
    """Show a button for each notebook, which copies its links."""
    _component("take")(key="copy", data={"groups": ["\n".join(group) for group in groups]})


def save_csv(text: str) -> None:
    """Show a button that saves the table.

    ``st.download_button`` asks a server for the file, and on GitHub Pages there is none.
    """
    # The mark at the start makes Excel read the accents
    _component("take")(key="save", data={"groups": [], "csv": f"\ufeff{text}"})

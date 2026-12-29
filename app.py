"""The web app: choose a channel and a topic, check the videos, copy the links."""

import os
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from tubesift.export import render
from tubesift.models import Video
from tubesift.snapshot import Snapshot, load
from tubesift.topics import Match, match_topic
from tubesift.youtube import YouTubeClient, YouTubeError

HERE = Path(__file__).parent
EXAMPLE = HERE / "example.json"  # Real videos, added when the site is published
SAMPLE = HERE / "sample.json"  # Invented videos, always there

ONE_CHANNEL = "One channel"
ALL_YOUTUBE = "All of YouTube"
KEY_HELP = "https://github.com/RiccardoSturla/tubesift#set-up"


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title="tubesift", page_icon=":material/filter_alt:", layout="wide")
    st.title("tubesift")
    st.markdown(
        "Find every video of a YouTube channel on a topic, "
        "and get the links ready to paste into Gemini Notebook."
    )
    example, search = st.tabs(["Example", "Search YouTube"])
    with example:
        _example()
    with search:
        _search()
    st.caption(
        "Video data comes from YouTube and is subject to the "
        "[YouTube Terms of Service](https://www.youtube.com/t/terms) and the "
        "[Google Privacy Policy](https://policies.google.com/privacy). "
        "tubesift is not affiliated with YouTube. "
        "[Code on GitHub](https://github.com/RiccardoSturla/tubesift)"
    )


def _example() -> None:
    snapshot = _saved_example()
    if snapshot is None:
        snapshot = load(SAMPLE.read_text(encoding="utf-8"))
        st.info(
            "These videos are invented, so their links do not open. "
            "For real ones, use **Search YouTube** with your own free key.",
            icon=":material/science:",
        )
    else:
        st.markdown(
            f"The whole channel of **{snapshot.videos[0].channel}**, "
            f"read on {snapshot.read_at:%d %B %Y}. Change the topic and see what it finds."
        )
    _sift(snapshot.videos, "example", topic="giappone, japan", descriptions=True)


def _saved_example() -> Snapshot | None:
    if not EXAMPLE.exists():
        return None
    snapshot = load(EXAMPLE.read_text(encoding="utf-8"))
    return snapshot if snapshot.videos and snapshot.is_fresh(datetime.now(UTC)) else None


def _search() -> None:
    where = st.segmented_control(
        "Where to look", [ONE_CHANNEL, ALL_YOUTUBE], default=ONE_CHANNEL, required=True
    )
    with st.form("search"):
        left, right = st.columns(2)
        if where == ONE_CHANNEL:
            target = left.text_input("Channel", placeholder="Handle, link or id")
            limit = 0
        else:
            target = left.text_input("Search for", placeholder="things to see in Japan")
            limit = left.number_input("Videos to read", 10, 200, 50, step=10)
        key = right.text_input(
            "YouTube API key",
            value=os.environ.get("YOUTUBE_API_KEY", ""),
            type="password",
            help="Sent only to YouTube, and forgotten when you close the page.",
        )
        right.caption(f"It is free: [how to get one]({KEY_HELP}).")
        submitted = st.form_submit_button("Read the videos", type="primary")

    if submitted:
        st.session_state.pop("found", None)
        if not target.strip() or not key.strip():
            st.warning("Fill in both fields first.")
            return
        try:
            with st.spinner("Reading from YouTube. A large channel can take a minute."):
                client = YouTubeClient(key.strip())
                videos = (
                    client.channel_videos(target)
                    if where == ONE_CHANNEL
                    else client.search(target.strip(), limit)
                )
        except YouTubeError as error:
            st.error(str(error))
            return
        st.session_state["found"] = (where, target.strip(), videos)

    # Kept between runs, so that changing a filter does not read YouTube again
    found = st.session_state.get("found")
    if found is None or found[0] != where:
        return
    _, asked, videos = found
    if not videos:
        st.info("No public videos found.")
    elif where == ONE_CHANNEL:
        _sift(videos, "channel")
    else:
        _review([Match(video, asked, "search") for video in videos], len(videos), "youtube")


def _sift(videos: list[Video], name: str, *, topic: str = "", descriptions: bool = False) -> None:
    words, places = st.columns([3, 2], vertical_alignment="bottom")
    text = words.text_input(
        "Topic",
        value=topic,
        placeholder="giappone, japan, mount fuji",
        help="Words or phrases separated by commas. A video needs only one of them.",
        key=f"{name}-topic",
    )
    in_description = places.toggle(
        "Look in the descriptions too",
        value=descriptions,
        help="Finds more, but some channels repeat the same text under every video.",
        key=f"{name}-descriptions",
    )
    terms = [term.strip() for term in text.split(",") if term.strip()]
    if not terms:
        st.info("Write a topic to filter the videos.")
        return
    _review(match_topic(videos, terms, in_description=in_description), len(videos), name)


def _review(matches: Sequence[Match], seen: int, name: str) -> None:
    length, size = st.columns(2)
    shortest = length.slider(
        "Shortest video, in minutes", 0, 30, 4, help="4 leaves out Shorts.", key=f"{name}-minutes"
    )
    batch = size.number_input(
        "Links per notebook",
        1,
        600,
        50,
        help="A free Gemini notebook holds 50 sources.",
        key=f"{name}-batch",
    )
    kept = [match for match in matches if match.video.duration >= timedelta(minutes=shortest)]
    if not kept:
        st.info(f"None of the {seen:,} videos match. Try other words or a shorter length.")
        return

    chosen = _table(kept, name)
    noun = "video" if len(chosen) == 1 else "videos"
    st.markdown(f"**{len(chosen)} {noun} chosen** out of {seen:,} read.")
    if not chosen:
        return
    groups = render(chosen, "links", batch).strip().split("\n\n")
    for number, links in enumerate(groups, 1):
        title = "Links" if len(groups) == 1 else f"Notebook {number} of {len(groups)}"
        with st.expander(f"{title}: {len(links.splitlines())}", expanded=number == 1):
            st.code(links, language=None, height=200)
    st.download_button(
        "Save the table as CSV",
        # The mark at the start makes Excel read the accents
        render(chosen, "csv", batch).encode("utf-8-sig"),
        file_name="tubesift.csv",
        mime="text/csv",
        icon=":material/download:",
        key=f"{name}-csv",
    )


def _table(matches: Sequence[Match], name: str) -> list[Match]:
    """Show the videos and return those still ticked."""
    rows = pd.DataFrame(
        {
            "keep": True,
            "title": [match.video.title for match in matches],
            "published": [match.video.published_at.date() for match in matches],
            "minutes": [round(match.video.duration.total_seconds() / 60) for match in matches],
            "found": [f"{match.term} ({match.field})" for match in matches],
            "url": [match.video.url for match in matches],
        }
    )
    edited = st.data_editor(
        rows,
        # A new list starts with every video ticked, and the same list keeps the choices
        key=f"{name}-table-{hash(tuple(match.video.id for match in matches))}",
        hide_index=True,
        disabled=["title", "published", "minutes", "found", "url"],
        column_config={
            "keep": st.column_config.CheckboxColumn("Keep", width="small"),
            "title": st.column_config.TextColumn("Title", width="large"),
            "published": st.column_config.DateColumn("Published"),
            "minutes": st.column_config.NumberColumn("Minutes"),
            "found": st.column_config.TextColumn("Found", help="The word, and where it was"),
            "url": st.column_config.LinkColumn("Video", display_text="Watch"),
        },
    )
    return [match for match, keep in zip(matches, edited["keep"], strict=True) if keep]


main()

"""The web app: choose a channel and a topic, check the videos, copy the links."""

import os
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import UTC, datetime, timedelta
from itertools import batched
from pathlib import Path

import streamlit as st

import ui
from tubesift.export import render
from tubesift.models import Video
from tubesift.snapshot import load
from tubesift.topics import Match, highlight, match_topic
from tubesift.youtube import YouTubeClient, YouTubeError

HERE = Path(__file__).parent
EXAMPLE = HERE / "example.json"  # Real videos, added when the site is published
SAMPLE = HERE / "sample.json"  # Invented videos, always there

EXAMPLE_CHANNEL = "Example"
ONE_CHANNEL = "Any channel"
ALL_YOUTUBE = "All of YouTube"

PLACES = {"title": "Title", "tags": "Tags", "description": "Description"}
FOUND_ORDER = "Most relevant"
ORDERS: dict[str, Callable[[Match], float]] = {
    "Newest first": lambda match: -match.video.published_at.timestamp(),
    "Oldest first": lambda match: match.video.published_at.timestamp(),
    "Longest first": lambda match: -match.video.duration.total_seconds(),
}
CODE = "https://github.com/RiccardoSturla/tubesift"
NOTEBOOK = "https://notebook.google.com/"


def main() -> None:
    """Draw the page."""
    st.set_page_config(page_title="tubesift", page_icon=":material/blur_on:", layout="wide")
    ui.style()
    # The sieve is above the questions, but it is drawn after their answers
    plate = st.container(key="plate")
    with st.container(key="ask"):
        videos, found = _ask()
    dropped: set[str] = set()
    if videos:
        with st.container(key="results"):
            dropped = _review(found)
    with plate:
        _plate(videos, {match.video.id for match in found or ()}, dropped)
    with st.container(key="foot"):
        st.caption(
            "Video data comes from YouTube and is subject to the "
            "[YouTube Terms of Service](https://www.youtube.com/t/terms) and the "
            "[Google Privacy Policy](https://policies.google.com/privacy). "
            "tubesift is not affiliated with YouTube."
        )


def _plate(videos: Sequence[Video], found: set[str], dropped: set[str]) -> None:
    st.html(
        f"""
        <div class="plate-top">
          <span class="name">tubesift</span><a href="{CODE}">Code on GitHub</a>
        </div>
        <div class="plate-title">
          <h1>Sift a channel down to one topic</h1>
          <p>tubesift reads every video of a YouTube channel, keeps those about your topic,
          and gives you the links to paste into Gemini Notebook.</p>
        </div>
        """
    )
    if not videos:
        ui.sieve([ui.Hole("", "out")] * 160)
        st.html('<p class="plate-count">Each hole will be a video.</p>')
        return
    states = [
        "out" if video.id not in found else "dropped" if video.id in dropped else "kept"
        for video in videos
    ]
    ui.sieve([ui.Hole(video.title, state) for video, state in zip(videos, states, strict=True)])
    st.html(
        f'<p class="plate-count"><strong>{states.count("kept"):,}</strong> of {len(videos):,} '
        "videos kept. Each hole is a video.</p>"
    )


def _ask() -> tuple[list[Video], list[Match] | None]:
    """Ask what to read and what to look for, and return the videos read and those found.

    Without a topic there is nothing to look for, and instead of the videos found there is None.
    """
    with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
        where = st.segmented_control(
            "Where to look",
            [EXAMPLE_CHANNEL, ONE_CHANNEL, ALL_YOUTUBE],
            default=EXAMPLE_CHANNEL,
            required=True,
            key="where",
            label_visibility="collapsed",
        )
        if where == EXAMPLE_CHANNEL:
            videos, note, start = _example()
            st.markdown(note, width="stretch")
    if where == EXAMPLE_CHANNEL:
        return videos, _filter(videos, "example", start)
    asked, videos = _read(where)
    if not videos:
        return [], []
    if where == ALL_YOUTUBE:
        return videos, _trim([Match(video, asked, "search") for video in videos], [FOUND_ORDER])
    return videos, _filter(videos, "channel", [])


@st.cache_data(ttl=timedelta(hours=1))
def _example() -> tuple[list[Video], str, list[str]]:
    """Return the videos of the example, what to say about them, and the topic to start with."""
    if EXAMPLE.exists():
        snapshot = load(EXAMPLE.read_text(encoding="utf-8"))
        if snapshot.videos and snapshot.is_fresh(datetime.now(UTC)):
            name = snapshot.videos[0].channel
            note = f"The whole channel of **{name}**, read on {snapshot.read_at:%d %B %Y}."
            return snapshot.videos, note, ["giappone", "japan"]
    note = (
        "**Sample Travels** is an invented channel, so its links do not open. "
        "Choose **Any channel** to read a real one."
    )
    return load(SAMPLE.read_text(encoding="utf-8")).videos, note, ["japan", "tokyo", "kyoto"]


def _read(where: str) -> tuple[str, list[Video]]:
    """Ask for a channel or a search, and read it from YouTube when the button is pressed."""
    with st.form("read"):
        what, key, button = st.columns([5, 4, 2], vertical_alignment="bottom")
        if where == ONE_CHANNEL:
            target = what.text_input("Channel", placeholder="@handle, link or id", key="channel")
        else:
            target = what.text_input(
                "Search for", placeholder="things to see in Japan", key="query"
            )
        api_key = key.text_input(
            "YouTube API key",
            value=os.environ.get("YOUTUBE_API_KEY", ""),
            type="password",
            autocomplete="off",
            key="key",
        )
        submitted = button.form_submit_button("Read videos", type="primary", width="stretch")

    if submitted:
        st.session_state.pop("videos", None)
        if not target.strip() or not api_key.strip():
            st.warning("Fill in both fields first.")
        else:
            videos = _fetch(where, target.strip(), api_key.strip())
            if videos is not None:
                st.session_state["videos"] = (where, target.strip(), videos)

    # Kept between runs, so that changing the topic does not read YouTube again
    read: tuple[str, str, list[Video]] | None = st.session_state.get("videos")
    if read is None or read[0] != where:
        with st.expander("How to get a free key", icon=":material/key:"):
            st.markdown(
                "1. Open the [Google Cloud console](https://console.cloud.google.com/projectcreate)"
                " and create a project.\n"
                "2. Enable the [YouTube Data API v3]"
                "(https://console.cloud.google.com/apis/library/youtube.googleapis.com).\n"
                "3. Under [Credentials](https://console.cloud.google.com/apis/credentials), "
                "create an API key and restrict it to that API.\n\n"
                "Your key goes from this page to YouTube and nowhere else, "
                "and it is forgotten when you close the page."
            )
        return "", []
    if not read[2]:
        st.info("There are no public videos here.")
    return read[1], read[2]


def _fetch(where: str, target: str, api_key: str) -> list[Video] | None:
    client = YouTubeClient(api_key)
    bar = st.progress(0.0, "Asking YouTube for the list of videos")

    def show(done: int, total: int) -> None:
        bar.progress(done / total, f"Reading the videos: {done:,} of {total:,}")

    try:
        if where == ALL_YOUTUBE:
            return client.search(target)
        return client.channel_videos(target, show)
    except YouTubeError as error:
        st.error(str(error))
        return None
    finally:
        bar.empty()


def _filter(videos: Sequence[Video], name: str, start: list[str]) -> list[Match] | None:
    """Ask for the topic, and return the videos about it."""
    with st.container(key="filters"):
        topic, where, rest = st.columns(3, gap="medium")
    tags = Counter(tag.lower() for video in videos for tag in set(video.tags))
    words = topic.multiselect(
        "Topic",
        list(dict.fromkeys([*start, *(tag for tag, _ in tags.most_common(40))])),
        default=start,
        accept_new_options=True,
        placeholder="Type a word, then Enter",
        help="A video needs only one of the words. The list suggests the channel's own tags.",
        key=f"{name}-words",
    )
    terms = [word.strip() for word in words if word.strip()]
    matches = match_topic(videos, terms, in_description=True) if terms else []
    counts = Counter(match.field for match in matches)
    places = where.pills(
        "Where the word is",
        list(PLACES),
        selection_mode="multi",
        default=list(PLACES),
        format_func=lambda place: f"{PLACES[place]} {counts[place]}",
        help="Some channels repeat the same description under every video. "
        "Turn it off when it finds the wrong ones.",
        key=f"{name}-places",
    )
    with rest:
        found = _trim([match for match in matches if match.field in places], [])
    return found if terms else None


def _trim(matches: Sequence[Match], orders: list[str]) -> list[Match]:
    """Ask for the length and the order, and apply them."""
    length, order = st.columns(2, gap="medium")
    shortest = length.slider(
        "Shortest video", 0, 30, 4, format="%d min", help="4 leaves out most Shorts.", key="minutes"
    )
    rule = order.selectbox("Order", [*orders, *ORDERS], key=f"order-{len(orders)}")
    long_enough = timedelta(minutes=shortest)
    kept = [match for match in matches if match.video.duration >= long_enough]
    return sorted(kept, key=ORDERS[rule]) if rule in ORDERS else kept


def _review(found: Sequence[Match] | None) -> set[str]:
    """Show the videos found and their links, and return the ids of those left out by hand."""
    if found is None:
        st.info("Write a topic above to find the videos about it.", icon=":material/search:")
        return set()
    if not found:
        st.info(
            "Nothing matches. Add a word to the topic, look in more places, "
            "or allow shorter videos."
        )
        return set()
    left, right = st.columns([3, 1], gap="large")
    with left:
        dropped = ui.picker(
            [_card(match) for match in found],
            sorted(st.session_state.get("dropped", ())),
            key="picker",
        )
        st.session_state["dropped"] = dropped
    with right, st.container(key="take"):
        _take([match for match in found if match.video.id not in dropped])
    return dropped


def _card(match: Match) -> ui.Card:
    video = match.video
    invented = video.id.startswith("sample-")
    title = highlight(video.title, match.term, 200) if match.field == "title" else None
    excerpt = highlight(video.description, match.term) if match.field == "description" else None
    minutes, seconds = divmod(int(video.duration.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    return ui.Card(
        id=video.id,
        title=title or (video.title, "", ""),
        excerpt=excerpt,
        tag=match.term if match.field == "tags" else None,
        date=f"{video.published_at:%d %b %Y}".lstrip("0"),
        length=f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes}:{seconds:02}",
        url=None if invented else video.url,
        image=None if invented else f"https://i.ytimg.com/vi/{video.id}/mqdefault.jpg",
    )


def _take(chosen: Sequence[Match]) -> None:
    noun = "video" if len(chosen) == 1 else "videos"
    st.html(f'<p class="take-title">{len(chosen):,} {noun} to take</p>')
    if not chosen:
        st.markdown("Keep at least one video to get its link.")
        return
    size = st.session_state.get("size", 50)
    groups = list(batched((match.video.url for match in chosen), size))
    ui.copy_links(groups)
    st.link_button("Open Gemini Notebook", NOTEBOOK, icon=":material/open_in_new:", width="stretch")
    st.markdown("In a notebook, add a source, choose YouTube and paste.")
    with st.expander("More options"):
        st.number_input(
            "Links per notebook", 1, 600, 50, help="A free notebook holds 50 sources.", key="size"
        )
        ui.save_csv(render(chosen, "csv", size))
        for group in groups:
            st.code("\n".join(group), language=None, height=200)


main()

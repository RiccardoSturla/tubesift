"""The command line."""

import argparse
import os
import sys
from collections.abc import Sequence
from datetime import timedelta
from pathlib import Path

from tubesift.export import FORMATS, render
from tubesift.topics import Match, match_topic
from tubesift.youtube import YouTubeClient, YouTubeError

KEY_VARIABLE = "YOUTUBE_API_KEY"


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command and return its exit code."""
    args = _parser().parse_args(argv)
    api_key = os.environ.get(KEY_VARIABLE, "").strip()
    if not api_key:
        print(f"Set {KEY_VARIABLE} first. The README shows how to get a free key.", file=sys.stderr)
        return 2
    try:
        matches, seen = _find(YouTubeClient(api_key), args)
    except YouTubeError as error:
        print(error, file=sys.stderr)
        return 1

    shortest = timedelta(minutes=args.min_minutes)
    kept = [match for match in matches if match.video.duration >= shortest]
    print(f"Selected {len(kept)} of {seen} videos.", file=sys.stderr)
    if len(kept) < len(matches):
        print(
            f"{len(matches) - len(kept)} more were under {args.min_minutes:g} minutes.",
            file=sys.stderr,
        )
    if not kept:
        return 1

    text = render(kept, args.format, args.batch_size)
    if args.output:
        args.output.write_text(text, encoding="utf-8")
        print(f"Saved to {args.output}.", file=sys.stderr)
    else:
        print(text, end="")
    return 0


def _find(client: YouTubeClient, args: argparse.Namespace) -> tuple[list[Match], int]:
    if args.command == "channel":
        videos = client.channel_videos(args.channel)
        return match_topic(videos, args.topic, in_description=args.descriptions), len(videos)
    videos = client.search(args.query, args.limit)
    return [Match(video, args.query, "search") for video in videos], len(videos)


def _parser() -> argparse.ArgumentParser:
    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument("-f", "--format", choices=FORMATS, default="links")
    shared.add_argument("-o", "--output", type=Path, help="write to a file, not to the screen")
    shared.add_argument(
        "--min-minutes",
        type=float,
        default=0,
        metavar="N",
        help="leave out shorter videos, for example 4 to skip Shorts",
    )
    shared.add_argument(
        "--batch-size",
        type=_positive,
        default=50,
        metavar="N",
        help="links per group, 50 by default: the sources a free Gemini notebook can hold",
    )

    parser = argparse.ArgumentParser(prog="tubesift", description="Find YouTube videos on a topic.")
    commands = parser.add_subparsers(dest="command", required=True)

    channel = commands.add_parser(
        "channel", parents=[shared], help="search all the videos of one channel"
    )
    channel.add_argument(
        "channel", help="handle without the @, id or link, such as GoogleDevelopers"
    )
    channel.add_argument(
        "-t",
        "--topic",
        action="append",
        required=True,
        type=_text,
        help="word or phrase to look for; repeat it to accept any of several",
    )
    channel.add_argument(
        "--descriptions", action="store_true", help="look in the descriptions as well"
    )

    search = commands.add_parser("search", parents=[shared], help="search all of YouTube")
    search.add_argument("query", type=_text)
    search.add_argument("--limit", type=_positive, default=50, metavar="N", help="50 by default")
    return parser


def _positive(text: str) -> int:
    number = int(text)
    if number < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return number


def _text(text: str) -> str:
    if not text.strip():
        raise argparse.ArgumentTypeError("cannot be empty")
    return text.strip()


if __name__ == "__main__":
    sys.exit(main())

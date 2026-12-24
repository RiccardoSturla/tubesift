# tubesift

Find every video of a YouTube channel on a topic, and get the links ready to paste into Gemini Notebook.

```console
$ tubesift channel @safariumano -t giappone -t tokyo -t kyoto --min-minutes 4
```

## Why

I was planning a trip to Japan and wanted to know which places a travel YouTuber had been to. [Gemini Notebook](https://support.google.com/gemininotebook/answer/16215270) can answer questions about YouTube videos and cite them, but it needs the links, and the channel has years of videos. tubesift does that part: it reads the whole channel, keeps the videos on the topic and groups the links by how many a free notebook can hold.

## Set up

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Get a free key for the YouTube Data API. In the [Google Cloud console](https://console.cloud.google.com/), create a project, enable **YouTube Data API v3**, then create an API key under **Credentials**. Restrict the key to that API.
3. Put the key in the `YOUTUBE_API_KEY` environment variable. Never commit it.
4. Download this repository and run `uv run tubesift --help` in its folder.

## Use

| I want | Command |
|---|---|
| A channel's videos on a topic | `uv run tubesift channel @safariumano -t giappone` |
| Any of several words | `uv run tubesift channel @safariumano -t giappone -t tokyo -t "monte fuji"` |
| A table to check by eye | add `-f csv -o japan.csv` |
| No Shorts | add `--min-minutes 4` |
| Videos from all of YouTube | `uv run tubesift search "cosa vedere in Giappone" --limit 30` |

Then open a notebook, add a source, choose YouTube and paste the links.

## How it works

- **It reads the channel's uploads playlist instead of searching it.** The playlist is complete. It is also cheap: a channel with 1,000 videos takes 41 requests out of the [10,000 free ones a day](https://developers.google.com/youtube/v3/determine_quota_cost), while searches have a separate limit of 100 a day.
- **It matches whole words in titles and tags**, ignoring case and accents. `roma` does not find `panorama`, and `kyoto` finds `Kyōto`. The CSV says which word selected each video and where.
- **Descriptions are off by default.** Channels often repeat the same links under every video, which would bring in videos about something else. `--descriptions` turns them on.

## Limits

- It finds words, not meanings: a video called "The best ramen of my life" needs `-t ramen`.
- Gemini Notebook reads only videos with captions, and may refuse those uploaded in the last 72 hours. The API does not reliably say which videos have automatic captions, so tubesift cannot warn you.
- The API does not mark Shorts, so `--min-minutes` filters them by length.
- Pasting the links is still done by hand.

## Development

```console
uv sync
uv run pytest
uv run ruff check
uv run mypy
```

The tests use a fake YouTube, so they need no key and no network.

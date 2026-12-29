# tubesift

Find every video of a YouTube channel on a topic, and get the links ready to paste into Gemini Notebook.

```console
$ tubesift channel safariumano -t giappone -t japan --descriptions --min-minutes 4
```

## Why

I was looking for things to see in Japan, and I wanted to start from the places visited by [Nicolò Balini](https://www.youtube.com/@safariumano), an Italian travel YouTuber also known as Human Safari. [Gemini Notebook](https://support.google.com/gemininotebook/answer/16215270) can answer questions about YouTube videos, but it needs their links, and his channel has more than a thousand videos.

tubesift does that part. It reads the whole channel, keeps the videos on the topic and groups the links by how many a free notebook can hold. After that, I can ask the notebook where he went and what he recommends. It works with any channel and any topic.

## Web app

**[Open tubesift in the browser](https://riccardosturla.github.io/tubesift/)**, with nothing to install. The example works without a key. To read any channel, paste your own key: it goes from your browser to YouTube, and nowhere else.

![The web app: a red band where every hole is a video, the filters, and the videos found](docs/app.png)

Every hole in the red band is a video of the channel, and the white ones are about your topic. Each card shows the word that was found and where. Leave out the videos that you do not want, then copy the links of each notebook with one click.

It is a [Streamlit](https://streamlit.io) app that uses the same code as the command line. To run it on your computer:

```console
uv run --env-file .env streamlit run app.py
```

## Set up

1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/).
2. Get a free key for the YouTube Data API. In the [Google Cloud console](https://console.cloud.google.com/), create a project, enable **YouTube Data API v3**, then create an API key under **Credentials**. Restrict the key to that API.
3. Download this repository and open a terminal in its folder.
4. Save the key in one of the ways below.
5. Run `uv run tubesift --help`. The first time, uv creates the virtual environment in `.venv` and installs everything, so there is nothing to activate.

### Save the key

tubesift reads the key from the `YOUTUBE_API_KEY` environment variable. Choose one way to set it:

**In a `.env` file.** This works the same on every system. Copy the example, then open `.env` in an editor and paste your key after the `=`:

```console
cp .env.example .env
```

Add `--env-file .env` to each command, for example `uv run --env-file .env tubesift channel safariumano -t giappone`. Git ignores this file, so the key cannot be committed by mistake.

**In the terminal, until you close it.**

| System | Command |
|---|---|
| Windows (PowerShell) | `$env:YOUTUBE_API_KEY = "your-key"` |
| macOS and Linux | `export YOUTUBE_API_KEY="your-key"` |

## Use

| I want | Command |
|---|---|
| A channel's videos on a topic | `uv run tubesift channel safariumano -t giappone` |
| Any of several words | `uv run tubesift channel safariumano -t giappone -t japan -t "mount fuji"` |
| To look in the descriptions too | add `--descriptions` |
| A table to check by eye | add `-f csv -o japan.csv` |
| No Shorts | add `--min-minutes 4` |
| Videos from all of YouTube | `uv run tubesift search "things to see in Japan" --limit 30` |

The channel can be a handle, a channel id or a link. Write the handle without the `@`, or put it in quotes (`'@safariumano'`): PowerShell drops a word that starts with `@`.

Use the words that the channel uses: Balini's videos are in Italian, so the main one is `giappone`, Italian for Japan.

Then open a notebook, add a source, choose YouTube and paste the links.

## How it works

- **It reads the channel's uploads playlist instead of searching it.** The playlist is complete. It is also cheap: a channel with 1,000 videos takes 41 requests out of the [10,000 free ones a day](https://developers.google.com/youtube/v3/determine_quota_cost), while searches have a separate limit of 100 a day.
- **It matches whole words in titles and tags**, ignoring case and accents. `rome` does not find `Jerome`, and `kyoto` finds `Kyōto`. The CSV says which word selected each video and where.
- **Descriptions are searched only with `--descriptions`.** Some channels need it: Balini often writes "giappone" or "japan" in the description and not in the title. Others repeat the same links under every video, which brings in videos about something else. The CSV column `found_in` shows which videos to check.
- **The web app has no server.** [stlite](https://github.com/whitphx/stlite) runs Streamlit inside the browser, so GitHub Pages can host it, it never goes to sleep, and nobody else sees your key. The price is a slower start: the first visit downloads Python, and the next ones take about ten seconds.
- **The band, the cards and the copy buttons are Streamlit components**, in [`ui/`](ui): a little JavaScript for what the built-in widgets do not do. The cards keep the choices in the browser and tell Python about them, so quick clicks never wait. All the rest is plain Streamlit, with a light and a dark theme.
- **The example is renewed every week.** YouTube allows keeping its data for 30 days, so a scheduled workflow reads the channel again, and the app stops showing an example older than that. The videos are published with the site and never committed.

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

To see the site as GitHub Pages will show it:

```console
uv run python site/build.py
uv run python -m http.server -d _site
```

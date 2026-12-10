# How this profile README works

`README.md` is generated. Edit `README.tpl.md` and `data/*`, never `README.md` directly.

## What updates by itself, and what doesn't

| Part | Source | Updates |
|---|---|---|
| MID: active repos, versions, "pushed", 6-week sparklines | GitHub API | nightly |
| HIGH: released tracks, play counts | SoundCloud RSS + track pages | nightly, best effort |
| Header tag `UNRELEASED` → `OUT NOW`, header link | SoundCloud (title match) | nightly |
| Header spectrogram + band animations | the track's WAV | manual (local, see below) |
| Spotify | link only (no public data without OAuth) | manual |

```mermaid
flowchart LR
  WAV[track WAV, local only] -->|python -m readmegen.audio| P[data/spectrum.png + data/bands.json]
  CRON[GitHub Action 03:17 UTC] -->|python -m readmegen.build| B
  P --> B[build in memory]
  GH[GitHub API] --> B
  SC[SoundCloud RSS + pages] -.best effort.-> B
  T[README.tpl.md + data/*.toml] --> B
  B -->|all good| OUT[README.md + assets/*.svg + data/tracks.json]
  B -->|GitHub failed| STOP[nothing written, job fails]
```

If GitHub is down, nothing is written and the job fails. If SoundCloud fails, the
last known values from `data/tracks.json` are used.

## Common changes

- **Hide, pin, rename or re-describe a repo:** add it to `data/repos.toml`
  (`hide = true`, `pin = true`, `label = "…"`, `blurb = "…"`). Other repos show up
  on their own while they have pushes in the last 30 days.
- **Announce an unreleased track:** add an `[[unreleased]]` entry to
  `data/tracks.toml`. It drops off on its own once a track with that title is on SoundCloud.
- **Swap the header track** (needs Python 3.12 + numpy):
  ```sh
  python -m venv .venv && .venv/bin/pip install -r requirements-audio.txt
  .venv/bin/python -m readmegen.audio "path/to/track.wav" --title "Track Title" [--bpm 172] [--start 126.4]
  .venv/bin/python -m readmegen.build
  ```
  `--start` is the approximate second where the 8 bars begin (default: the loudest
  section). It snaps to the nearest downbeat. Never commit the WAV (`*.wav` is ignored).
  Then update `data/tracks.toml`: the `[[unreleased]]` entry whose title matches
  `--title` gets the "scrolling up top" hint, and the header flips to `OUT NOW`
  once a SoundCloud track has exactly that title. The caption "second drop, 8 bars"
  lives in `readmegen/svg.py`.
- **Run it now:** Actions → `readme` → *Run workflow*.

## Tests

`pytest -q` runs everything. CI runs `pytest -q -m "not audio"`, which needs no numpy.

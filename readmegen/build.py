"""Nightly build: data/* + GitHub + SoundCloud -> assets/*.svg, README.md, data/tracks.json.

    python -m readmegen.build [--root .]

Everything is rendered in memory first; files are written only when the
GitHub fetch and every render succeeded. SoundCloud is best effort.
"""
import argparse
import json
import pathlib
import sys
import tomllib
from datetime import UTC, date, datetime

from .github import GhError, fetch_repos, run_gh
from .render import render_high, render_mid, render_readme
from .soundcloud import http_get, refresh_tracks
from .svg import band_svg, spectrum_svg

OWNER = "dutchakdev"
BANDS = [("sub", "SUB", "20-60 Hz", "who"), ("mid", "MID", "250 Hz-4 kHz", "build"),
         ("high", "HIGH", "6-16 kHz", "release"), ("air", "AIR", "16 kHz+", "elsewhere")]


def main(root: pathlib.Path | str = ".", today: date | None = None, gh=run_gh, fetch=http_get) -> int:
    root = pathlib.Path(root)
    data = root / "data"
    today = today or datetime.now(UTC).date()
    bands = json.loads((data / "bands.json").read_text())
    overrides = tomllib.loads((data / "repos.toml").read_text()).get("repo", {})
    tcfg = tomllib.loads((data / "tracks.toml").read_text())
    cache_path = data / "tracks.json"
    cache = json.loads(cache_path.read_text()) if cache_path.exists() else []
    user = tcfg["soundcloud"]["user"]

    try:
        repos = fetch_repos(OWNER, today, overrides, gh=gh)
    except GhError as e:
        print(f"readmegen: GitHub fetch failed, nothing written: {e}", file=sys.stderr)
        return 1
    tracks, cache, header_slug = refresh_tracks(tcfg, cache, bands["header"], fetch=fetch)

    status = "OUT NOW" if header_slug else "UNRELEASED"
    header_url = f"https://soundcloud.com/{user}" + (f"/{header_slug}" if header_slug else "")
    files: dict[str, str] = {
        "assets/spectrum.svg": spectrum_svg((data / "spectrum.png").read_bytes(), cols=bands["cols"],
                                            loop_cols=bands["loop_cols"], bpm=bands["bpm"],
                                            title=bands["header"], status=status),
    }
    for key, name, hz, word in BANDS:
        files[f"assets/band-{key}.svg"] = band_svg(name, hz, word, bands["bands"][key], bands["beat"])
    files["README.md"] = render_readme((root / "README.tpl.md").read_text(), {
        "HEADER_URL": header_url, "HEADER": bands["header"], "BPM": f"{bands['bpm']:g}",
        "MID": render_mid(repos, today), "HIGH": render_high(tracks, user, bands["header"]),
        "PGP": (data / "pgp.asc").read_text().strip(),
    })
    files["data/tracks.json"] = json.dumps(cache, indent=1, ensure_ascii=False) + "\n"

    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    raise SystemExit(main(ap.parse_args().root))

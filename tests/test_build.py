import json
import pathlib
import shutil
from datetime import date

import pytest

from readmegen import build
from readmegen.github import GhError, GhNotFound

ROOT = pathlib.Path(__file__).parent.parent
TODAY = date(2026, 12, 10)
FEED = (pathlib.Path(__file__).parent / "fixtures" / "sc_feed.rss").read_text()
FEED_URL = "https://feeds.soundcloud.com/users/soundcloud:users:1649447423/sounds.rss"


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "data").mkdir()
    for f in ("repos.toml", "tracks.toml", "pgp.asc"):
        shutil.copy(ROOT / "data" / f, tmp_path / "data" / f)
    shutil.copy(ROOT / "README.tpl.md", tmp_path / "README.tpl.md")
    bands = {"header": "Both of Us", "bpm": 172.0, "beat": 60 / 172, "cols": 1152, "loop_cols": 768,
             "bands": {b: [[0.5] * 32] * 24 for b in ("sub", "mid", "high", "air")}}
    (tmp_path / "data" / "bands.json").write_text(json.dumps(bands))
    (tmp_path / "data" / "spectrum.png").write_bytes(b"\x89PNG fake")
    (tmp_path / "data" / "tracks.json").write_text("[]\n")
    (tmp_path / "README.md").write_text("OLD README\n")
    return tmp_path


def gh_ok(path, paginate=False):
    if path.startswith("users/"):
        return [{"name": "lidarka", "fork": False, "private": False, "owner": {"login": "dutchakdev"},
                 "pushed_at": "2026-12-09T10:00:00Z", "description": "d", "html_url": "https://github.com/dutchakdev/lidarka"}]
    if "/commits?" in path:
        return [{"commit": {"author": {"date": "2026-12-09T10:00:00Z"}}}]
    raise GhNotFound(path)


def gh_down(path, paginate=False):
    raise GhError("HTTP 503")


def fetch_feed(feed):
    def fetch(url):
        if url == FEED_URL:
            return feed
        raise OSError("blocked")
    return fetch


def snapshot(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()}


def test_build_keeps_readme_on_fetch_error(repo):
    before = snapshot(repo)
    assert build.main(repo, today=TODAY, gh=gh_down, fetch=fetch_feed(FEED)) != 0
    assert snapshot(repo) == before


def test_build_writes_everything(repo):
    assert build.main(repo, today=TODAY, gh=gh_ok, fetch=fetch_feed(FEED)) == 0
    readme = (repo / "README.md").read_text()
    for f in ("spectrum", "band-sub", "band-mid", "band-high", "band-air"):
        assert (repo / "assets" / f"{f}.svg").exists()
    assert "lidarka" in readme and "Found U" in readme and "BEGIN PGP PUBLIC KEY BLOCK" in readme
    assert "{{" not in readme
    assert "UNRELEASED" in (repo / "assets" / "spectrum.svg").read_text()
    assert '<a href="https://soundcloud.com/dutchakio"><img src="assets/spectrum.svg"' in readme


def test_build_is_idempotent(repo):
    build.main(repo, today=TODAY, gh=gh_ok, fetch=fetch_feed(FEED))
    first = snapshot(repo)
    build.main(repo, today=TODAY, gh=gh_ok, fetch=fetch_feed(FEED))
    assert snapshot(repo) == first


def test_build_switches_header_to_out_now(repo):
    feed = FEED.replace("<item>", """<item><title>Both of Us</title><link>https://soundcloud.com/dutchakio/both-of-us</link>
<pubDate>Thu, 10 Dec 2026 10:00:00 +0000</pubDate><itunes:duration>00:02:39</itunes:duration></item><item>""", 1)
    assert build.main(repo, today=TODAY, gh=gh_ok, fetch=fetch_feed(feed)) == 0
    readme = (repo / "README.md").read_text()
    assert "OUT NOW" in (repo / "assets" / "spectrum.svg").read_text()
    assert '<a href="https://soundcloud.com/dutchakio/both-of-us"><img src="assets/spectrum.svg"' in readme
    assert "scrolling up top" not in readme

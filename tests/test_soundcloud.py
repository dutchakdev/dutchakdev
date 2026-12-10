import pathlib

from readmegen.soundcloud import parse_feed, parse_track, refresh_tracks

FIX = pathlib.Path(__file__).parent / "fixtures"
FEED = (FIX / "sc_feed.rss").read_text()
TRACK = (FIX / "sc_track.html").read_text()
CFG = {"soundcloud": {"user": "dutchakio", "id": 1649447423, "max": 8},
       "unreleased": [{"title": "Both of Us", "length": "2:39"}]}
CACHE = [{"slug": "know-you", "title": "Know you", "date": "2026-04", "length": "3:32", "plays": 2514}]


def test_parse_feed_from_fixture():
    got = parse_feed(FEED)
    assert [t["slug"] for t in got] == ["found-u", "hard-to-see", "spiral"]
    assert got[0] == {"slug": "found-u", "title": "Found U", "date": "2026-12", "created": "2026-12-09T19:32:25Z",
                      "length": "2:51"}


def test_parse_track_from_fixture():
    t = parse_track(TRACK)
    assert t == {"slug": "let-my-walls-down", "title": "Let My Walls Down", "date": "2026-01",
                 "created": "2026-01-19T09:07:03Z", "length": "3:00", "plays": 2557}


def test_parse_track_garbage_is_none():
    assert parse_track("<html>nope") is None


def fake_fetch(pages):
    calls = []

    def fetch(url):
        calls.append(url)
        v = pages.get(url)
        if isinstance(v, Exception):
            raise v
        if v is None:
            raise OSError(f"404 {url}")
        return v
    fetch.calls = calls
    return fetch


FEED_URL = "https://feeds.soundcloud.com/users/soundcloud:users:1649447423/sounds.rss"


def test_refresh_tracks_discovers_new_release():
    feed = FEED.replace("<item>", """<item><title>Both of Us</title><link>https://soundcloud.com/dutchakio/both-of-us</link>
<pubDate>Thu, 10 Dec 2026 10:00:00 +0000</pubDate><itunes:duration>00:02:39</itunes:duration></item><item>""", 1)
    fetch = fake_fetch({FEED_URL: feed})
    tracks, cache, header_slug = refresh_tracks(CFG, CACHE, "Both of Us", fetch=fetch)
    assert header_slug == "both-of-us"
    assert not any(t.unreleased for t in tracks)
    assert "both-of-us" in {c["slug"] for c in cache}


def test_refresh_tracks_falls_back_on_garbage():
    fetch = fake_fetch({FEED_URL: "<html>nope", "https://soundcloud.com/dutchakio/know-you": OSError("blocked")})
    tracks, cache, header_slug = refresh_tracks(CFG, CACHE, "Both of Us", fetch=fetch)
    assert cache == CACHE
    assert header_slug is None
    assert [t.title for t in tracks] == ["Both of Us", "Know you"]
    assert tracks[0].unreleased and tracks[0].date == "soon"
    assert tracks[1].plays == 2514


def test_refresh_tracks_updates_plays_and_never_fetches_unreleased():
    page = TRACK.replace("2557", "130").replace("2026-01-19", "2026-10-23")
    pages = {FEED_URL: FEED, "https://soundcloud.com/dutchakio/found-u": page}
    fetch = fake_fetch(pages)
    tracks, cache, _ = refresh_tracks(CFG, CACHE, "Both of Us", fetch=fetch)
    assert not any("both-of-us" in u for u in fetch.calls)
    plays = {c["slug"]: c["plays"] for c in cache}
    assert plays["know-you"] == 2514          # still known from cache, not in the trimmed feed
    assert plays["found-u"] == 130
    assert [t.slug for t in tracks][:2] == ["", "found-u"]   # unreleased first, then newest


def test_refresh_tracks_caps_list():
    cfg = {**CFG, "soundcloud": {**CFG["soundcloud"], "max": 2}}
    tracks, _, _ = refresh_tracks(cfg, CACHE, "Both of Us", fetch=fake_fetch({FEED_URL: FEED}))
    assert len([t for t in tracks if not t.unreleased]) == 2


def test_refresh_tracks_warns_when_soundcloud_fails(capsys):
    refresh_tracks(CFG, CACHE, "Both of Us", fetch=fake_fetch({}))
    err = capsys.readouterr().err
    assert "::warning::" in err and "feed" in err


def test_same_month_newest_release_first():
    cache = [{"slug": "old", "title": "Old", "date": "2026-12", "created": "2026-12-01T00:00:00Z",
              "length": "3:00", "plays": 5}]
    feed = FEED.replace("<item>", """<item><title>New</title><link>https://soundcloud.com/dutchakio/new</link>
<pubDate>Thu, 10 Dec 2026 10:00:00 +0000</pubDate><itunes:duration>00:02:00</itunes:duration></item><item>""", 1)
    tracks, cache2, _ = refresh_tracks(CFG, cache, "Both of Us", fetch=fake_fetch({FEED_URL: feed}))
    released = [t.slug for t in tracks if not t.unreleased]
    assert released.index("new") < released.index("old")

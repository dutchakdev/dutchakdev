"""SoundCloud data for the HIGH band, best effort.

Discovery: the public RSS feed (lists every track). Play counts and upload
dates: each track page's `window.__sc_hydration` JSON. Any failure falls back
to the cached values in data/tracks.json; this module never raises.
"""
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET  # expat in CPython >= 3.12 refuses external entities / entity bombs
from email.utils import parsedate_to_datetime

from .model import Track

UA = "Mozilla/5.0 (readmegen)"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
HYDRATION = re.compile(r"window\.__sc_hydration\s*=\s*(\[.*?\]);\s*</script>", re.S)
MAX_BYTES = 3_000_000


def http_get(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.read(MAX_BYTES).decode("utf-8", "replace")


def _mmss(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def parse_feed(xml: str) -> list[dict]:
    """[{slug, title, date "YYYY-MM", length "m:ss"}], newest first. Raises on bad XML."""
    out = []
    for it in ET.fromstring(xml).iter("item"):
        link = (it.findtext("link") or "").rstrip("/")
        h, m, s = (int(v) for v in (it.findtext(f"{ITUNES}duration") or "0:0:0").split(":"))
        pub = parsedate_to_datetime(it.findtext("pubDate"))
        out.append({"slug": link.rsplit("/", 1)[-1], "title": it.findtext("title") or "",
                    "date": pub.strftime("%Y-%m"), "created": pub.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "length": _mmss(h * 3600 + m * 60 + s)})
    return out


def parse_track(html: str) -> dict | None:
    m = HYDRATION.search(html)
    if not m:
        return None
    try:
        for e in json.loads(m.group(1)):
            if e.get("hydratable") == "sound":
                d = e["data"]
                return {"slug": d["permalink"], "title": d["title"], "date": d["created_at"][:7],
                        "created": d["created_at"],
                        "length": _mmss(int(d["duration"]) // 1000), "plays": int(d["playback_count"])}
    except (ValueError, KeyError, TypeError):
        return None
    return None


def refresh_tracks(cfg: dict, cache: list[dict], header: str, fetch=http_get) -> tuple[list[Track], list[dict], str | None]:
    """-> (tracks for HIGH: unreleased first, then newest released up to cfg.soundcloud.max;
           new cache; slug of the header track once it is released, else None)."""
    sc = cfg["soundcloud"]
    known = {c["slug"]: dict(c) for c in cache}
    order = [c["slug"] for c in cache]
    try:
        feed = parse_feed(fetch(f"https://feeds.soundcloud.com/users/soundcloud:users:{sc['id']}/sounds.rss"))
    except Exception as e:
        print(f"::warning::readmegen: SoundCloud feed failed, using cache: {e}", file=sys.stderr)
        feed = []
    for f in feed:
        prev = known.get(f["slug"], {})
        known[f["slug"]] = {**f, **{k: prev[k] for k in ("date", "created") if k in prev}, "plays": prev.get("plays")}
        if f["slug"] not in order:
            order.append(f["slug"])
    failed = 0
    for slug, entry in known.items():
        try:
            page = parse_track(fetch(f"https://soundcloud.com/{sc['user']}/{slug}"))
        except Exception:
            page = None
        if page:
            entry["plays"], entry["date"], entry["created"] = page["plays"], page["date"], page["created"]
        else:
            failed += 1
    if failed:
        print(f"::warning::readmegen: {failed}/{len(known)} SoundCloud track pages failed, using cached plays",
              file=sys.stderr)
    released = sorted((known[s] for s in order), key=lambda c: c.get("created") or c["date"], reverse=True)
    titles = {c["title"].casefold(): c["slug"] for c in released}
    header_slug = titles.get(header.casefold())
    tracks = [Track(title=u["title"], slug="", date="soon", length=u["length"], unreleased=True)
              for u in cfg.get("unreleased", []) if u["title"].casefold() not in titles]
    tracks += [Track(title=c["title"], slug=c["slug"], date=c["date"], length=c["length"], plays=c.get("plays"))
               for c in released[: sc.get("max", 8)]]
    return tracks, released, header_slug

"""Text sections of the README (<pre> bodies) and the template fill."""
import html
import math
import re
from datetime import date

from .model import Repo, Track

SPARK = "▁▂▃▄▅▆▇█"
NAME_W, VER_W, AGO_W, TITLE_W = 20, 9, 11, 26


def spark(daily: list[int]) -> str:
    """Two days per char; zero is the baseline, any activity is at least one step above it."""
    pairs = [sum(daily[i:i + 2]) for i in range(0, len(daily), 2)]
    top = math.log1p(max(pairs, default=0) or 1)
    return "".join(SPARK[0] if v == 0 else SPARK[max(1, round(math.log1p(v) / top * 7))] for v in pairs)


def ago(pushed: date, today: date) -> str:
    n = (today - pushed).days
    return "today" if n <= 0 else "yesterday" if n == 1 else f"{n}d ago"


def _cell(text: str, width: int, url: str | None = None, bold: bool = False) -> str:
    """Escaped, optionally linked text padded/truncated to `width` visible chars."""
    t = text if len(text) < width else text[: width - 2] + "…"     # always leave one space
    inner = html.escape(t, quote=False)
    if bold:
        inner = f"<b>{inner}</b>"
    if url:
        inner = f'<a href="{html.escape(url)}">{inner}</a>'
    return inner + " " * (width - len(t))


def render_mid(repos: list[Repo], today: date) -> str:
    if not repos:
        return "quiet month. building something."
    out = ["<b>what I maintain     version  pushed     last 6 weeks</b>"]
    for r in repos:
        out.append(_cell(r.name, NAME_W, r.url) + _cell(r.version, VER_W) + _cell(ago(r.pushed, today), AGO_W)
                   + spark(r.daily))
        out.append("  " + html.escape(r.blurb, quote=False))
    return "\n".join(out)


def _plays(n: int | None) -> str:
    if n is None:
        return ""
    return f"{n / 1000:.1f}k plays" if n >= 1000 else f"{n:>4} plays"


def render_high(tracks: list[Track], user: str, header: str = "") -> str:
    out = []
    for t in tracks:
        if t.unreleased:
            hint = "that one, scrolling up top" if t.title.casefold() == header.casefold() else ""
            out.append((f"{'soon':<9}" + _cell(t.title, TITLE_W, bold=True) + f"{t.length:<7}{hint}").rstrip())
        else:
            url = f"https://soundcloud.com/{user}/{t.slug}"
            out.append(f"{t.date:<9}" + _cell(t.title, TITLE_W, url) + f"{t.length:<7}{_plays(t.plays)}".rstrip())
    return "\n".join(out)


def render_readme(tpl: str, ctx: dict[str, str]) -> str:
    out = tpl
    for k, v in ctx.items():
        out = out.replace("{{" + k + "}}", v)
    left = re.findall(r"\{\{[A-Z_]+\}\}", out)
    if left:
        raise ValueError(f"unfilled placeholders: {left}")
    return out

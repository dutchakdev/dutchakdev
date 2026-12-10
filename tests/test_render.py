import re
from datetime import date

import pytest

from readmegen.model import Repo, Track
from readmegen.render import ago, render_high, render_mid, render_readme, spark

TODAY = date(2026, 12, 10)


def visible(line: str) -> str:
    import html
    return html.unescape(re.sub(r"<[^>]+>", "", line))


def mk(name="a", blurb="b", daily=None, pushed=TODAY, version="v1"):
    return Repo(name=name, url=f"https://github.com/x/{name}", version=version, pushed=pushed, blurb=blurb,
                daily=daily or [0] * 42)


def test_spark_len_and_zero():
    assert spark([0] * 42) == "▁" * 21


def test_spark_activity_is_visible_above_zero():
    s = spark([0] * 40 + [1, 50])
    assert len(s) == 21 and s[-1] == "█" and s[0] == "▁"
    assert spark([0] * 41 + [1])[-1] != "▁"


def test_ago():
    assert ago(TODAY, TODAY) == "today"
    assert ago(date(2026, 12, 9), TODAY) == "yesterday"
    assert ago(date(2026, 12, 1), TODAY) == "9d ago"


def test_mid_escapes_and_truncates():
    out = render_mid([mk(name="a-very-long-repository-name-x", blurb="x < y & z")], TODAY)
    lines = out.splitlines()
    row = visible(lines[1])
    assert row[:20] == "a-very-long-reposi… "
    assert row[20:] .startswith("v1")
    assert "x &lt; y &amp; z" in out
    assert '<a href="https://github.com/x/a-very-long-repository-name-x">' in out


def test_mid_columns_align():
    out = render_mid([mk(name="ab", version="v0.12.0"), mk(name="lidarka", version="-", pushed=date(2026, 12, 9))], TODAY)
    rows = [visible(l) for l in out.splitlines()[1::2]]
    assert all(r.index(s) == 40 for r, s in zip(rows, ("▁" * 21, "▁" * 21)))


def test_mid_empty():
    assert "quiet month. building something." in render_mid([], TODAY)


def test_high_rows():
    tracks = [Track("Both of Us", "", "soon", "2:39", unreleased=True),
              Track("Let My Walls Down", "let-my-walls-down", "2026-01", "3:00", plays=2557),
              Track("Hard to see", "hard-to-see", "2026-09", "3:40", plays=237),
              Track("New <one>", "new-one", "2026-12", "2:00", plays=None)]
    out = render_high(tracks, "dutchakio", header="Both of Us")
    lines = [visible(l) for l in out.splitlines()]
    assert lines[0].startswith("soon     Both of Us") and lines[0].endswith("that one, scrolling up top")
    assert "<b>Both of Us</b>" in out
    assert lines[1].endswith("2.6k plays") and lines[2].endswith(" 237 plays")
    assert '<a href="https://soundcloud.com/dutchakio/let-my-walls-down">' in out
    assert "New &lt;one&gt;" in out and lines[3].rstrip().endswith("2:00")


def test_render_readme_rejects_leftover_placeholder():
    assert render_readme("a {{X}} b", {"X": "1"}) == "a 1 b"
    with pytest.raises(ValueError):
        render_readme("a {{X}} {{Y}}", {"X": "1"})


def test_truncated_cell_keeps_a_space_before_next_column():
    out = render_mid([mk(name="paseo-plugin-new-thing", version="v1.0.0-beta.1")], TODAY)
    row = visible(out.splitlines()[1])
    assert row[19] == " " and row[28] == " "
    assert row[20:28] == "v1.0.0-…"


def test_mid_header_aligns_with_columns():
    head = visible(render_mid([mk()], TODAY).splitlines()[0])
    assert (head.index("version"), head.index("pushed"), head.index("last 6 weeks")) == (20, 29, 40)


def test_high_hint_only_on_header_track():
    tracks = [Track("Both of Us", "", "soon", "2:39", unreleased=True), Track("Other", "", "soon", "3:00", unreleased=True)]
    lines = [visible(l) for l in render_high(tracks, "u", header="Both of Us").splitlines()]
    assert lines[0].endswith("that one, scrolling up top")
    assert "scrolling" not in lines[1]

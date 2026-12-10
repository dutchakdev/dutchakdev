"""GitHub activity for the MID band, via the `gh` CLI (GH_TOKEN in CI)."""
import json
import subprocess
from collections import Counter
from datetime import date, datetime, timedelta
from typing import Any, Callable

from .model import Repo

WINDOW_DAYS = 42        # sparkline span
ACTIVE_DAYS = 30        # "actively maintained" cut-off
BLURB_MAX = 48


class GhError(Exception):
    pass


class GhNotFound(GhError):
    pass


class GhEmpty(GhError):
    """HTTP 409: the repository has no commits yet."""


def run_gh(path: str, paginate: bool = False) -> Any:
    cmd = ["gh", "api", path]
    if paginate:
        cmd += ["--paginate", "--jq", ".[]"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        err = p.stderr.strip()
        kind = GhNotFound if "HTTP 404" in err else GhEmpty if "HTTP 409" in err else GhError
        raise kind(f"gh api {path}: {err}")
    if paginate:
        return [json.loads(line) for line in p.stdout.splitlines() if line.strip()]
    return json.loads(p.stdout)


def _pushed(r: dict) -> date:
    return datetime.fromisoformat(r["pushed_at"].replace("Z", "+00:00")).date()


def select_repos(raw: list[dict], *, owner: str, today: date, overrides: dict[str, dict]) -> list[dict]:
    """Own, public, non-fork repos pushed in the last 30 days (minus the profile repo).
    `pin` always shows (first); `hide` never shows."""
    cutoff = today - timedelta(days=ACTIVE_DAYS)
    out = []
    for r in raw:
        ov = overrides.get(r["name"], {})
        if (r["owner"]["login"] != owner or r["fork"] or r["private"] or r["name"] == owner or ov.get("hide")):
            continue
        if ov.get("pin") or _pushed(r) >= cutoff:
            out.append(r)
    return sorted(out, key=lambda r: (not overrides.get(r["name"], {}).get("pin", False), -_pushed(r).toordinal(),
                                      r["name"]))


def _blurb(r: dict, ov: dict) -> str:
    if ov.get("blurb"):
        return ov["blurb"]
    d = (r.get("description") or "").strip()
    return d if len(d) <= BLURB_MAX else d[: BLURB_MAX - 1].rstrip() + "…"


def fetch_repos(owner: str, today: date, overrides: dict[str, dict],
                gh: Callable[..., Any] = run_gh) -> list[Repo]:
    raw = gh(f"users/{owner}/repos?type=owner&sort=pushed&per_page=100", paginate=True)
    start = today - timedelta(days=WINDOW_DAYS - 1)
    out = []
    for r in select_repos(raw, owner=owner, today=today, overrides=overrides):
        name = r["name"]
        try:
            commits = gh(f"repos/{owner}/{name}/commits?since={start.isoformat()}T00:00:00Z&per_page=100",
                         paginate=True)
        except GhEmpty:
            commits = []
        per_day = Counter(c["commit"]["author"]["date"][:10] for c in commits)
        daily = [per_day.get((start + timedelta(days=i)).isoformat(), 0) for i in range(WINDOW_DAYS)]
        try:
            version = gh(f"repos/{owner}/{name}/releases/latest")["tag_name"]
        except GhNotFound:
            version = "-"
        out.append(Repo(name=overrides.get(name, {}).get("label", name), url=r["html_url"], version=version, pushed=_pushed(r),
                        blurb=_blurb(r, overrides.get(name, {})), daily=daily))
    return out

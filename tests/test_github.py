from datetime import date

import pytest

from readmegen.github import GhError, GhNotFound, fetch_repos, select_repos

TODAY = date(2026, 12, 10)
OWNER = "dutchakdev"


def repo(name, pushed="2026-12-09T10:00:00Z", fork=False, private=False, owner=OWNER, desc="d"):
    return {"name": name, "fork": fork, "private": private, "owner": {"login": owner},
            "pushed_at": pushed, "description": desc, "html_url": f"https://github.com/{owner}/{name}"}


def test_select_repos_excludes_self_forks_private_stale():
    raw = [repo(OWNER), repo("forked", fork=True), repo("secret", private=True),
           repo("stale", pushed="2026-11-09T00:00:00Z"), repo("other-owner", owner="someone"),
           repo("older", pushed="2026-12-01T00:00:00Z"), repo("newer", pushed="2026-12-10T08:00:00Z")]
    got = [r["name"] for r in select_repos(raw, owner=OWNER, today=TODAY, overrides={})]
    assert got == ["newer", "older"]


def test_pin_and_hide_overrides():
    raw = [repo("a", pushed="2026-12-10T00:00:00Z"), repo("b", pushed="2026-12-09T00:00:00Z"),
           repo("pinned-stale", pushed="2025-01-01T00:00:00Z"), repo("hidden")]
    ov = {"pinned-stale": {"pin": True}, "hidden": {"hide": True}}
    got = [r["name"] for r in select_repos(raw, owner=OWNER, today=TODAY, overrides=ov)]
    assert got == ["pinned-stale", "a", "b"]


class FakeGh:
    def __init__(self, repos, commits=None, releases=None, fail=None):
        self.repos, self.commits, self.releases, self.fail = repos, commits or {}, releases or {}, fail

    def __call__(self, path, paginate=False):
        if self.fail and self.fail in path:
            raise GhError("boom")
        if path.startswith(f"users/{OWNER}/repos"):
            return self.repos
        if "/commits?" in path:
            name = path.split("/")[2]
            return [{"commit": {"author": {"date": d}}} for d in self.commits.get(name, [])]
        if path.endswith("/releases/latest"):
            name = path.split("/")[2]
            if name not in self.releases:
                raise GhNotFound("404")
            return {"tag_name": self.releases[name]}
        raise AssertionError(path)


def test_fetch_repos_version_fallback():
    gh = FakeGh([repo("a")], releases={})
    (r,) = fetch_repos(OWNER, TODAY, {}, gh=gh)
    assert r.version == "-"


def test_fetch_repos_uses_release_tag_and_blurb_override():
    gh = FakeGh([repo("a", desc="x" * 80)], releases={"a": "v1.2.3"})
    (r,) = fetch_repos(OWNER, TODAY, {"a": {"blurb": "short"}}, gh=gh)
    assert (r.version, r.blurb) == ("v1.2.3", "short")
    (r2,) = fetch_repos(OWNER, TODAY, {}, gh=gh)
    assert len(r2.blurb) == 48 and r2.blurb.endswith("…")


def test_daily_is_42_days_oldest_first():
    commits = {"a": ["2026-12-10T01:00:00Z", "2026-12-10T02:00:00Z", "2026-10-30T12:00:00Z", "2026-10-29T12:00:00Z"]}
    (r,) = fetch_repos(OWNER, TODAY, {}, gh=FakeGh([repo("a")], commits=commits))
    assert len(r.daily) == 42
    assert r.daily[-1] == 2           # today
    assert r.daily[0] == 1            # 2026-10-30 = today - 41
    assert sum(r.daily) == 3          # 10-29 is outside the window


def test_fetch_repos_propagates_errors():
    with pytest.raises(GhError):
        fetch_repos(OWNER, TODAY, {}, gh=FakeGh([repo("a")], fail="/commits?"))


def test_label_override_changes_display_name_not_url():
    gh = FakeGh([repo("paseo-plugin-account-switcher")])
    (r,) = fetch_repos(OWNER, TODAY, {"paseo-plugin-account-switcher": {"label": "account-switcher"}}, gh=gh)
    assert r.name == "account-switcher"
    assert r.url.endswith("/paseo-plugin-account-switcher")


def test_commit_query_counts_all_authors():
    seen = []

    class Spy(FakeGh):
        def __call__(self, path, paginate=False):
            seen.append(path)
            return super().__call__(path, paginate)

    fetch_repos(OWNER, TODAY, {}, gh=Spy([repo("a")]))
    commit_paths = [p for p in seen if "/commits?" in p]
    assert commit_paths and all("author=" not in p for p in commit_paths)


def test_fetch_repos_empty_repo_has_zero_activity():
    from readmegen.github import GhEmpty

    class Empty(FakeGh):
        def __call__(self, path, paginate=False):
            if "/commits?" in path:
                raise GhEmpty("409 Git Repository is empty")
            return super().__call__(path, paginate)

    (r,) = fetch_repos(OWNER, TODAY, {}, gh=Empty([repo("fresh")]))
    assert r.daily == [0] * 42


def test_run_gh_maps_http_status(monkeypatch):
    import subprocess

    from readmegen import github

    def fake_run(cmd, **kw):
        msg = {"a": "gh: Not Found (HTTP 404)", "b": "gh: Git Repository is empty. (HTTP 409)", "c": "gh: (HTTP 503)"}
        return subprocess.CompletedProcess(cmd, 1, "", msg[cmd[2]])

    monkeypatch.setattr(github.subprocess, "run", fake_run)
    with pytest.raises(github.GhNotFound):
        github.run_gh("a")
    with pytest.raises(github.GhEmpty):
        github.run_gh("b")
    with pytest.raises(github.GhError) as e:
        github.run_gh("c")
    assert type(e.value) is github.GhError

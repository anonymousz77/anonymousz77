import datetime as dt
import json
import sys
import tomllib
from pathlib import Path

import pytest
from defusedxml import ElementTree as ET

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import update_card as uc  # noqa: E402

PROFILE = tomllib.loads((ROOT / "profile.toml").read_text(encoding="utf-8"))
TODAY = dt.date(2026, 12, 15)
SVG = "{http://www.w3.org/2000/svg}"


def text(segs):
    return "".join(t for t, _ in segs)


# ---------------------------------------------------------------- uptime ----
@pytest.mark.parametrize(
    "since, today, want",
    [
        (dt.date(2025, 4, 26), dt.date(2026, 12, 15), "1 year, 7 months, 19 days"),
        (dt.date(2025, 4, 26), dt.date(2025, 4, 27), "1 day"),
        (dt.date(2025, 4, 26), dt.date(2025, 4, 26), "0 days"),
        (dt.date(2025, 1, 31), dt.date(2025, 3, 1), "1 month, 1 day"),
        (dt.date(2024, 2, 29), dt.date(2025, 3, 1), "1 year, 1 day"),
        (dt.date(2025, 4, 26), dt.date(2026, 4, 26), "1 year, 0 days · anniversary"),
    ],
)
def test_uptime(since, today, want):
    assert uc.uptime(since, today) == want


# ---------------------------------------------------------- line layout ----
def test_dotted_is_exact_width():
    for value in ["x", "Windows 11", "a" * 30]:
        assert len(text(uc.dotted(["OS"], value, 60))) == 60


def test_dotted_refuses_overflow():
    with pytest.raises(uc.LineTooLong):
        uc.dotted(["Languages", "Programming"], "x" * 40, 60)


def test_header_is_exact_width():
    assert len(text(uc.header("- Contact", 60))) == 60


@pytest.mark.parametrize("narrow,width", [(False, uc.WIDTH_CHARS), (True, uc.NARROW_CHARS)])
def test_every_card_line_fits(narrow, width):
    st = uc.sample_stats(PROFILE)
    for line in uc.build_lines(PROFILE, st, TODAY, narrow=narrow):
        assert len(text(line)) <= width, text(line)


@pytest.mark.parametrize("narrow,width", [(False, uc.WIDTH_CHARS), (True, uc.NARROW_CHARS)])
def test_big_numbers_still_fit(narrow, width):
    st = uc.Stats(dt.date(2015, 1, 1), 999, 9999, 99999, 999999, 99999, 9_999_999, 9_999_999)
    for line in uc.build_lines(PROFILE, st, TODAY, narrow=narrow):
        assert len(text(line)) <= width, text(line)


def test_fitted_wraps_long_values_right_aligned():
    rows = [text(r) for r in uc.fitted(["Languages", "Programming"], "Python, TypeScript, JS, Java, Rust", 30)]
    assert rows[0] == ". Languages.Programming:"
    assert all(len(r) == 30 for r in rows[1:])
    assert " ".join(r.strip() for r in rows[1:]) == "Python, TypeScript, JS, Java, Rust"


def test_narrow_card_puts_stats_before_portrait():
    art = ["@@@@", "####"]
    svg = uc.render(PROFILE, uc.sample_stats(PROFILE), art, "dark", TODAY, narrow=True)
    root = ET.fromstring(svg)
    ns = "{http://www.w3.org/2000/svg}"
    ascii_el = next(e for e in root.iter(ns + "text") if e.get("class") == "ascii")
    stats_y = max(float(ts.get("y")) for ts in root.iter(ns + "tspan")
                  if ts.get("y") and "Commits" in "".join(ts.itertext()))
    assert float(ascii_el.get("y")) > stats_y


@pytest.mark.parametrize("hide", [[], ["stars"], ["stars", "followers"], ["repos", "stars", "commits", "followers"]])
def test_hidden_stats_are_gone(hide):
    st = uc.sample_stats(PROFILE)
    lines = [text(l) for l in uc.stat_lines(st, set(hide), 33, 24)]
    joined = " ".join(lines)
    for label in ("Repos", "Stars", "Commits", "Followers"):
        assert (label in joined) == (label.lower() not in hide)


# ------------------------------------------------------------- rendering ----
@pytest.mark.parametrize("narrow", [False, True])
@pytest.mark.parametrize("theme", ["dark", "light"])
def test_render_is_valid_svg_with_embedded_font(theme, narrow):
    art = ["  @@  ", " <&> "]  # characters that must be escaped
    svg = uc.render(PROFILE, uc.sample_stats(PROFILE), art, theme, TODAY, narrow=narrow)
    root = ET.fromstring(svg)
    assert root.tag == f"{SVG}svg"
    assert "data:font/woff2;base64," in svg
    assert "http" not in svg.split("<style>")[1].split("</style>")[0]  # no outside fonts
    body = "".join(root.itertext())
    assert PROFILE["contact"]["email"] in body
    assert "<&>" in body


def test_themes_differ_only_in_colour():
    st = uc.sample_stats(PROFILE)
    dark = uc.render(PROFILE, st, ["@"], "dark", TODAY)
    light = uc.render(PROFILE, st, ["@"], "light", TODAY)
    def visible(svg):
        return ["".join(t.itertext()) for t in ET.fromstring(svg).iter(f"{SVG}text")]

    assert visible(dark) == visible(light)
    assert uc.THEMES["dark"]["bg"] in dark and uc.THEMES["light"]["bg"] in light


# ---------------------------------------------------------- live (mocked) --
class FakeGitHub:
    calls_for = []

    def __init__(self, token, login):
        self.calls = 0

    def user(self):
        return {"id": "U1", "createdAt": "2025-04-26T10:00:00Z", "followers": {"totalCount": 3}}

    def repos(self, aff):
        mine = [
            {"nameWithOwner": "me/public", "isFork": False, "isPrivate": False, "stargazerCount": 5,
             "defaultBranchRef": {"target": {"oid": "a1"}}},
            {"nameWithOwner": "me/secret-plan", "isFork": False, "isPrivate": True, "stargazerCount": 0,
             "defaultBranchRef": {"target": {"oid": "b1"}}},
            {"nameWithOwner": "me/fork", "isFork": True, "isPrivate": False, "stargazerCount": 100,
             "defaultBranchRef": None},
        ]
        if aff == ["OWNER"]:
            return mine
        return mine + [{"nameWithOwner": "org/shared", "isFork": False, "isPrivate": False, "stargazerCount": 9,
                        "defaultBranchRef": {"target": {"oid": "c1"}}}]

    def my_commits(self, name, author_id, cap):
        FakeGitHub.calls_for.append(name)
        return {"me/public": (10, 1000, 100), "me/secret-plan": (5, 500, 50), "org/shared": (2, 20, 2)}[name]


def test_live_stats_counts_and_cache(tmp_path, monkeypatch):
    monkeypatch.setattr(uc, "GitHub", FakeGitHub)
    monkeypatch.setattr(uc, "CACHE", tmp_path / "stats.json")
    monkeypatch.setenv("GH_STATS_TOKEN", "x")
    FakeGitHub.calls_for = []

    st = uc.live_stats("me", cap=5000)
    assert (st.repos, st.contributed, st.stars, st.followers) == (3, 4, 5, 3)  # fork stars excluded
    assert (st.commits, st.loc_add, st.loc_del) == (17, 1520, 152)
    assert st.created_at == dt.date(2025, 4, 26)

    cache_text = (tmp_path / "stats.json").read_text()
    assert "secret-plan" not in cache_text  # private repo names never stored
    secret_key = uc.hashlib.sha256(b"me/secret-plan").hexdigest()[:24]
    assert secret_key not in cache_text and '"b1"' not in cache_text  # nor its hash or commit id
    assert json.loads(cache_text)["_cap"] == 5000

    FakeGitHub.calls_for = []
    uc.live_stats("me", cap=5000)
    assert FakeGitHub.calls_for == ["me/secret-plan"]  # public repos from cache; private recounted

    FakeGitHub.calls_for = []
    uc.live_stats("me", cap=2000)
    assert len(FakeGitHub.calls_for) == 3  # cap changed: recount


def test_missing_token_fails_clearly(monkeypatch):
    monkeypatch.delenv("GH_STATS_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    with pytest.raises(SystemExit, match="GH_STATS_TOKEN"):
        uc.live_stats("me", cap=5000)


def test_narrow_card_is_narrower_and_taller():
    st, art = uc.sample_stats(PROFILE), ["@" * 56] * 33
    wide = ET.fromstring(uc.render(PROFILE, st, art, "dark", TODAY))
    narrow = ET.fromstring(uc.render(PROFILE, st, art, "dark", TODAY, narrow=True))
    assert int(narrow.get("width")) < int(wide.get("width"))
    assert int(narrow.get("height")) > int(wide.get("height"))

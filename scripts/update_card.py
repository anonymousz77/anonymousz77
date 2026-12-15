"""Draw the neofetch-style profile card (dark + light SVG).

Fetches live numbers from GitHub's GraphQL API, or uses sample numbers with
--sample, and writes assets/card-dark.svg and assets/card-light.svg.

Environment (live mode):
    GH_STATS_TOKEN  read-only token (falls back to GITHUB_TOKEN)

Usage:
    python scripts/update_card.py            # live numbers
    python scripts/update_card.py --sample   # sample numbers from profile.toml
"""

from __future__ import annotations

import argparse
import calendar
import datetime as dt
import hashlib
import json
import os
import sys
import time
import tomllib
from dataclasses import dataclass
from pathlib import Path
from xml.sax.saxutils import escape

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
from svgfont import font_face  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache" / "stats.json"
API = "https://api.github.com/graphql"

# ---------------------------------------------------------------- layout ----
WIDTH_CHARS = 60          # every dotted line on the right is this many chars
NARROW_CHARS = 36         # phone card: 36 chars at 16px in a 392-wide box (renders ~0.88x)
NARROW_PAD = 20
TEXT_PX, TEXT_LINE = 16, 21
ASCII_PX, ASCII_LINE = 12, 15  # largest portrait font; bigger art shrinks to ASCII_BOX_W
ASCII_BOX_W = 404
PAD = 24
CHAR_W = 0.6              # JetBrains Mono advance width, in em

THEMES = {
    "dark": dict(bg="#161b22", border="#30363d", text="#c9d1d9", key="#ffa657",
                 value="#a5d6ff", dots="#616e7f", add="#3fb950", dele="#f85149",
                 ascii="#c9d1d9"),
    "light": dict(bg="#f6f8fa", border="#d0d7de", text="#24292f", key="#953800",
                  value="#0a3069", dots="#8c959f", add="#1a7f37", dele="#cf222e",
                  ascii="#424a53"),
}


# ----------------------------------------------------------------- data -----
@dataclass
class Stats:
    created_at: dt.date
    repos: int
    contributed: int
    stars: int
    commits: int
    followers: int
    loc_add: int
    loc_del: int


def add_months(d: dt.date, months: int) -> dt.date:
    """Add calendar months, clipping the day (Jan 31 + 1 month = Feb 28/29)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    return dt.date(year, month, min(d.day, calendar.monthrange(year, month)[1]))


def uptime(since: dt.date, today: dt.date) -> str:
    """'1 year, 7 months, 19 days' between two dates (calendar-correct)."""
    months = (today.year - since.year) * 12 + today.month - since.month
    while months > 0 and add_months(since, months) > today:
        months -= 1
    days = (today - add_months(since, months)).days
    y, m = divmod(months, 12)
    parts = [(y, "year"), (m, "month"), (days, "day")]
    text = ", ".join(f"{n} {u}{'' if n == 1 else 's'}" for n, u in parts if n or u == "day")
    if days == 0 and m == 0 and y > 0:
        text += " · anniversary"
    return text


class Timeout(RuntimeError):
    """GitHub kept timing out on a query (it was too heavy)."""


class GitHub:
    def __init__(self, token: str, login: str):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"bearer {token}"
        self.login = login
        self.calls = 0

    def q(self, query: str, **variables) -> dict:
        """POST a GraphQL query. Retries GitHub's occasional 502/503/504."""
        for attempt in range(5):
            self.calls += 1
            r = self.s.post(API, json={"query": query, "variables": variables}, timeout=60)
            if r.status_code in (502, 503, 504):
                raise_after = attempt == 4
                if raise_after:
                    break
                time.sleep(2 ** attempt)
                continue
            break
        if r.status_code in (502, 503, 504):
            raise Timeout(r.status_code)
        if r.status_code != 200:
            raise SystemExit(f"GitHub API {r.status_code}: {r.text[:300]}")
        body = r.json()
        if body.get("errors"):
            raise SystemExit(f"GitHub API error: {body['errors'][0].get('message')}")
        return body["data"]

    def user(self) -> dict:
        return self.q(
            """query($login:String!){ user(login:$login){
                 id createdAt followers{totalCount} } }""",
            login=self.login,
        )["user"]

    def repos(self, affiliations: list[str]) -> list[dict]:
        out, cursor = [], None
        while True:
            d = self.q(
                """query($login:String!,$aff:[RepositoryAffiliation],$cursor:String){
                  user(login:$login){ repositories(first:100, after:$cursor,
                      ownerAffiliations:$aff){
                    totalCount
                    nodes{ nameWithOwner isFork isPrivate stargazerCount
                           owner{ login }
                           defaultBranchRef{ target{ oid } } }
                    pageInfo{ hasNextPage endCursor } } } }""",
                login=self.login, aff=affiliations, cursor=cursor,
            )["user"]["repositories"]
            out += d["nodes"]
            if not d["pageInfo"]["hasNextPage"]:
                return out
            cursor = d["pageInfo"]["endCursor"]

    def my_commits(self, name_with_owner: str, author_id: str, cap: int) -> tuple[int, int, int]:
        """(commits, additions, deletions) authored by me on the default branch.

        Commits touching more than `cap` lines (datasets, lock files, generated
        or vendored code) still count as commits but not as lines of code.
        """
        owner, name = name_with_owner.split("/")
        commits = adds = dels = 0
        cursor = None
        page = 50
        while True:
            try:
                d = self.q(
                    """query($owner:String!,$name:String!,$id:ID!,$cursor:String,$n:Int!){
                      repository(owner:$owner,name:$name){ defaultBranchRef{ target{
                        ... on Commit{ history(first:$n, after:$cursor, author:{id:$id}){
                          nodes{ additions deletions }
                          pageInfo{ hasNextPage endCursor } } } } } } }""",
                    owner=owner, name=name, id=author_id, cursor=cursor, n=page,
                )
            except Timeout:
                if page <= 5:
                    raise SystemExit(f"GitHub kept timing out on {name_with_owner}; try again later.")
                page //= 2  # heavy commits: ask for fewer per page
                continue
            ref = d["repository"]["defaultBranchRef"]
            if not ref:
                return 0, 0, 0
            h = ref["target"]["history"]
            commits += len(h["nodes"])
            for n in h["nodes"]:
                if n["additions"] + n["deletions"] <= cap:
                    adds += n["additions"]
                    dels += n["deletions"]
            if not h["pageInfo"]["hasNextPage"]:
                return commits, adds, dels
            cursor = h["pageInfo"]["endCursor"]


def live_stats(login: str, cap: int) -> Stats:
    token = os.environ.get("GH_STATS_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if not token:
        raise SystemExit("Set GH_STATS_TOKEN (read-only token) to fetch live numbers.")
    gh = GitHub(token, login)
    user = gh.user()
    owned = gh.repos(["OWNER"])
    everything = gh.repos(["OWNER", "COLLABORATOR", "ORGANIZATION_MEMBER"])

    cache = json.loads(CACHE.read_text()) if CACHE.exists() else {}
    if cache.pop("_cap", None) != cap:
        cache = {}  # the cap changed: recount everything
    fresh, counted = {}, []
    for repo in everything:
        ref = repo["defaultBranchRef"]
        oid = ref["target"]["oid"] if ref else None
        key = hashlib.sha256(repo["nameWithOwner"].encode()).hexdigest()[:24]
        hit = cache.get(key)
        if hit and hit["oid"] == oid:
            entry = hit  # unchanged since last run: reuse
        else:
            c, a, d = gh.my_commits(repo["nameWithOwner"], user["id"], cap) if oid else (0, 0, 0)
            entry = {"oid": oid, "commits": c, "add": a, "del": d}
        counted.append(entry)
        # The cache is committed to a public repo: private repositories are
        # recounted every run instead of being written to it in any form.
        if not repo["isPrivate"]:
            fresh[key] = entry
    CACHE.parent.mkdir(exist_ok=True)
    CACHE.write_text(json.dumps({"_cap": cap, **fresh}, indent=1, sort_keys=True) + "\n")
    print(f"GitHub API calls: {gh.calls}")

    return Stats(
        created_at=dt.date.fromisoformat(user["createdAt"][:10]),
        repos=len(owned),
        contributed=len(everything),
        stars=sum(r["stargazerCount"] for r in owned if not r["isFork"]),
        commits=sum(v["commits"] for v in counted),
        followers=user["followers"]["totalCount"],
        loc_add=sum(v["add"] for v in counted),
        loc_del=sum(v["del"] for v in counted),
    )


def sample_stats(profile: dict) -> Stats:
    s = profile["stats"]
    return Stats(dt.date(2025, 4, 26), s["sample_repos"], s["sample_contributed"],
                 s["sample_stars"], s["sample_commits"], s["sample_followers"],
                 s["sample_loc_add"], s["sample_loc_del"])


# ------------------------------------------------------------ line model ----
# A line is a list of (text, css-class) segments; class None = plain text.
Seg = tuple[str, str | None]


def num(n: int) -> str:
    return f"{n:,}"


class LineTooLong(ValueError):
    pass


def dotted(keys: list[str], value: str, width: int, value_cls: str = "v",
           bullet: bool = True) -> list[Seg]:
    """'. Key.Sub: ........ value' padded with dots to exactly `width` chars."""
    segs: list[Seg] = [(". ", "d")] if bullet else []
    for i, k in enumerate(keys):
        if i:
            segs.append((".", None))
        segs.append((k, "k"))
    segs.append((":", None))
    used = sum(len(t) for t, _ in segs) + len(value)
    gap = width - used
    if width and gap < 1:
        raise LineTooLong(f"'{'.'.join(keys)}: {value}' needs {used + 1} chars, card fits {width}")
    if gap >= 3:
        segs.append((" " + "." * (gap - 2) + " ", "d"))
    else:
        segs.append((" " * max(gap, 1), None))
    segs.append((value, value_cls))
    return segs


def header(title: str, width: int, cls: str | None = None) -> list[Seg]:
    return [(title, cls), (" " + "—" * (width - len(title) - 1), "d")]


def fitted(keys: list[str], value: str, width: int, value_cls: str = "v") -> list[list[Seg]]:
    """dotted(), but when the value is too long, put it on right-aligned lines below the key."""
    try:
        return [dotted(keys, value, width, value_cls)]
    except LineTooLong:
        pass
    key = dotted(keys, "", 0)[:-2]
    out: list[list[Seg]] = [key]
    chunks, cur = [], ""
    for part in value.split(", "):
        trial = f"{cur}, {part}" if cur else part
        if len(trial) + 2 <= width:  # keep room for a trailing comma and the indent
            cur = trial
        else:
            chunks.append(cur)
            cur = part
    chunks.append(cur)
    for i, chunk in enumerate(chunks):
        text = chunk + ("," if i < len(chunks) - 1 else "")
        if len(text) > width:
            raise LineTooLong(f"'{text}' does not fit {width} chars")
        out.append([(" " * (width - len(text)), None), (text, value_cls)])
    return out


def stat_pair(left: list[Seg], right: list[Seg]) -> list[Seg]:
    return left + [(" | ", None)] + right


def build_lines(profile: dict, st: Stats, today: dt.date, narrow: bool = False) -> list[list[Seg]]:
    W = NARROW_CHARS if narrow else WIDTH_CHARS
    c, ct = profile["card"], profile["contact"]
    net = st.loc_add - st.loc_del
    left_w, right_w = 33, W - 33 - 3

    loc_head = dotted(["Lines of code"], "", 0)[:-2]  # '. Lines of code:'
    loc_split: list[Seg] = [(num(st.loc_add) + "++", "add"), (", ", None), (num(st.loc_del) + "--", "del")]
    loc_tail: list[Seg] = [(num(net), "v"), (" ( ", None), *loc_split, (" )", None)]
    loc_used = sum(len(t) for t, _ in loc_head + loc_tail)
    if loc_used + 3 <= W:
        loc_lines = [loc_head + [(" " + "." * max(W - loc_used - 2, 1) + " ", "d")] + loc_tail]
    else:  # phones: net total on the key line, the split right-aligned below it
        split = [("( ", None), *loc_split, (" )", None)]
        pad = W - sum(len(t) for t, _ in split)
        loc_lines = [dotted(["Lines of code"], num(net), W), [(" " * pad, None), *split]]

    def f(keys, value):
        return fitted(keys, value, W) if narrow else [dotted(keys, value, W)]

    hide = set(profile["stats"].get("hide", []))
    stats = stat_lines(st, hide, left_w, right_w, one_per_line=narrow, width=W)
    return [
        header(profile["identity"]["prompt"], W, "title"),
        *f(["OS"], c["os"]),
        *f(["Uptime"], uptime(st.created_at, today)),
        *f(["Host"], c["host"]),
        *f(["Kernel"], c["kernel"]),
        *f(["IDE"], c["ide"]),
        [],
        *f(["Languages", "Programming"], c["languages_programming"]),
        *f(["Languages", "Computer"], c["languages_computer"]),
        *f(["Languages", "Real"], c["languages_real"]),
        [],
        *f(["Hobbies", "Tech"], c["hobbies_tech"]),
        *f(["Hobbies", "Learning"], c["hobbies_learning"]),
        [],
        header("- Contact", W),
        *f(["Email"], ct["email"]),
        *f(["LinkedIn"], ct["linkedin"]),
        *f(["GitHub"], profile["identity"]["username"]),
        [],
        header("- GitHub Stats", W),
        *stats,
        *loc_lines,
    ]


def stat_lines(st: Stats, hide: set[str], left_w: int, right_w: int,
               one_per_line: bool = False, width: int = WIDTH_CHARS) -> list[list[Seg]]:
    """Repos / Stars / Commits / Followers, two per line (one on phones), minus hidden ones."""
    items = [
        ("repos", "Repos", f"{st.repos} {{Contributed: {st.contributed}}}"),
        ("stars", "Stars", num(st.stars)),
        ("commits", "Commits", num(st.commits)),
        ("followers", "Followers", num(st.followers)),
    ]
    items = [i for i in items if i[0] not in hide]
    if one_per_line:
        return [dotted([label], value, width) for _, label, value in items]
    lines = []
    for j in range(0, len(items), 2):
        left = dotted([items[j][1]], items[j][2], left_w)
        if j + 1 < len(items):
            right = dotted([items[j + 1][1]], items[j + 1][2], right_w, bullet=False)
            lines.append(stat_pair(left, right))
        else:
            lines.append(dotted([items[j][1]], items[j][2], width))
    return lines


# ------------------------------------------------------------- rendering ----
def render(profile: dict, st: Stats, ascii_art: list[str], theme: str, today: dt.date,
           narrow: bool = False) -> str:
    """Wide layout: portrait left, text right. Narrow (phones): stats first, portrait below."""
    t = THEMES[theme]
    lines = build_lines(profile, st, today, narrow=narrow)
    prompt = profile["identity"]["prompt"]
    cols = max(len(l) for l in ascii_art)

    if narrow:
        pad = NARROW_PAD
        text_w = NARROW_CHARS * TEXT_PX * CHAR_W
        ascii_px = min(ASCII_PX, text_w / (cols * CHAR_W))  # shrink the portrait to the text width
        ascii_line = ASCII_LINE * ascii_px / ASCII_PX
        ascii_w, ascii_h = cols * ascii_px * CHAR_W, len(ascii_art) * ascii_line
        width = round(text_w + pad * 2)
        text_x = pad
        text_y0 = pad + TEXT_PX
        ascii_x = pad + (text_w - ascii_w) / 2
        ascii_y0 = text_y0 + len(lines) * TEXT_LINE + 18 + ascii_px
        prompt_y = ascii_y0 - ascii_px + ascii_h + 18 + TEXT_PX
        height = round(prompt_y + pad)
    else:
        pad = PAD
        ascii_px = min(ASCII_PX, ASCII_BOX_W / (cols * CHAR_W))
        ascii_line = ASCII_LINE * ascii_px / ASCII_PX
        ascii_w, ascii_h = cols * ascii_px * CHAR_W, len(ascii_art) * ascii_line
        text_w = WIDTH_CHARS * TEXT_PX * CHAR_W
        text_h = (len(lines) + 2) * TEXT_LINE  # + blank + prompt with cursor
        ascii_x = pad
        text_x = pad + ascii_w + 28
        width = round(text_x + text_w + pad)
        height = round(max(ascii_h, text_h) + pad * 2)
        ascii_y0 = pad + (height - 2 * pad - ascii_h) / 2 + ascii_px
        text_y0 = pad + (height - 2 * pad - text_h) / 2 + TEXT_PX
        prompt_y = text_y0 + (len(lines) + 1) * TEXT_LINE

    used_chars = "".join(ascii_art) + "".join(t_ for l in lines for t_, _ in l) + prompt + ":~$ "
    css_font = font_face("CardMono", ROOT / "assets/fonts/JetBrainsMono-Regular.ttf", used_chars, features=("kern",))
    css_bold = font_face("CardMono", ROOT / "assets/fonts/JetBrainsMono-Bold.ttf", prompt, 700, features=("kern",))

    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" '
        f'aria-label="{escape(profile["identity"]["name"])}: profile card with GitHub stats">',
        "<style>",
        css_font,
        css_bold,
        f"text,tspan{{font-family:CardMono,Consolas,Menlo,monospace;white-space:pre;fill:{t['text']};"
        "font-variant-ligatures:none;font-feature-settings:'liga' 0,'calt' 0}",
        f".k{{fill:{t['key']}}}.v{{fill:{t['value']}}}.d{{fill:{t['dots']}}}",
        f".add{{fill:{t['add']}}}.del{{fill:{t['dele']}}}.title{{font-weight:700;fill:{t['key']}}}",
        f".ascii{{fill:{t['ascii']};font-size:{ASCII_PX}px}}.body{{font-size:{TEXT_PX}px}}",
        f".cur{{fill:{t['value']};animation:blink 1.1s steps(1) infinite}}",
        "@keyframes blink{50%{opacity:0}}",
        "@media (prefers-reduced-motion:reduce){.cur{animation:none}}",
        "</style>",
        f'<rect x=".5" y=".5" width="{width - 1}" height="{height - 1}" rx="12" '
        f'fill="{t["bg"]}" stroke="{t["border"]}"/>',
        f'<text class="ascii" x="{ascii_x:.1f}" y="{ascii_y0:.1f}" style="font-size:{ascii_px:.2f}px">',
    ]
    for i, line in enumerate(ascii_art):
        out.append(f'<tspan x="{ascii_x:.1f}" y="{ascii_y0 + i * ascii_line:.1f}">{escape(line)}</tspan>')
    out.append("</text>")

    out.append(f'<text class="body" x="{text_x:.1f}" y="{text_y0:.1f}">')
    for i, line in enumerate(lines):
        y = text_y0 + i * TEXT_LINE
        spans = "".join(
            f'<tspan class="{cls}">{escape(txt)}</tspan>' if cls else escape(txt) for txt, cls in line
        )
        out.append(f'<tspan x="{text_x:.1f}" y="{y:.1f}">{spans}</tspan>')
    out.append(
        f'<tspan x="{text_x:.1f}" y="{prompt_y:.1f}"><tspan class="k">{escape(prompt)}</tspan>'
        f':~$ <tspan class="cur">█</tspan></tspan>'
    )
    out.append("</text>")
    out.append("</svg>")
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", action="store_true", help="use sample numbers (previews)")
    ap.add_argument("--ascii", type=Path, default=ROOT / "assets" / "ascii.txt")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "assets")
    ap.add_argument("--today", type=dt.date.fromisoformat, default=None)
    args = ap.parse_args()

    profile = tomllib.loads((ROOT / "profile.toml").read_text(encoding="utf-8"))
    today = args.today or dt.datetime.now(dt.timezone.utc).date()
    if args.sample:
        st = sample_stats(profile)
    else:
        st = live_stats(profile["identity"]["username"], profile["stats"].get("loc_commit_cap", 5000))
    art = args.ascii.read_text(encoding="utf-8").rstrip("\n").split("\n")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        for narrow, suffix in ((False, ""), (True, "-narrow")):
            svg = render(profile, st, art, theme, today, narrow=narrow)
            (args.out_dir / f"card-{theme}{suffix}.svg").write_text(svg, encoding="utf-8")
    print(f"card written ({'sample' if args.sample else 'live'}): {st}")


if __name__ == "__main__":
    main()

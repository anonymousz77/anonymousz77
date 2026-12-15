"""Build the static images: banners, project cards, social icons, wave GIF.

These change rarely, so this runs by hand (not in the daily Action):
    python scripts/build_assets.py

Outputs (assets/):
    banner-{dark,light}[-narrow].svg   the header banner (-narrow is for phones)
    project-<slug>-{dark,light}[-narrow].svg   featured project cards
    icons/linkedin.svg, icons/email.svg
    wave.gif                          (needs private/waving_hand.png, see NOTICE.md)
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from xml.sax.saxutils import escape

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from svgfont import font_face  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
SANS = ASSETS / "fonts" / "bricolage-grotesque-latin.woff2"
MONO = ASSETS / "fonts" / "JetBrainsMono-Regular.ttf"
MONO_BOLD = ASSETS / "fonts" / "JetBrainsMono-Bold.ttf"

THEMES = {
    "dark": dict(panel="#161b22", border="#30363d", ink="#e6edf3", muted="#8b949e",
                 key="#ffa657", value="#a5d6ff", green="#3fb950", grid="#21262d",
                 chip="#21262d", chip_border="#30363d"),
    "light": dict(panel="#f6f8fa", border="#d0d7de", ink="#1f2328", muted="#59636e",
                  key="#953800", value="#0a3069", green="#1a7f37", grid="#eaeef2",
                  chip="#ffffff", chip_border="#d0d7de"),
}

NAME = "Lakshya Jain"


# ------------------------------------------------------------ measuring ----
@lru_cache(maxsize=None)
def _sans(weight: int) -> TTFont:
    return instancer.instantiateVariableFont(TTFont(SANS), {"wght": weight})


def sans_width(text: str, size: float, weight: int) -> float:
    f = _sans(weight)
    cmap, hmtx = f.getBestCmap(), f["hmtx"]
    upm = f["head"].unitsPerEm
    return sum(hmtx[cmap.get(ord(ch), cmap[32])][0] for ch in text) * size / upm


def wrap(text: str, width: float, size: float, weight: int) -> list[str]:
    lines, cur = [], ""
    for word in text.split():
        trial = f"{cur} {word}".strip()
        if sans_width(trial, size, weight) <= width:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    return lines + [cur]


def fonts_css(sans: dict[int, str], mono: str = "", mono_bold: str = "") -> str:
    rules = [font_face("Sans", SANS, txt, w) for w, txt in sans.items() if txt]
    if mono:
        rules.append(font_face("Mono", MONO, mono, features=("kern",)))
    if mono_bold:
        rules.append(font_face("Mono", MONO_BOLD, mono_bold, 700, features=("kern",)))
    return "".join(rules)


def frame(w: int, h: int, t: dict, label: str, css: str, body: list[str]) -> str:
    return "\n".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" '
        f'role="img" aria-label="{escape(label)}">',
        f"<style>{css}.s{{font-family:Sans,'Segoe UI',Helvetica,Arial,sans-serif}}"
        f".m{{font-family:Mono,Consolas,Menlo,monospace;white-space:pre;font-variant-ligatures:none}}</style>",
        f'<rect x=".5" y=".5" width="{w - 1}" height="{h - 1}" rx="12" fill="{t["panel"]}" stroke="{t["border"]}"/>',
        *body,
        "</svg>\n",
    ])


# --------------------------------------------------------------- banners ----
TAGLINE = "Developer tools  ·  Machine learning  ·  India"

# Real latest commits and the real aegis release tag (2026-12-15).
GIT_LOG = [
    ("75dc5d4", "aegis", "tag: v1.0.3", "secret scanning that never leaves your machine"),
    ("1010b04", "skry", "", "scores AI coding-agent sessions from 0 to 100"),
    ("89506e2", "ope-audit", "", "which off-policy estimator should you trust?"),
    ("08859c6", "RL_Lab", "", "reinforcement-learning experiments"),
]


def banner_left(t: dict) -> list[str]:
    return [
        f'<text class="s" x="64" y="150" font-size="92" font-weight="800" fill="{t["ink"]}" '
        f'letter-spacing="-2">{NAME}</text>',
        f'<text class="s" x="68" y="204" font-size="26" font-weight="400" fill="{t["muted"]}">'
        f"{escape(TAGLINE)}</text>",
    ]


def git_graph(t: dict, gx: float, top: float, step: float, sha_px: float, msg_px: float,
              msg_dy: float, text_dx: float) -> tuple[list[str], str]:
    """The four real commits as a git graph. Returns SVG parts and the mono text used."""
    body = []
    lanes = [gx, gx, gx + 24, gx]
    colors = [t["key"], t["value"], t["green"], t["value"]]
    last = top + step * 3
    body.append(f'<path d="M{gx} {top - 26} V{last + 34}" stroke="{t["border"]}" stroke-width="3" fill="none"/>')
    y1, y2, y3 = top + step, top + step * 2, last
    body.append(f'<path d="M{gx} {y1 + 9} C{gx} {y1 + 30} {gx + 24} {y1 + 24} {gx + 24} {y2 - 8} '
                f'M{gx + 24} {y2 + 8} C{gx + 24} {y2 + 28} {gx} {y2 + 24} {gx} {y3 - 9}" '
                f'stroke="{t["green"]}" stroke-width="3" fill="none" opacity=".8"/>')
    mono_text = ""
    for i, (sha, repo, tag, msg) in enumerate(GIT_LOG):
        y = top + i * step
        body.append(f'<circle cx="{lanes[i]}" cy="{y}" r="7.5" fill="{t["panel"]}" stroke="{colors[i]}" stroke-width="3"/>')
        parts = [f'<tspan fill="{t["key"]}">{sha}</tspan> ']
        if tag:
            parts.append(f'<tspan fill="{t["green"]}">({escape(tag)})</tspan> ')
        parts.append(f'<tspan fill="{t["ink"]}" font-weight="700">{escape(repo)}</tspan>')
        tx = gx + text_dx
        body.append(f'<text class="m" x="{tx}" y="{y + sha_px * 0.32:.1f}" font-size="{sha_px}">{"".join(parts)}</text>')
        body.append(f'<text class="s" x="{tx}" y="{y + msg_dy}" font-size="{msg_px}" fill="{t["muted"]}">{escape(msg)}</text>')
        mono_text += f"{sha} ({tag}) {repo}"
    return body, mono_text


def command(t: dict, cmd: str, x: float, y: float, px: float) -> str:
    return (f'<text class="m" x="{x}" y="{y}" font-size="{px}" fill="{t["muted"]}">'
            f'<tspan fill="{t["key"]}">$</tspan>{escape(cmd[1:])}</text>')


CMD_A = "$ git log --graph --oneline"
MSGS = "".join(m for *_, m in GIT_LOG)
REPOS = "".join(r for _, r, _, _ in GIT_LOG)


def banner_a(theme: str) -> str:
    """The banner: the name, and a git log of real projects drawn as a graph."""
    t = THEMES[theme]
    w, h = 1280, 320
    body = banner_left(t) + [command(t, CMD_A, 68, 262, 20)]
    graph, mono_text = git_graph(t, gx=742, top=66, step=58, sha_px=19, msg_px=17, msg_dy=30, text_dx=52)
    css = fonts_css({800: NAME, 400: TAGLINE + MSGS}, mono=mono_text + CMD_A, mono_bold=REPOS)
    return frame(w, h, t, f"{NAME}: developer tools and machine learning", css, body + graph)


NARROW_W = 640  # phones: about 345 CSS px wide, so ~0.54x


def narrow_head(t: dict, cmd: str) -> list[str]:
    return [
        f'<text class="s" x="40" y="104" font-size="76" font-weight="800" fill="{t["ink"]}" '
        f'letter-spacing="-1.5">{NAME}</text>',
        f'<text class="s" x="42" y="152" font-size="25" font-weight="400" fill="{t["muted"]}">{escape(TAGLINE)}</text>',
        command(t, cmd, 42, 200, 21),
    ]


def banner_a_narrow(theme: str) -> str:
    t = THEMES[theme]
    graph, mono_text = git_graph(t, gx=56, top=278, step=74, sha_px=24, msg_px=22, msg_dy=34, text_dx=42)
    for *_, msg in GIT_LOG:
        assert 98 + sans_width(msg, 22, 400) <= NARROW_W - 24, msg
    h = 278 + 74 * 3 + 34 + 46
    css = fonts_css({800: NAME, 400: TAGLINE + MSGS}, mono=mono_text + CMD_A, mono_bold=REPOS)
    return frame(NARROW_W, h, t, f"{NAME}: developer tools and machine learning", css,
                 narrow_head(t, CMD_A) + graph)


# -------------------------------------------------------------- projects ----
# Chips and asides: data (versions, package names) in mono, plain words in sans.
# `site` is the address the card shows; the README makes the whole card link there.
PROJECTS = [
    dict(slug="aegis", name="aegis", aside=("v1.0.3", True),
         site="aegis-secretscan.vercel.app",
         pitch="Finds leaked credentials with vendor rules and a small on-device model, "
               "and searches code by meaning. Nothing leaves your machine.",
         chips=[("VS Code extension", False), ("CLI", False), ("GitHub Action", False), ("TypeScript", False)]),
    dict(slug="skry", name="Skry", aside=("formerly AgentLens", False),
         site="agent-lens-one.vercel.app",
         pitch="Scores AI coding-agent sessions from 0 to 100: snapshots the repo, runs your own "
               "tests, type-checker and linter, and bisects to the commit behind a regression.",
         chips=[("CLI", False), ("Local dashboard", False), ("npm: skry", True), ("TypeScript", False)]),
    dict(slug="ope-audit", name="Off-policy evaluation audit", aside=("research", False),
         site=None, meta="Data: Open Bandit Dataset",
         pitch="Hides a policy value that is actually known, then measures which estimator "
               "(IPS, DM, DR, SNIPS, Switch-DR) recovers it from logs, with bootstrap 95% intervals.",
         chips=[("Python", False), ("Bandits", False), ("Causal inference", False), ("obp", True)]),
]


def project_card(p: dict, theme: str, narrow: bool = False) -> str:
    """Wide card (880) for desktop, narrow card (440) swapped in on phones."""
    t = THEMES[theme]
    w, pad = (440, 22) if narrow else (880, 28)
    name_px, body_px, lh = (25, 18, 26) if narrow else (27, 17, 25)
    chip_px, meta_px = (15, 15) if narrow else (13, 14)
    lines = wrap(p["pitch"], w - 2 * pad, body_px, 400)
    aside, aside_mono = p["aside"]
    sans400, mono = p["pitch"], ""
    if aside_mono:
        mono += aside
    else:
        sans400 += aside
    body = [
        f'<text class="s" x="{pad}" y="46" font-size="{name_px}" font-weight="700" fill="{t["ink"]}">{escape(p["name"])}'
        f'<tspan class="{"m" if aside_mono else "s"}" font-size="{meta_px}" font-weight="400" fill="{t["muted"]}" '
        f'dx="12">{escape(aside)}</tspan></text>',
    ]
    # the card's address: a site in mono and link colour, or plain words in muted sans
    if p["site"]:
        label, cls, fill = p["site"], "m", t["key"]
        mono += label
    else:
        label, cls, fill = p["meta"], "s", t["muted"]
        sans400 += label
    if narrow:
        body.append(f'<text class="{cls}" x="{pad}" y="76" font-size="{meta_px}" fill="{fill}">{escape(label)}</text>')
        text_top = 112
    else:
        body.append(f'<text class="{cls}" x="{w - pad}" y="46" font-size="{meta_px}" fill="{fill}" '
                    f'text-anchor="end">{escape(label)}</text>')
        text_top = 84
    for i, line in enumerate(lines):
        body.append(f'<text class="s" x="{pad}" y="{text_top + i * lh}" font-size="{body_px}" fill="{t["ink"]}" opacity=".88">{escape(line)}</text>')
    # chips, wrapping onto new rows when the card is narrow
    chip_h = chip_px + 12
    x, cy = pad, text_top + (len(lines) - 1) * lh + 22
    for chip, is_mono in p["chips"]:
        tw = len(chip) * chip_px * 0.6 if is_mono else sans_width(chip, chip_px, 400)
        cw = tw + 24
        if x + cw > w - pad:
            x, cy = pad, cy + chip_h + 8
        body.append(f'<rect x="{x}" y="{cy}" width="{cw:.0f}" height="{chip_h}" rx="{chip_h / 2}" '
                    f'fill="{t["chip"]}" stroke="{t["chip_border"]}"/>')
        body.append(f'<text class="{"m" if is_mono else "s"}" x="{x + 12}" y="{cy + chip_h / 2 + chip_px * 0.35:.1f}" '
                    f'font-size="{chip_px}" fill="{t["value"]}">{escape(chip)}</text>')
        if is_mono:
            mono += chip
        else:
            sans400 += chip
        x += cw + 8
    h = cy + chip_h + 22
    css = fonts_css({700: p["name"], 400: sans400}, mono=mono)
    return frame(w, h, t, f'{p["name"]}: {p["pitch"]}', css, body)


# ----------------------------------------------------------------- icons ----
LINKEDIN = """<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20" role="img" aria-label="LinkedIn">
<rect width="20" height="20" rx="4" fill="#0A66C2"/>
<circle cx="5.6" cy="5.4" r="1.6" fill="#fff"/><rect x="4.25" y="7.9" width="2.7" height="7.6" fill="#fff"/>
<path d="M8.9 7.9h2.6v1.1c.45-.75 1.35-1.3 2.7-1.3 2.05 0 2.95 1.25 2.95 3.5v4.3h-2.7v-3.9c0-1.05-.4-1.65-1.3-1.65-1 0-1.55.7-1.55 1.85v3.7H8.9z" fill="#fff"/>
</svg>
"""

EMAIL = """<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20" role="img" aria-label="Email">
<rect width="20" height="20" rx="4" fill="#fb8f44"/>
<rect x="4" y="5.75" width="12" height="8.5" rx="1.4" fill="none" stroke="#161b22" stroke-width="1.6"/>
<path d="M4.6 6.6 10 10.6l5.4-4" fill="none" stroke="#161b22" stroke-width="1.6" stroke-linejoin="round"/>
</svg>
"""


# ------------------------------------------------------------------ wave ----
def wave_gif() -> None:
    src = ROOT / "private" / "waving_hand.png"
    if not src.exists():
        print("skip wave.gif: put the Fluent Emoji waving hand PNG at private/waving_hand.png")
        return
    hand = Image.open(src).convert("RGBA").resize((120, 120), Image.LANCZOS)
    angles = [0, 14, -6, 14, -6, 10, 0] + [0] * 14  # wave, then rest
    frames = []
    for a in angles:
        canvas = Image.new("RGBA", (128, 128), (0, 0, 0, 0))
        canvas.paste(hand, (4, 4), hand)
        # pivot near the wrist (bottom right)
        canvas = canvas.rotate(a, resample=Image.BICUBIC, center=(96, 112))
        small = canvas.resize((60, 60), Image.LANCZOS)
        alpha = small.getchannel("A").point(lambda v: 255 if v > 110 else 0)
        rgb = small.convert("RGB").quantize(colors=255, method=Image.Quantize.MEDIANCUT)
        rgb.paste(255, mask=Image.eval(alpha, lambda v: 255 - v))
        frames.append(rgb)
    frames[0].save(ASSETS / "wave.gif", save_all=True, append_images=frames[1:], duration=70,
                   loop=0, transparency=255, disposal=2, optimize=False)


def main() -> None:
    (ASSETS / "icons").mkdir(parents=True, exist_ok=True)
    for theme in THEMES:
        (ASSETS / f"banner-{theme}.svg").write_text(banner_a(theme), encoding="utf-8")
        (ASSETS / f"banner-{theme}-narrow.svg").write_text(banner_a_narrow(theme), encoding="utf-8")
        for p in PROJECTS:
            (ASSETS / f"project-{p['slug']}-{theme}.svg").write_text(project_card(p, theme), encoding="utf-8")
            (ASSETS / f"project-{p['slug']}-{theme}-narrow.svg").write_text(
                project_card(p, theme, narrow=True), encoding="utf-8")
    (ASSETS / "icons" / "linkedin.svg").write_text(LINKEDIN, encoding="utf-8")
    (ASSETS / "icons" / "email.svg").write_text(EMAIL, encoding="utf-8")
    wave_gif()
    print("assets built")


if __name__ == "__main__":
    main()

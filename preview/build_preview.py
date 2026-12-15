"""Build a realistic mock of the GitHub profile page and screenshot it.

Renders README.md locally (nothing is sent anywhere) inside a page that
imitates github.com's profile layout, then writes PNGs to the output folder.

Usage:
    python preview/build_preview.py <out_dir>
"""

from __future__ import annotations

import asyncio
import html
import json
import re
import shutil
import sys
from pathlib import Path

import markdown
from PIL import Image
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
PREVIEW = ROOT / "preview"

LANG_DOT = {"TypeScript": "#3178c6", "Python": "#3572A5", "Java": "#b07219", "Jupyter Notebook": "#DA5B0B"}

PAGE = """<!doctype html>
<html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>anonymousz77 (Lakshya Jain) · GitHub (preview)</title>
<base href="{base}">
<link rel="stylesheet" href="preview/github-markdown.css">
<style>
:root {{ color-scheme: light dark; }}
html, body {{ overflow-x:hidden; }} body {{ margin:0; font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI","Noto Sans",Helvetica,Arial,sans-serif;
  background:var(--bg); color:var(--fg); }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#0d1117; --fg:#f0f6fc; --muted:#9198a1; --border:#3d444d;
  --hdr:#010409; --chip:#212830; --btn:#212830; --sel:#f78166; --link:#4493f8; }} }}
@media (prefers-color-scheme: light) {{ :root {{ --bg:#ffffff; --fg:#1f2328; --muted:#59636e; --border:#d1d9e0;
  --hdr:#f6f8fa; --chip:#f6f8fa; --btn:#f6f8fa; --sel:#fd8c73; --link:#0969da; }} }}
.top {{ background:var(--hdr); border-bottom:1px solid var(--border); padding:16px 32px 0; }}
.top .row {{ display:flex; align-items:center; gap:12px; font-weight:600; }}
.logo {{ width:32px; height:32px; }}
.tabs {{ display:flex; gap:8px; margin-top:12px; overflow-x:auto; white-space:nowrap; }}
.tab {{ padding:8px 10px; color:var(--fg); border-bottom:2px solid transparent; display:flex; gap:6px; align-items:center; }}
.tab.on {{ border-bottom-color:var(--sel); font-weight:600; }}
.count {{ background:var(--chip); border-radius:2em; padding:0 7px; font-size:12px; }}
.wrap {{ max-width:1280px; margin:0 auto; padding:24px 32px; display:flex; gap:24px; }}
.side {{ width:296px; flex:none; }}
.avatar {{ width:296px; height:296px; border-radius:50%; border:1px solid var(--border); object-fit:cover; display:block; }}
.side h1 {{ margin:16px 0 0; font-size:24px; line-height:1.25; font-weight:600; }}
.side .login {{ font-size:20px; color:var(--muted); font-weight:300; }}
.side .bio {{ margin:16px 0; font-size:16px; }}
.btn {{ display:block; text-align:center; background:var(--btn); border:1px solid var(--border); border-radius:6px;
  padding:5px 16px; font-weight:500; margin:16px 0; }}
.side .meta {{ color:var(--muted); }} .side .meta div {{ margin:4px 0; }}
.main {{ flex:1; min-width:0; }}
.readme {{ border:1px solid var(--border); border-radius:6px; padding:24px; }}
.readme .fname {{ font-size:12px; color:var(--muted); font-family:ui-monospace,Consolas,monospace; margin-bottom:8px; }}
.markdown-body {{ background:transparent !important; }}
.pinned h2 {{ font-size:16px; font-weight:400; margin:24px 0 8px; }}
.grid {{ display:grid; grid-template-columns:1fr 1fr; gap:16px; }}
.pin {{ border:1px solid var(--border); border-radius:6px; padding:16px; }}
.pin b {{ color:var(--link); }}
.pin p {{ color:var(--muted); font-size:12px; margin:8px 0; min-height:18px; }}
.pin .lang {{ font-size:12px; color:var(--muted); }}
.dot {{ display:inline-block; width:12px; height:12px; border-radius:50%; vertical-align:-1px; margin-right:4px; }}
.nodesc {{ font-style:italic; opacity:.7; }}
@media (max-width: 767px) {{
  .wrap {{ flex-direction:column; padding:16px; }}
  .side {{ width:auto; display:grid; grid-template-columns:88px 1fr; column-gap:16px; align-items:center; }}
  .avatar {{ width:88px; height:88px; grid-row:span 2; }}
  .side h1 {{ margin:0; font-size:20px; }} .side .login {{ font-size:16px; }}
  .side .bio, .side .btn, .side .meta {{ grid-column:1 / -1; }}
  .readme {{ padding:16px; }} .grid {{ grid-template-columns:1fr; }} .top {{ padding:12px 16px 0; }}
}}
</style></head>
<body>
<div class="top">
  <div class="row"><svg class="logo" viewBox="0 0 16 16" fill="currentColor"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.013 8.013 0 0016 8c0-4.42-3.58-8-8-8z"/></svg>anonymousz77</div>
  <div class="tabs"><div class="tab on">Overview</div><div class="tab">Repositories <span class="count">15</span></div>
  <div class="tab">Projects</div><div class="tab">Packages</div><div class="tab">Stars</div></div>
</div>
<div class="wrap">
  <aside class="side">
    <img class="avatar" src="preview/out/avatar.png" alt="">
    <h1>Lakshya Jain</h1><div class="login">anonymousz77</div>
    <div class="bio">Developer tools &amp; machine learning</div>
    <div class="btn">Follow</div>
    <div class="meta"><div>1 follower · 0 following</div><div>India</div>
      <div>lakshyaj143@gmail.com</div><div>in/lakshyajain07</div></div>
  </aside>
  <main class="main">
    <div class="readme" id="readme"><div class="fname">anonymousz77 / README.md</div>
      <article class="markdown-body">{readme}</article></div>
    <div class="pinned"><h2>Pinned</h2><div class="grid">{pins}</div></div>
  </main>
</div>
</body></html>
"""


def render_readme(banner: str) -> str:
    md = (ROOT / "README.md").read_text(encoding="utf-8")
    body = markdown.markdown(md, extensions=["extra"])
    return re.sub(r'(src|srcset)="assets/', r'\1="assets/', body)


def pins() -> str:
    data = json.loads((PREVIEW / "pinned.json").read_text())["data"]["user"]["pinnedItems"]["nodes"]
    out = []
    for r in data:
        desc = (r.get("description") or "").strip()
        lang = r.get("primaryLanguage") or {}
        out.append(
            f'<div class="pin"><b>{html.escape(r["name"])}</b>'
            f'<p class="{"" if desc else "nodesc"}">{html.escape(desc) if desc else "No description"}</p>'
            f'<div class="lang"><span class="dot" style="background:{lang.get("color", "#888")}"></span>'
            f'{html.escape(lang.get("name", ""))}</div></div>'
        )
    return "".join(out)


def make_avatar(out: Path) -> None:
    """The GitHub avatar the user chose (kept in private/, uploaded by hand)."""
    Image.open(ROOT / "private" / "avatar-cat.png").resize((460, 460), Image.LANCZOS).save(out / "avatar.png")


SECTION_JS = """
(h) => {
  const heads = [...document.querySelectorAll('.markdown-body h1, .markdown-body h2')];
  const i = heads.findIndex(e => e.textContent.includes(h));
  const start = heads[i].getBoundingClientRect().top + scrollY - 12;
  const next = heads[i + 1];
  const article = document.querySelector('.markdown-body').getBoundingClientRect();
  const end = next ? next.getBoundingClientRect().top + scrollY - 8 : article.bottom + scrollY + 8;
  return {x: article.left - 12, y: start, width: article.width + 24, height: end - start};
}
"""


WAIT_IMAGES_JS = """
async () => {
  const imgs = [...document.images];
  await Promise.all(imgs.map(i => i.complete ? Promise.resolve() : new Promise(r => { i.onload = i.onerror = r; })));
  await Promise.all(imgs.map(i => i.decode().catch(() => {})));
  return imgs.filter(i => !i.naturalWidth).map(i => i.currentSrc || i.src);
}
"""


async def load(page, url: str) -> None:
    await page.goto(url)
    await page.wait_for_load_state("networkidle")
    broken = await page.evaluate(WAIT_IMAGES_JS)
    if broken:
        raise RuntimeError(f"images failed to load: {broken}")
    await page.wait_for_timeout(300)


async def shoot(out: Path, banner: str) -> None:
    page_html = PAGE.format(base=ROOT.as_uri() + "/", readme=render_readme(banner), pins=pins())
    html_path = PREVIEW / "out" / f"profile-{banner}.html"
    html_path.write_text(page_html, encoding="utf-8")
    tag = "" if banner == "a" else "-banner-b"
    async with async_playwright() as p:
        browser = await p.chromium.launch()
        for scheme in ("dark", "light"):
            ctx = await browser.new_context(viewport={"width": 1280, "height": 900},
                                            device_scale_factor=2, color_scheme=scheme)
            page = await ctx.new_page()
            await load(page, html_path.as_uri())
            suffix = "" if scheme == "dark" else "-light"
            if banner == "a" or scheme == "dark":
                await page.screenshot(path=str(out / f"full-page{tag}{suffix}.png"), full_page=True)
            if banner == "a":
                if scheme == "dark":
                    crops = {"header": "Hi, I", "tech-badges": "Technologies", "featured-projects": "Featured",
                             "stats-card-dark": "GitHub Stats"}
                else:
                    crops = {"stats-card-light": "GitHub Stats", "header-light": "Hi, I"}
                for name, heading in crops.items():
                    box = await page.evaluate(SECTION_JS, heading)
                    if name.startswith("header"):  # include the banner above the heading
                        top = await page.evaluate("document.querySelector('.markdown-body').getBoundingClientRect().top + scrollY - 12")
                        box["height"] += box["y"] - top
                        box["y"] = top
                    await page.screenshot(path=str(out / f"{name}.png"), clip=box, full_page=True)
            # banner close-up: the <img> itself (a <picture> is inline, so its own box is only a line tall)
            img = page.locator(".markdown-body picture img").first
            await img.screenshot(path=str(out / f"banner{suffix}.png"))
            await ctx.close()
        ctx = await browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=3,
                                        color_scheme="dark", is_mobile=True, has_touch=True)
        page = await ctx.new_page()
        await load(page, html_path.as_uri())
        await page.screenshot(path=str(out / f"full-page-mobile{tag}.png"), full_page=True)
        await ctx.close()
        await browser.close()


async def main(out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (PREVIEW / "out").mkdir(exist_ok=True)
    make_avatar(PREVIEW / "out")
    await shoot(out, "a")
    shutil.copy(PREVIEW / "out" / "profile-a.html", out / "preview.html")


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))

"""Turn the enhanced portrait into ASCII art for the terminal card.

Runs once, locally. Reads a cut-out image from private/ (never committed;
--src picks it) and writes assets/ascii.txt (committed, text only).

Dense glyphs mark dark pixels, so the portrait reads naturally on the light
card and as a bright "negative" on the dark card, the classic neofetch look.

Usage:
    python scripts/make_ascii.py [--src private/x.png] [--style clean|detailed] [--cols 72] [--rows 40]
                                 [--out assets/ascii.txt] [--preview out_dir]
"""

from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "private" / "photo-enhanced.png"  # default; --src picks another cut-out

RAMPS = {
    # sparse -> dense
    "clean": " .:-=+*#%@",
    "detailed": " .'`,:;!|il1tfjrxnuvczXYUJCLQ0OZmwqpdbkhao*#MW&8%B@",
}

FONT_PX = 12  # the portrait's font size on the card
CELL_W, CELL_H = 0.6 * FONT_PX, 1.25 * FONT_PX  # JetBrains Mono: 0.6em advance, 1.25 line


def load(src: Path, cols: int, rows: int, bottom_trim: float) -> tuple[np.ndarray, np.ndarray]:
    img = np.array(Image.open(src).convert("RGBA"))
    img = img[: int(img.shape[0] * (1 - bottom_trim))]  # less jacket, more face
    H, W = img.shape[:2]
    want = (cols * CELL_W) / (rows * CELL_H)
    if W / H > want:
        new_w = int(H * want)
        x0 = (W - new_w) // 2
        img = img[:, x0 : x0 + new_w]
    else:
        img = img[: int(W / want)]
    rgb, alpha = img[..., :3], img[..., 3]

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    gray = cv2.createCLAHE(clipLimit=1.6, tileGridSize=(4, 4)).apply(gray)
    gray = cv2.GaussianBlur(gray, (0, 0), 2)

    size = (cols, rows)
    g = cv2.resize(gray, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    a = cv2.resize(alpha, size, interpolation=cv2.INTER_AREA).astype(np.float32) / 255
    return g, a


def to_ascii(lum: np.ndarray, alpha: np.ndarray, ramp: str) -> list[str]:
    fg = alpha > 0.4
    tone = 1 - lum  # dark pixel -> dense glyph
    lo, hi = np.percentile(tone[fg], [3, 97])
    tone = np.clip((tone - lo) / (hi - lo + 1e-6), 0, 1)
    floor = 1  # every foreground cell shows at least a faint glyph
    idx = (floor + tone * (len(ramp) - 1 - floor)).round().astype(int)
    lines = []
    for r in range(tone.shape[0]):
        row = "".join(ramp[idx[r, c]] if fg[r, c] else " " for c in range(tone.shape[1]))
        lines.append(row.rstrip())
    return lines


def preview(lines: list[str], dark_card: bool, path: Path) -> None:
    font = ImageFont.truetype(str(ROOT / "assets/fonts/JetBrainsMono-Regular.ttf"), FONT_PX)
    w = int(max(len(l) for l in lines) * CELL_W) + 30
    h = int(len(lines) * CELL_H) + 30
    bg, fg = ((22, 27, 34), (201, 209, 217)) if dark_card else ((246, 248, 250), (36, 41, 47))
    im = Image.new("RGB", (w, h), bg)
    d = ImageDraw.Draw(im)
    for i, line in enumerate(lines):
        d.text((15, 15 + i * CELL_H), line, font=font, fill=fg)
    im.save(path)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", type=Path, default=SRC, help="RGBA image; transparent pixels stay blank")
    ap.add_argument("--style", choices=RAMPS, default="clean")
    ap.add_argument("--cols", type=int, default=72)
    ap.add_argument("--rows", type=int, default=40)
    ap.add_argument("--bottom-trim", type=float, default=0.12)
    ap.add_argument("--out", type=Path, default=ROOT / "assets" / "ascii.txt")
    ap.add_argument("--preview", type=Path)
    args = ap.parse_args()

    lum, alpha = load(args.src, args.cols, args.rows, args.bottom_trim)
    lines = to_ascii(lum, alpha, RAMPS[args.style])
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.preview:
        args.preview.mkdir(parents=True, exist_ok=True)
        for mode, dark in (("dark", True), ("light", False)):
            preview(lines, dark, args.preview / f"ascii-{args.style}-{mode}.png")
    print(f"wrote {args.out.name}: {args.rows} rows x {args.cols} cols ({args.style})")


if __name__ == "__main__":
    main()

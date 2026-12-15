"""Embed a font inside an SVG.

GitHub shows README SVGs as plain images, which cannot load outside fonts.
So each SVG carries its own tiny font: only the characters it actually uses,
compressed as WOFF2 and inlined as a base64 data URI.
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

ROOT = Path(__file__).resolve().parent.parent
FONTS = ROOT / "assets" / "fonts"


def font_face(family: str, font_path: Path, text: str, weight: int | None = None,
              features: tuple[str, ...] = ("kern", "liga", "calt")) -> str:
    """Return an @font-face rule embedding `font_path` subset to `text`.

    `weight` pins a variable font to one weight before subsetting.
    `features` keeps those OpenType features; pass ("kern",) for monospace
    text so "==" or "--" never merge into ligatures.
    """
    font = TTFont(font_path)
    if weight is not None and "fvar" in font:
        font = instancer.instantiateVariableFont(font, {"wght": weight})

    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = list(features)
    options.name_IDs = []
    options.notdef_outline = True
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=text + " ")
    subsetter.subset(font)

    buf = io.BytesIO()
    font.flavor = "woff2"
    font.save(buf)
    data = base64.b64encode(buf.getvalue()).decode("ascii")
    w = weight or 400
    return (
        f"@font-face{{font-family:'{family}';font-weight:{w};"
        f"src:url(data:font/woff2;base64,{data}) format('woff2');}}"
    )

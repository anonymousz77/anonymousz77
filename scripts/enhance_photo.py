"""Clean up a portrait photo before it becomes ASCII art.

Runs locally only. The photo and its outputs stay in private/ (git-ignored).

Steps: remove background -> crop head and shoulders -> fix white balance ->
lift shadows -> local contrast (CLAHE) -> gentle skin smoothing -> sharpen.
Nothing here changes facial features; it is ordinary photo retouching.

Usage:
    python scripts/enhance_photo.py private/photo-original.png private/
"""

from __future__ import annotations

import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
from rembg import new_session, remove


def remove_background(img: Image.Image) -> Image.Image:
    # BiRefNet portrait model: clean hair edges without alpha matting.
    return remove(img, session=new_session("birefnet-portrait"))


def find_face(bgr: np.ndarray) -> tuple[int, int, int, int]:
    cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    faces = cascade.detectMultiScale(gray, scaleFactor=1.1, minNeighbors=6, minSize=(150, 150))
    if len(faces) == 0:
        raise SystemExit("No face found in the photo.")
    return max(faces, key=lambda f: f[2] * f[3])


def crop_portrait(rgba: np.ndarray, face: tuple[int, int, int, int]) -> np.ndarray:
    """Head-and-shoulders crop: from just above the hair to below the chin."""
    x, y, w, h = face
    H, W = rgba.shape[:2]
    rows = np.where(rgba[..., 3].max(axis=1) > 64)[0]
    top = max(0, int(rows[0] - 0.04 * h)) if len(rows) else max(0, y - h)
    bottom = min(H, int(y + h * 1.3))
    cx, half = x + w / 2, w * 1.25
    left, right = int(max(0, cx - half)), int(min(W, cx + half))
    return rgba[top:bottom, left:right]


def gray_world_balance(rgb: np.ndarray, mask: np.ndarray, strength: float = 0.5) -> np.ndarray:
    px = rgb[mask > 128].astype(np.float32)
    means = px.mean(axis=0)
    gain = means.mean() / means
    gain = 1 + (gain - 1) * strength
    return np.clip(rgb.astype(np.float32) * gain, 0, 255).astype(np.uint8)


def enhance(rgb: np.ndarray) -> np.ndarray:
    # Lift shadows a little (the face is under-lit from below).
    f = rgb.astype(np.float32) / 255.0
    f = np.power(f, 0.85)
    rgb = (f * 255).astype(np.uint8)

    # Local contrast on lightness only, so colours do not shift.
    lab = cv2.cvtColor(rgb, cv2.COLOR_RGB2LAB)
    l, a, b = cv2.split(lab)
    l = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(l)
    rgb = cv2.cvtColor(cv2.merge([l, a, b]), cv2.COLOR_LAB2RGB)

    # Gentle skin smoothing: edge-preserving blur blended at 35%.
    smooth = cv2.bilateralFilter(rgb, d=9, sigmaColor=40, sigmaSpace=9)
    rgb = cv2.addWeighted(rgb, 0.65, smooth, 0.35, 0)

    # Sharpen fine detail (hair, beard, eyes) with an unsharp mask.
    blur = cv2.GaussianBlur(rgb, (0, 0), 2.0)
    rgb = cv2.addWeighted(rgb, 1.55, blur, -0.55, 0)

    # A touch more saturation for a crisp, healthy look.
    hsv = cv2.cvtColor(rgb, cv2.COLOR_RGB2HSV).astype(np.float32)
    hsv[..., 1] = np.clip(hsv[..., 1] * 1.08, 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)


def main(src: str, out_dir: str) -> None:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    img = Image.open(src).convert("RGB")

    cut = np.array(remove_background(img))  # RGBA
    face = find_face(cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR))
    crop = crop_portrait(cut, face)

    rgb, alpha = crop[..., :3], crop[..., 3]
    # Replace the hidden background (white wall) with the subject's own mean
    # colour, so sharpening cannot pull a light rim into the outline.
    a = (alpha.astype(np.float32) / 255.0)[..., None]
    fill = rgb[alpha > 200].mean(axis=0)
    rgb = (rgb * a + fill * (1 - a)).astype(np.uint8)
    rgb = gray_world_balance(rgb, alpha)
    rgb = enhance(rgb)
    rgba = np.dstack([rgb, alpha])

    Image.fromarray(rgba).save(out / "photo-enhanced.png")
    for name, bg in (("photo-enhanced-dark.png", (22, 27, 34)), ("photo-enhanced-light.png", (246, 248, 250))):
        canvas = Image.new("RGB", (rgba.shape[1], rgba.shape[0]), bg)
        canvas.paste(Image.fromarray(rgba), mask=Image.fromarray(alpha))
        canvas.save(out / name)
    print("face box:", face, "crop:", rgba.shape[:2])


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])

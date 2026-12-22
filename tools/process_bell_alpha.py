"""Transparent matte for the desktop bell illustration.

Algorithm (no AI model, no rembg required):
1. Treat pixels whose max RGB <= BG_MAX as background candidates. The raw
   image is black-ish (RGB 5..8) but not mathematically #000000.
2. Flood-fill the candidate mask from the four image edges (we use one seed in
   the fully connected border) so enclosed dark-bronze details inside the bell
   are NOT touched.
3. Erode/feather the boundary over ~3 physical pixels using a small Euclidean
   distance ring. This removes the dark antialias fringe without leaving black
   blocks. Interior shadows keep alpha 255.
4. Gently fade the top ~130..260 px of the two hanging chains to transparent,
   making them disappear naturally into the scene above.

Usage: python tools/process_bell_alpha.py [--qa]
Reads/writes assets/images/omnissiah_bell.png (RGBA). The raw copy remains in
material_sources/omnissiah_bell_raw.png.
"""
from __future__ import annotations
import argparse
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

PROJECT = Path(__file__).resolve().parents[1]
SRC = PROJECT / "assets" / "images" / "omnissiah_bell.png"
RAW = PROJECT / "material_sources" / "omnissiah_bell_raw.png"
QA = PROJECT / "reports" / "bell_matte_check.jpg"
BG = PROJECT / "assets" / "images" / "sanctum_bg.png"

BG_MAX = 12          # raw background max channel is 5..8; 12 leaves no haze
FEATHER_PX = 3.0
TOP_FADE_START = 120.0
TOP_FADE_END = 260.0


def smoothstep(a: float, b: float, x: np.ndarray) -> np.ndarray:
    t = np.clip((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--qa", action="store_true", help="write composite QA previews")
    args = ap.parse_args()

    # Always process the untouched RGB raw copy; never run the matte twice.
    raw = Image.open(RAW).convert("RGB")
    rgb = np.asarray(raw, dtype=np.uint8)
    h, w = rgb.shape[:2]
    mx = rgb.max(axis=2)

    # 1+2) Background candidates and edge-connected flood fill.
    candidates = mx <= BG_MAX
    mask_img = Image.fromarray((candidates * 255).astype(np.uint8), mode="L").copy()
    # The outside border is connected; seed all four corners defensively.
    for xy in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1)):
        if mask_img.getpixel(xy) == 255:
            ImageDraw.floodfill(mask_img, xy, 128, thresh=0)
    connected_bg = np.asarray(mask_img) == 128

    # 3) Distance ring (up to 3 px) from the connected background. Calculate
    # true small Euclidean distance via offsets inside radius 3; much cheaper
    # than a full distance transform and sufficient for a 2..3 px feather.
    dist = np.where(connected_bg, 0.0, 99.0).astype(np.float32)
    r = int(np.ceil(FEATHER_PX))
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1]
    for dy, dx in zip(ys.ravel(), xs.ravel()):
        if dx == 0 and dy == 0:
            continue
        d = float(np.hypot(dx, dy))
        if d > FEATHER_PX + 0.05:
            continue
        # pixel (y,x) is at distance d from a bg pixel at (y+dy,x+dx)
        src = np.zeros((h, w), dtype=bool)
        ys0 = slice(max(0, -dy), min(h, h - dy))
        ys1 = slice(max(0, dy), min(h, h + dy))
        xs0 = slice(max(0, -dx), min(w, w - dx))
        xs1 = slice(max(0, dx), min(w, w + dx))
        src[ys0, xs0] = connected_bg[ys1, xs1]
        dist = np.where(src & (dist > d), d, dist)

    # Boundary feather: d=1 -> ~0.26, d=1.4 -> ~0.46, d=2 -> ~0.74, d>=3 -> 1.
    # Connected bg stays exactly 0. Interior pixels farther than 3px stay 255.
    feather = smoothstep(0.35, FEATHER_PX, dist)
    # Preserve the bright golden rim: bright edge pixels get a gentler feather,
    # while near-black fringe pixels next to the background fade almost away.
    lum = smoothstep(float(BG_MAX), float(BG_MAX + 20), mx.astype(np.float32))
    edge_alpha = feather * (0.34 + 0.66 * lum)
    alpha = np.where(connected_bg, 0.0, np.where(dist >= FEATHER_PX, 1.0, edge_alpha))

    # 4) Top hanging chains fade upward naturally. Only the top chain zone is
    # affected (y < 260); the bell body and crown hardware remain untouched.
    y = np.arange(h, dtype=np.float32)[:, None]
    # 0 at the top chain tip -> 1 by y=260, leaving the bell body untouched.
    top_fade = np.clip(smoothstep(TOP_FADE_START, TOP_FADE_END, y), 0.0, 1.0)
    alpha = alpha * top_fade
    alpha_u8 = np.clip(np.rint(alpha * 255.0), 0, 255).astype(np.uint8)
    # Fully transparent pixels should carry RGB close to the dark outline, not
    # a white halo; keep source RGB (black-ish) in the RGBA payload.
    out = np.dstack([rgb, alpha_u8])
    Image.fromarray(out, mode="RGBA").save(SRC, optimize=True)

    ys, xs = np.where(alpha_u8 > 0)
    print(f"matte: size={w}x{h} bg_pixels={int(connected_bg.sum())} "
          f"opaque={int((alpha_u8 == 255).sum())} partial={int(((alpha_u8 > 0) & (alpha_u8 < 255)).sum())}")
    print(f"alpha bbox: x={xs.min()}..{xs.max()} y={ys.min()}..{ys.max()}")

    if args.qa:
        rgba = np.asarray(Image.open(SRC).convert("RGBA"), dtype=np.float32)
        a = rgba[..., 3:4] / 255.0
        fg = rgba[..., :3] * a
        # Composite over cathedral background, stretched to bell's size (QA only).
        bg = Image.open(BG).convert("RGB").resize((w, h), Image.Resampling.LANCZOS)
        b = np.asarray(bg, dtype=np.float32)
        comp_bg = fg + b * (1.0 - a)
        Image.fromarray(np.clip(comp_bg, 0, 255).astype(np.uint8)).save(QA, quality=91)
        # Checkerboard (to expose leftover black blocks/holes).
        yy, xx = np.mgrid[0:h, 0:w]
        check = np.where(((xx // 36 + yy // 36) % 2)[..., None] == 0,
                         np.array([58, 50, 44], np.float32), np.array([95, 80, 64], np.float32))
        comp_check = fg + check * (1.0 - a)
        Image.fromarray(np.clip(comp_check, 0, 255).astype(np.uint8)).save(
            PROJECT / "reports" / "bell_matte_checker.jpg", quality=90)
        Image.fromarray(alpha_u8, "L").save(PROJECT / "reports" / "bell_matte_alpha.png")
        print("QA composites written to reports/")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

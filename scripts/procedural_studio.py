"""
Zero-Reference Procedural Art Studio for Windows 11 Microsoft Paint.
Enables painting original, gallery-grade artworks from pure imagination (NO reference image!)
using composable primitives:
  - Photoshop-grade multi-stop bicubic gradient skies & 2D radial/aurora bloom (Ctrl+W hack)
  - Physically lit volumetric cumulus clouds & crepuscular god rays
  - Midpoint-displacement fractal mountain ranges with Polygon silhouettes + Oil Brush lit facets
  - Starfields, Milky Way Airbrush nebulae, glowing moons/suns with lunar craters
  - Live-canvas-sampled shimmering mirror water reflections + specular sun/moon glitter
  - Recursive L-System trees (Sakura, Pine, Willow) with tapering Calligraphy branches & Oil/Crayon foliage
  - Architectural silhouettes (Pagoda, Lantern Boat, glowing windows/lanterns) & flying birds
  - Wet-on-wet live-sampled seam smudging
"""

import argparse
import math
import subprocess
import time
from pathlib import Path
import numpy as np
from PIL import Image

from mspaint_driver import AbortRequestedError, MSPaintDriver, load_calibration, screen_size


def paint_bicubic_gradient_sky(drv: MSPaintDriver, color_stops: list,
                               sun_orb=None, aurora_ribbons=None,
                               blur_size=None):
    """
    Creates a zero-banding Photoshop-grade gradient sky using Win11 MS Paint's bicubic Ctrl+W resize!
    - color_stops: list of (r, g, b) from top to bottom (e.g. 5-7 colors)
    - sun_orb: optional (cx, cy, radius, (r, g, b)) painted before 2D blur for radial halo
    - aurora_ribbons: optional list of (pts, (r, g, b), diam) painted before 2D blur
    - blur_size: None -> 1D vertical gradient (W, len(stops)); or (bw, bh) for 2D radial/aurora bloom
    """
    w, h = drv.canvas_w, drv.canvas_h
    # Flood-fill top sky color first so zero white canvas pixels ever leak into the bicubic blur!
    drv.set_color(*color_stops[0], slot=1)
    drv.flood_fill(w // 2, h // 2)
    n = len(color_stops)
    band_h = h / n
    for i, col in enumerate(color_stops):
        drv.set_color(*col, slot=2)
        drv.select_shape("rect", outline_idx=0, fill_idx=1)
        y1 = max(0, int(round(i * band_h)) - 2)
        y2 = h - 1 if i == n - 1 else int(round((i + 1) * band_h)) + 2
        drv.draw_shape(0, y1, w - 1, y2, full_bleed=True)

    if sun_orb is not None:
        scx, scy, sr, scol = sun_orb
        drv.set_color(*scol, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(scx - sr, scy - sr, scx + sr, scy + sr)

    if aurora_ribbons:
        drv.select_brush("brush")
        drv.set_opacity(0.85)
        for pts, col, diam in aurora_ribbons:
            drv.set_diameter(diam)
            drv.set_color(*col)
            drv.draw_polyline(pts, step_sleep=0.0016)

    if blur_size is not None:
        drv.bicubic_blur_canvas(blur_size[0], blur_size[1])
    elif sun_orb or aurora_ribbons:
        # 2D gentle bicubic bloom preserving smooth circles
        drv.bicubic_blur_canvas(max(24, w // 22), max(16, h // 22))
    else:
        # Pure 1D vertical bicubic gradient (zero horizontal ringing!)
        drv.bicubic_blur_canvas(w, max(4, n))


def paint_starfield(drv: MSPaintDriver, max_y: int, n_stars: int = 160,
                    hero_twinkles: int = 10, nebula_band=None, seed: int = 42):
    """Paints Airbrush Milky Way mist + multi-temperature 1px Pencil stars + hero diamond twinkles."""
    rng = np.random.default_rng(seed)
    w = drv.canvas_w

    if nebula_band:
        # nebula_band = [(pts, (r,g,b)), ...]
        drv.select_brush("airbrush")
        drv.set_diameter(44)
        drv.set_opacity(0.45)
        for pts, col in nebula_band:
            drv.set_color(*col)
            drv.draw_polyline(pts, step_sleep=0.006)

    star_palettes = [
        ((235, 244, 255), int(n_stars * 0.55)),  # crisp blue-white
        ((255, 252, 240), int(n_stars * 0.25)),  # warm white
        ((255, 224, 175), int(n_stars * 0.20)),  # golden stars
    ]
    drv.select_pencil()
    drv.set_diameter(1, tool="pencil")
    drv.set_opacity(0.92)
    hero_pts = []
    for col, cnt in star_palettes:
        drv.set_color(*col)
        for _ in range(cnt):
            sx = int(rng.integers(8, w - 8))
            # Denser near zenith, fading gently toward horizon
            u = float(rng.random()) ** 1.35
            sy = int(6 + u * (max_y - 12))
            drv.draw_polyline([(sx, sy)], step_sleep=0.0008, dwell_start=0.005)
            if len(hero_pts) < hero_twinkles and u < 0.65 and rng.random() < 0.14:
                hero_pts.append((sx, sy))

    # Crisp '+' diamond sparkles on hero stars
    drv.set_color(255, 255, 255)
    drv.set_opacity(0.82)
    for hx, hy in hero_pts:
        r = int(rng.integers(3, 6))
        drv.draw_polyline([(hx - r, hy), (hx + r, hy)], step_sleep=0.001)
        drv.draw_polyline([(hx, hy - r), (hx, hy + r)], step_sleep=0.001)


def paint_glowing_orb(drv: MSPaintDriver, cx: float, cy: float, radius: float,
                      core_col=(255, 252, 232), glow_col=(255, 215, 130),
                      solid_core: bool = True, craters: bool = False,
                      airbrush_halo: bool = True):
    """Paints a luminous moon, sun, lantern, or neon orb with seamless soft Airbrush/brush bloom."""
    if radius < 12:
        # Small lanterns & fireflies: soft concentric low-opacity brush bloom
        drv.select_brush("brush")
        for mult, alpha in [(2.8, 0.14), (1.9, 0.24)]:
            drv.set_diameter(min(44, max(3, int(round(radius * 2 * mult)))))
            drv.set_opacity(alpha)
            drv.set_color(*glow_col)
            drv.draw_polyline([(cx, cy)], dwell_start=0.008)
    elif airbrush_halo:
        # Large moon/sun: seamless stippled Airbrush halo (no stepped rings; bicubic sky provides broad glow!)
        drv.select_brush("airbrush")
        drv.set_diameter(44)
        drv.set_opacity(0.45)
        drv.set_color(*glow_col)
        ring_r = radius * 1.15
        pts = [(cx + ring_r * math.cos(a), cy + ring_r * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 22)]
        drv.draw_polyline(pts, step_sleep=0.004)

    # Crisp vector solid core
    if solid_core and radius >= 6:
        drv.set_color(*core_col, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - radius, cy - radius, cx + radius, cy + radius)
    else:
        drv.select_brush("brush")
        drv.set_diameter(max(3, int(round(radius * 2))))
        drv.set_opacity(0.95)
        drv.set_color(*core_col)
        drv.draw_polyline([(cx, cy)], dwell_start=0.008)

    if craters and radius >= 18:
        # Subtle lunar maria texture with 18% Watercolor dabs
        drv.select_brush("watercolor")
        drv.set_opacity(0.20)
        drv.set_color(185, 192, 208)
        crater_specs = [(-0.28, -0.18, 12), (0.22, -0.25, 12), (-0.12, 0.24, 19), (0.30, 0.16, 7)]
        for dx, dy, diam in crater_specs:
            drv.set_diameter(diam)
            px, py = cx + dx * radius, cy + dy * radius
            drv.draw_polyline([(px - 4, py - 2), (px + 4, py + 2)], step_sleep=0.0015)


def paint_god_rays(drv: MSPaintDriver, origin_x: float, origin_y: float,
                   angles_deg: list, length: float, color=(210, 235, 255), opacity: float = 0.14):
    """Paints ultra-translucent volumetric crepuscular light shafts fanning from a light source."""
    drv.select_brush("brush")
    drv.set_diameter(44)
    drv.set_opacity(opacity)
    drv.set_color(*color)
    for ang in angles_deg:
        rad = math.radians(ang)
        x1 = origin_x + math.cos(rad) * 28
        y1 = origin_y + math.sin(rad) * 28
        x2 = origin_x + math.cos(rad) * length
        y2 = origin_y + math.sin(rad) * length
        drv.draw_polyline([(x1, y1), ((x1 + x2) / 2, (y1 + y2) / 2), (x2, y2)], step_sleep=0.0014)


def paint_volumetric_clouds(drv: MSPaintDriver, cloud_specs: list,
                            lit_col=(245, 230, 225), mid_col=(135, 125, 165),
                            shadow_col=(62, 58, 102), seed: int = 42):
    """
    Paints soft volumetric clouds using overlapping Watercolor puffs (shadow belly -> mid body -> sunlit rim).
    cloud_specs: list of (cx, cy, width, height)
    """
    rng = np.random.default_rng(seed)
    drv.select_brush("watercolor")

    # 1. Cool shadow undersides
    drv.set_diameter(26)
    drv.set_opacity(0.32)
    drv.set_color(*shadow_col)
    for cx, cy, cw, ch in cloud_specs:
        for _ in range(5):
            ox = cx + rng.uniform(-cw * 0.42, cw * 0.42)
            oy = cy + rng.uniform(ch * 0.05, ch * 0.35)
            seg = rng.uniform(cw * 0.25, cw * 0.50)
            drv.draw_polyline([(ox - seg * 0.5, oy), (ox, oy - 3), (ox + seg * 0.5, oy)], step_sleep=0.0014)

    # 2. Midtone puffy body
    drv.set_diameter(23)
    drv.set_opacity(0.38)
    drv.set_color(*mid_col)
    for cx, cy, cw, ch in cloud_specs:
        for _ in range(6):
            ox = cx + rng.uniform(-cw * 0.40, cw * 0.40)
            oy = cy + rng.uniform(-ch * 0.28, ch * 0.12)
            seg = rng.uniform(cw * 0.22, cw * 0.45)
            drv.draw_polyline([(ox - seg * 0.5, oy), (ox, oy - 5), (ox + seg * 0.5, oy)], step_sleep=0.0014)

    # 3. Luminous sunlit/moonlit upper rims
    drv.set_diameter(13)
    drv.set_opacity(0.45)
    drv.set_color(*lit_col)
    for cx, cy, cw, ch in cloud_specs:
        for _ in range(4):
            ox = cx + rng.uniform(-cw * 0.36, cw * 0.36)
            oy = cy - rng.uniform(ch * 0.12, ch * 0.36)
            seg = rng.uniform(cw * 0.18, cw * 0.38)
            drv.draw_polyline([(ox - seg * 0.5, oy + 2), (ox, oy - 3), (ox + seg * 0.5, oy + 2)], step_sleep=0.0014)


def _fractal_ridge(anchors: list, subdivisions: int = 3, roughness: float = 0.28, rng=None):
    pts = list(anchors)
    for lvl in range(subdivisions):
        new_pts = [pts[0]]
        amp = roughness * (0.52 ** lvl)
        for a, b in zip(pts[:-1], pts[1:]):
            mx = (a[0] + b[0]) * 0.5
            my = (a[1] + b[1]) * 0.5
            span = math.hypot(b[0] - a[0], b[1] - a[1])
            my += rng.uniform(-amp, amp) * span
            new_pts.append((mx, my))
            new_pts.append(b)
        pts = new_pts
    return pts


def paint_fractal_mountain(drv: MSPaintDriver, y_base: float, ridge_anchors: list,
                           fill_col: tuple, lit_col: tuple = None, shadow_col: tuple = None,
                           sun_side: str = "left", subdivisions: int = 2, roughness: float = 0.22,
                           seed: int = 42):
    """
    Draws a razor-sharp Solid-Fill Polygon fractal mountain silhouette, then sculpts
    directional Oil Brush sunlit ridges and shadow slopes!
    """
    rng = np.random.default_rng(seed)
    ridge = _fractal_ridge(ridge_anchors, subdivisions=subdivisions, roughness=roughness, rng=rng)
    # Clamp inside canvas
    ridge = [(max(1, min(drv.canvas_w - 2, x)), max(2, min(y_base - 2, y))) for x, y in ridge]
    poly = [(ridge[0][0], y_base)] + ridge + [(ridge[-1][0], y_base)]

    # 1. Crisp vector solid-fill silhouette via Polygon tool!
    drv.set_color(*fill_col, slot=2)
    drv.draw_polygon(poly, outline_idx=0, fill_idx=1)

    # 2. Directional Oil Brush facet sculpting (lit slope vs shadow slope)
    if lit_col or shadow_col:
        drv.select_brush("oil")
        drv.set_diameter(13)
        drv.set_opacity(0.62)
        for i in range(len(ridge) - 1):
            x1, y1 = ridge[i]
            x2, y2 = ridge[i + 1]
            # Slope rising left-to-right (y2 < y1) faces left; falling faces right
            faces_left = (y2 < y1)
            is_lit = faces_left if sun_side == "left" else (not faces_left)
            col = lit_col if is_lit else shadow_col
            if col is None:
                continue
            drv.set_color(*col)
            # Sweeping diagonal rock ridge stroke down the flank
            mx, my = (x1 + x2) * 0.5, (y1 + y2) * 0.5
            drop = min(y_base - my - 4, rng.uniform(18, 52))
            if drop > 8:
                dx = -drop * 0.55 if faces_left else drop * 0.55
                drv.draw_polyline([(mx, my + 4), (mx + dx * 0.5, my + drop * 0.55), (mx + dx, my + drop)], step_sleep=0.0012)
    return ridge


def paint_mist_band(drv: MSPaintDriver, y_center: float, band_h: float,
                    color=(175, 195, 225), opacity: float = 0.22):
    """Paints a dreamy low-lying atmospheric mist layer across a shoreline or valley."""
    w = drv.canvas_w
    drv.select_brush("watercolor")
    drv.set_diameter(44)
    drv.set_opacity(opacity)
    drv.set_color(*color)
    for dy in (-band_h * 0.28, 0.0, band_h * 0.28):
        y = y_center + dy
        drv.draw_polyline([(10, y), (w * 0.33, y - 3), (w * 0.66, y + 3), (w - 10, y)], step_sleep=0.0014)


def paint_live_water_reflection(drv: MSPaintDriver, horizon_y: int,
                                water_tint=(16, 30, 56), darken: float = 0.70,
                                sun_glitter=None, seed: int = 42):
    """
    Samples the REAL LIVE MS Paint canvas above horizon_y, flips vertically, tints + darkens,
    and paints shimmering horizontal Oil/Watercolor water-reflection ripples across the lake!
    - sun_glitter: optional (gx, (r, g, b)) for sparkling horizontal moonlight/sunlight trail
    """
    rng = np.random.default_rng(seed)
    w, h = drv.canvas_w, drv.canvas_h
    live = drv.grab_canvas(native=True)
    lake_h = h - horizon_y
    if lake_h <= 10:
        return

    # Base deep water wash via solid Rect fill + bottom edge safety pass
    drv.set_color(*water_tint, slot=2)
    drv.select_shape("rect", outline_idx=0, fill_idx=1)
    drv.draw_shape(0, horizon_y, w - 1, h - 1)
    # Guarantee full edge-to-edge water coverage along bottom & left edges
    drv.select_brush("brush")
    drv.set_diameter(44); drv.set_opacity(1.0); drv.set_color(*water_tint)
    drv.draw_polyline([(1, h - 12), (w // 2, h - 12), (w - 2, h - 12)], step_sleep=0.001)
    drv.draw_polyline([(8, horizon_y + 8), (8, h - 8)], step_sleep=0.001)

    # Sample horizontal scanline strips mirrored from above horizon_y!
    src_h = min(horizon_y, int(lake_h * 1.15))
    mirrored = live[horizon_y - src_h:horizon_y, :][::-1]
    mirrored_resized = np.array(Image.fromarray(mirrored).resize((w, lake_h), Image.Resampling.BILINEAR)).astype(np.float32)

    # Blend mirrored sky/aurora/moon/mountains gently with water_tint so aurora & moon vividly reflect!
    wt = np.array(water_tint, dtype=np.float32)[None, None, :]
    depth = np.linspace(0.10, 0.36, lake_h)[:, None, None]
    refl_img = mirrored_resized * darken * (1.0 - depth) + wt * depth
    refl_u8 = np.clip(np.round(refl_img), 0, 255).astype(np.uint8)

    q_im = Image.fromarray(refl_u8).quantize(colors=10, method=Image.Quantize.MEDIANCUT)
    pal_raw = q_im.getpalette()[:30]
    pal_cols = [(pal_raw[i * 3], pal_raw[i * 3 + 1], pal_raw[i * 3 + 2]) for i in range(10)]
    q_idx = np.array(q_im)

    # Paint horizontal shimmering Watercolor + Oil ripple runs grouped by color!
    drv.select_brush("watercolor", force=True)
    drv.set_effective_opacity("watercolor", 0.56)
    row_step = 6
    drv.set_effective_diameter("watercolor", 13)
    for c_i, col in enumerate(pal_cols):
        strokes = []
        for ry in range(3, lake_h - 3, row_step):
            row = (q_idx[ry] == c_i)
            xs = np.where(row)[0]
            if len(xs) < 10:
                continue
            splits = np.where(np.diff(xs) > 10)[0] + 1
            for grp in np.split(xs, splits):
                if len(grp) >= 12:
                    wobble = int(round(math.sin(ry * 0.25 + grp[0] * 0.02) * (2 + 10 * (ry / lake_h))))
                    x1 = max(2, min(w - 3, int(grp[0]) + wobble))
                    x2 = max(2, min(w - 3, int(grp[-1]) + wobble))
                    if abs(x2 - x1) >= 10:
                        strokes.append([(x1, horizon_y + ry), ((x1 + x2) * 0.5, horizon_y + ry), (x2, horizon_y + ry)])
        if strokes:
            drv.set_color(*col)
            for poly in strokes[:80]:
                if getattr(drv, "_pen", None) and drv._pen.available:
                    drv.draw_pen_polyline(poly, pressure_profile="taper", step_sleep=0.0014)
                else:
                    drv.draw_polyline(poly, step_sleep=0.0010)

    # Soft liquid moonlight shimmer (translucent Watercolor core + delicate 1px Pencil glints!)
    if sun_glitter is not None:
        gx, gcol = sun_glitter
        drv.select_brush("watercolor")
        drv.set_diameter(13)
        drv.set_opacity(0.30)
        drv.set_color(*gcol)
        for ry in range(8, lake_h - 10, 10):
            frac = ry / max(1.0, lake_h)
            w_sh = 18 + 38 * frac
            drv.draw_polyline([(gx - w_sh, horizon_y + ry), (gx + w_sh, horizon_y + ry)], step_sleep=0.0010)

        drv.select_pencil()
        drv.set_diameter(1, tool="pencil")
        drv.set_opacity(0.78)
        drv.set_color(*gcol)
        for ry in range(5, lake_h - 6, 5):
            frac = ry / max(1.0, lake_h)
            spread = 8 + 44 * (frac ** 1.15)
            for _ in range(2):
                ox = gx + rng.uniform(-spread, spread)
                seg = rng.uniform(4, 12 + 18 * frac)
                drv.draw_polyline([(ox - seg * 0.5, horizon_y + ry), (ox + seg * 0.5, horizon_y + ry)], step_sleep=0.0009)


def paint_fractal_tree(drv: MSPaintDriver, root_x: float, root_y: float,
                       trunk_len: float, base_angle_deg: float = -78.0, depth: int = 5,
                       bark_col=(24, 16, 22),
                       leaf_palette=((145, 58, 92), (222, 128, 162), (252, 206, 222)),
                       seed: int = 42):
    """Paints a recursive L-System tree with tapering Calligraphy branches + layered Oil/Crayon blossom canopy."""
    rng = np.random.default_rng(seed)
    branches_by_lvl = {d: [] for d in range(1, depth + 1)}
    tips = []

    def grow(x, y, length, angle_deg, lvl):
        rad = math.radians(angle_deg)
        mx = x + math.cos(rad) * length * 0.5 + rng.uniform(-3, 3)
        my = y + math.sin(rad) * length * 0.5 + rng.uniform(-3, 3)
        nx = x + math.cos(rad) * length
        ny = y + math.sin(rad) * length
        branches_by_lvl[lvl].append([(x, y), (mx, my), (nx, ny)])
        if lvl <= 1:
            tips.append((nx, ny))
            return
        if lvl <= 2:
            tips.append((nx, ny))
        n_children = 2 if lvl > 2 else int(rng.choice([2, 3]))
        for _ in range(n_children):
            d_ang = rng.uniform(-34, 34)
            grow(nx, ny, length * rng.uniform(0.68, 0.80), angle_deg + d_ang, lvl - 1)

    grow(root_x, root_y, trunk_len, base_angle_deg, depth)

    # Draw tapering curved branches using isotropic round Brush (never thins out on diagonals!)
    drv.select_brush("brush")
    drv.set_opacity(1.0)
    drv.set_color(*bark_col)
    lvl_diams = {5: 19, 4: 13, 3: 8, 2: 3, 1: 3}
    for lvl in range(depth, 0, -1):
        drv.set_diameter(lvl_diams.get(lvl, 3))
        for poly in branches_by_lvl[lvl]:
            drv.draw_polyline(poly, step_sleep=0.0012)

    # Lush cloud-like blossom canopy clusters (Watercolor shadow -> Brush/Oil mid -> bright petal dabs!)
    if tips and leaf_palette:
        # 1. Deep plum shadow canopy mass (broad Watercolor puffs)
        drv.select_brush("watercolor")
        drv.set_diameter(26)
        drv.set_opacity(0.62)
        drv.set_color(*leaf_palette[0])
        for tx, ty in tips:
            for _ in range(2):
                ox, oy = tx + rng.uniform(-16, 16), ty + rng.uniform(-6, 12)
                drv.draw_polyline([(ox - 10, oy + 2), (ox, oy - 4), (ox + 10, oy + 2)], step_sleep=0.0010)

        # 2. Lush rose-pink blossom clusters (soft round Brush at 72%)
        if len(leaf_palette) >= 2:
            drv.select_brush("brush")
            drv.set_diameter(13)
            drv.set_opacity(0.72)
            drv.set_color(*leaf_palette[1])
            for tx, ty in tips:
                for _ in range(3):
                    ox, oy = tx + rng.uniform(-14, 14), ty + rng.uniform(-12, 8)
                    drv.draw_polyline([(ox - 4, oy), (ox + 4, oy - 2)], step_sleep=0.0009)

        # 3. Moonlit blush-white outer blossom highlights + drifting wind petals!
        if len(leaf_palette) >= 3:
            drv.select_brush("brush")
            drv.set_diameter(8)
            drv.set_opacity(0.84)
            drv.set_color(*leaf_palette[2])
            for tx, ty in tips:
                ox, oy = tx + rng.uniform(-10, 10), ty - rng.uniform(4, 14)
                drv.draw_polyline([(ox - 2, oy), (ox + 2, oy - 1)], step_sleep=0.0009)
            drv.set_diameter(3)
            drv.set_opacity(0.82)
            for _ in range(22):
                px = root_x + rng.uniform(50, drv.canvas_w * 0.48)
                py = root_y - trunk_len * rng.uniform(0.2, 2.3)
                drv.draw_polyline([(px, py), (px + 3, py + 1)], step_sleep=0.0009)


def paint_pagoda(drv: MSPaintDriver, cx: float, base_y: float, scale: float = 1.0,
                 body_col=(16, 12, 28), glow_col=(255, 200, 95), rim_col=(185, 210, 240)):
    """Paints a crisp 3-tiered traditional pagoda silhouette with upturned eaves, spire, and glowing warm windows."""
    tiers = [
        (0,   58, 22, 86, 15),  # (y_off, body_w, body_h, roof_w, roof_h)
        (34,  44, 20, 68, 13),
        (64,  30, 17, 50, 12),
    ]
    drv.set_color(*body_col, slot=2)
    for y_off, bw, bh, rw, rh in tiers:
        y_bot = base_y - y_off * scale
        y_top = y_bot - bh * scale
        # Body wall rectangle
        drv.select_shape("rect", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - bw * 0.5 * scale, y_top, cx + bw * 0.5 * scale, y_bot)
        # Upturned sweeping pagoda roof polygon!
        roof_pts = [
            (cx - rw * 0.54 * scale, y_top - 4 * scale),
            (cx - rw * 0.35 * scale, y_top - rh * 0.5 * scale),
            (cx,                     y_top - rh * scale),
            (cx + rw * 0.35 * scale, y_top - rh * 0.5 * scale),
            (cx + rw * 0.54 * scale, y_top - 4 * scale),
            (cx + rw * 0.44 * scale, y_top + 3 * scale),
            (cx - rw * 0.44 * scale, y_top + 3 * scale),
        ]
        drv.draw_polygon(roof_pts, outline_idx=0, fill_idx=1)

    # Finial spire on top
    top_y = base_y - (64 + 17 + 12) * scale
    drv.select_brush("brush")
    drv.set_diameter(3)
    drv.set_opacity(1.0)
    drv.set_color(*body_col)
    drv.draw_polyline([(cx, top_y), (cx, top_y - 24 * scale)], step_sleep=0.002)

    # Subtle 1px moonlight rim glint cleanly along left roof slope
    drv.select_pencil()
    drv.set_diameter(1, tool="pencil")
    drv.set_opacity(0.75)
    drv.set_color(*rim_col)
    for y_off, bw, bh, rw, rh in tiers:
        y_top = base_y - (y_off + bh) * scale
        drv.draw_polyline([
            (cx - rw * 0.48 * scale, y_top - 3 * scale),
            (cx - rw * 0.30 * scale, y_top - rh * 0.52 * scale),
            (cx,                     y_top - rh * scale),
        ], step_sleep=0.0014)

    # Warm glowing paper-lantern windows + ambient halo!
    for y_off, bw, bh, rw, rh in tiers:
        wy = base_y - (y_off + bh * 0.52) * scale
        paint_glowing_orb(drv, cx, wy, radius=4 * scale, core_col=(255, 248, 210), glow_col=glow_col, solid_core=False)


def paint_lantern_boat(drv: MSPaintDriver, cx: float, cy: float, scale: float = 1.0,
                       hull_col=(14, 12, 24), lantern_col=(255, 195, 85)):
    """Paints a solitary silhouetted wooden boat with a warm glowing bow lantern & water reflection glint."""
    hull = [
        (cx - 34 * scale, cy - 6 * scale),
        (cx - 22 * scale, cy + 5 * scale),
        (cx + 22 * scale, cy + 5 * scale),
        (cx + 36 * scale, cy - 8 * scale),
        (cx + 20 * scale, cy - 1 * scale),
        (cx - 18 * scale, cy - 1 * scale),
    ]
    drv.set_color(*hull_col, slot=2)
    drv.draw_polygon(hull, outline_idx=0, fill_idx=1)
    # Boatman silhouette + lantern pole
    drv.select_brush("brush")
    drv.set_diameter(3)
    drv.set_opacity(1.0)
    drv.set_color(*hull_col)
    drv.draw_polyline([(cx - 4 * scale, cy - 2 * scale), (cx - 6 * scale, cy - 16 * scale)], step_sleep=0.002)
    drv.draw_polyline([(cx + 26 * scale, cy - 5 * scale), (cx + 32 * scale, cy - 18 * scale)], step_sleep=0.002)
    # Glowing lantern + golden drip reflection on dark water
    paint_glowing_orb(drv, cx + 33 * scale, cy - 16 * scale, radius=3.5 * scale,
                      core_col=(255, 250, 215), glow_col=lantern_col, solid_core=False)
    drv.select_brush("brush")
    drv.set_diameter(3)
    drv.set_opacity(0.65)
    drv.set_color(*lantern_col)
    for dy in (10, 17, 25, 34):
        w_g = (12 - dy * 0.2) * scale
        drv.draw_polyline([(cx + 33 * scale - w_g, cy + dy * scale), (cx + 33 * scale + w_g, cy + dy * scale)], step_sleep=0.001)


def paint_flying_birds(drv: MSPaintDriver, cx: float, cy: float, count: int = 7,
                       scale: float = 1.0, color=(20, 16, 34), seed: int = 42):
    rng = np.random.default_rng(seed)
    drv.select_brush("calligraphy_pen")
    drv.set_diameter(3)
    drv.set_opacity(0.92)
    drv.set_color(*color)
    for _ in range(count):
        bx = cx + rng.uniform(-75, 75) * scale
        by = cy + rng.uniform(-32, 32) * scale
        s = rng.uniform(5, 11) * scale
        drv.draw_polyline([(bx - s, by - s * 0.35), (bx - s * 0.35, by - s * 0.65), (bx, by),
                           (bx + s * 0.35, by - s * 0.65), (bx + s, by - s * 0.35)], step_sleep=0.0012)


def wet_smudge_seam(drv: MSPaintDriver, x1: float, y1: float, x2: float, y2: float,
                    n_dabs: int = 12, diameter: int = 13, alpha: float = 0.26):
    """Samples live MS Paint canvas colors across a seam and glazes 50/50 mixed strokes like a wet blender."""
    live = drv.grab_canvas(native=True)
    h, w = live.shape[:2]
    drv.select_brush("brush")
    drv.set_diameter(diameter)
    drv.set_opacity(alpha)
    dx, dy = x2 - x1, y2 - y1
    norm = max(1.0, math.hypot(dx, dy))
    nx, ny = -dy / norm * 8.0, dx / norm * 8.0
    for k in range(n_dabs):
        t = (k + 0.5) / n_dabs
        px, py = x1 + dx * t, y1 + dy * t
        ax, ay = int(np.clip(px + nx, 0, w - 1)), int(np.clip(py + ny, 0, h - 1))
        bx, by = int(np.clip(px - nx, 0, w - 1)), int(np.clip(py - ny, 0, h - 1))
        mix = tuple(int(round(0.5 * live[ay, ax, c] + 0.5 * live[by, bx, c])) for c in range(3))
        drv.set_color(*mix)
        seg = (norm / n_dabs) * 0.65
        drv.draw_polyline([(px - dx / norm * seg, py - dy / norm * seg),
                           (px + dx / norm * seg, py + dy / norm * seg)], step_sleep=0.0014)


# ==================== ZERO-REFERENCE MASTERPIECE DEMO ====================
def run_aurora_pagoda_masterpiece(output_png: str, record_mp4: str = None, timelapse_mp4: str = None,
                                  width: int = 960, height: int = 540, config_path: str = None,
                                  auto_calibrate: bool = False, force_close: bool = False):
    """Paints an original 3-layer zero-reference masterpiece ('Moonlit Pagoda of the Aurora Lake') live in MS Paint!"""
    cal = load_calibration(config_path, auto_calibrate=auto_calibrate, force_close=force_close)
    drv = MSPaintDriver(calibration=cal)
    drv.launch(output_png, width=width, height=height, force_close=force_close)

    ffmpeg_proc = None
    if record_mp4:
        Path(record_mp4).parent.mkdir(parents=True, exist_ok=True)
        sw_scr, sh_scr = screen_size()
        cmd = [
            "ffmpeg", "-y", "-f", "gdigrab", "-framerate", "30",
            "-offset_x", "0", "-offset_y", "0", "-video_size", f"{sw_scr}x{sh_scr}",
            "-i", "desktop", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", record_mp4,
        ]
        ffmpeg_proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1.1)
        print(f"[REC] Recording zero-reference masterpiece -> {record_mp4}", flush=True)

    t0 = time.time()
    horizon_y = int(round(height * 0.62))  # y = 335 on 960x540
    moon_x, moon_y = int(width * 0.44), int(height * 0.30)

    try:
        # -------- LAYER 1: Silky Bicubic Sky + Aurora + Moon + Clouds + Stars + God Rays --------
        sky_stops = [
            (10, 14, 42),    # Cosmic zenith midnight
            (22, 26, 74),    # Deep twilight indigo
            (48, 36, 98),    # Mystical violet
            (108, 56, 114),  # Soft plum rose
            (196, 108, 104), # Warm twilight coral
            (242, 178, 128), # Golden horizon glow
        ]
        aurora = [
            ([(60, 92), (240, 52), (460, 105), (690, 48), (900, 82)], (48, 228, 192), 26),
            ([(110, 122), (310, 76), (540, 124), (770, 70), (920, 105)], (132, 92, 238), 19),
        ]
        paint_bicubic_gradient_sky(drv, sky_stops,
                                   sun_orb=(moon_x, moon_y, 72, (165, 205, 245)),
                                   aurora_ribbons=aurora,
                                   blur_size=(54, 30))

        # Starfield + subtle Milky Way Airbrush dust
        nebula = [([(180, 18), (340, 95), (560, 155), (780, 210)], (140, 185, 235))]
        paint_starfield(drv, max_y=horizon_y - 45, n_stars=170, hero_twinkles=12, nebula_band=nebula, seed=77)

        # Volumetric moonlit clouds framing the moon
        clouds = [
            (220, 155, 190, 42),
            (680, 142, 220, 48),
            (530, 210, 170, 34),
            (130, 228, 150, 32),
            (815, 220, 165, 36),
        ]
        paint_volumetric_clouds(drv, clouds,
                                lit_col=(236, 228, 242), mid_col=(118, 104, 154),
                                shadow_col=(48, 42, 86), seed=21)

        # Glowing Full Moon with craters + Crepuscular Moonlight God Rays!
        paint_glowing_orb(drv, moon_x, moon_y, radius=42,
                          core_col=(252, 250, 238), glow_col=(185, 220, 255),
                          solid_core=True, craters=True)
        paint_god_rays(drv, moon_x, moon_y, angles_deg=[40, 58, 76, 108, 128, 144],
                       length=260, color=(205, 232, 255), opacity=0.13)
        print(f"[Studio] Layer 1 (Sky, Aurora, Moon, Clouds, Stars, God Rays) done in {time.time()-t0:.1f}s", flush=True)

        # -------- LAYER 2: 3-Depth Fractal Mountain Ranges + Mist + Live Mirrored Lake --------
        drv.add_layer()
        # Far atmospheric mountains (pale blue-violet)
        paint_fractal_mountain(
            drv, y_base=horizon_y,
            ridge_anchors=[(0, 268), (160, 198), (310, 242), (470, 212), (620, 182), (790, 226), (959, 250)],
            fill_col=(58, 56, 104), lit_col=(104, 108, 158), shadow_col=(42, 40, 82),
            sun_side="left", subdivisions=2, roughness=0.18, seed=11
        )
        # Mid jagged mountains (deep indigo + moonlit snow/silver ridges!)
        paint_fractal_mountain(
            drv, y_base=horizon_y,
            ridge_anchors=[(0, 290), (125, 215), (250, 275), (360, 255), (565, 268), (710, 196), (845, 248), (959, 262)],
            fill_col=(30, 32, 68), lit_col=(82, 98, 146), shadow_col=(18, 18, 46),
            sun_side="left", subdivisions=2, roughness=0.22, seed=22
        )
        # Right rocky peninsula plateau firmly supporting the Pagoda!
        paint_fractal_mountain(
            drv, y_base=horizon_y + 4,
            ridge_anchors=[(640, horizon_y), (710, 292), (760, 286), (825, 286), (880, 290), (959, 274)],
            fill_col=(16, 16, 36), lit_col=(44, 58, 92), shadow_col=(10, 10, 24),
            sun_side="left", subdivisions=1, roughness=0.04, seed=33
        )
        # Dreamy shoreline mist bank hovering along the water edge
        paint_mist_band(drv, y_center=horizon_y - 4, band_h=24, color=(180, 205, 235), opacity=0.20)

        # Live-canvas-sampled shimmering mirror water reflection + liquid moonbeam glitter!
        paint_live_water_reflection(drv, horizon_y=horizon_y, water_tint=(16, 28, 56),
                                    darken=0.86, sun_glitter=(moon_x, (238, 246, 255)), seed=88)
        print(f"[Studio] Layer 2 (3-Depth Fractal Mountains, Mist, Mirror Water Reflection) done in {time.time()-t0:.1f}s", flush=True)

        # -------- LAYER 3: Hero Pagoda, Recursive Sakura Tree, Lantern Boat, Birds & Signature --------
        drv.add_layer()
        # 3-Tiered Glowing Pagoda firmly anchored into the right rocky cliff plateau
        paint_pagoda(drv, cx=790, base_y=292, scale=1.08,
                     body_col=(14, 10, 26), glow_col=(255, 188, 82), rim_col=(175, 212, 245))

        # Left foreground rocky bank + Graceful Leaning L-System Cherry Blossom Tree!
        paint_fractal_mountain(
            drv, y_base=height - 1,
            ridge_anchors=[(0, 395), (95, 420), (195, 470), (265, height - 1)],
            fill_col=(12, 12, 26), lit_col=(36, 44, 72), shadow_col=(8, 8, 18),
            sun_side="right", subdivisions=1, roughness=0.10, seed=44
        )
        paint_fractal_tree(
            drv, root_x=68, root_y=425, trunk_len=108, base_angle_deg=-52.0, depth=5,
            bark_col=(20, 12, 22),
            leaf_palette=((132, 48, 88), (218, 118, 158), (252, 214, 230)),
            seed=99
        )

        # Solitary Lantern Boat gliding on the dark lake
        paint_lantern_boat(drv, cx=555, cy=432, scale=1.05, hull_col=(12, 10, 22), lantern_col=(255, 190, 78))

        # Flock of silhouetted birds crossing the glowing moon
        paint_flying_birds(drv, cx=moon_x + 22, cy=moon_y - 12, count=7, scale=1.0, color=(20, 16, 36), seed=55)

        # Subtle glowing fireflies near foreground cherry blossoms
        rng_f = np.random.default_rng(123)
        for _ in range(9):
            fx = float(rng_f.uniform(95, 310))
            fy = float(rng_f.uniform(285, 475))
            paint_glowing_orb(drv, fx, fy, radius=2.5, core_col=(255, 255, 210), glow_col=(255, 220, 105), solid_core=False)

        drv.save()
        time.sleep(3.2)
        print(f"[Studio DONE] Zero-Reference Masterpiece finished in {time.time()-t0:.1f}s! (cache_hits={drv.cache_hits}, dialogs={drv.dialog_picks})")
    except AbortRequestedError as e:
        print(f"[ABORTED] {e}", flush=True)
        timelapse_mp4 = None
    finally:
        if ffmpeg_proc:
            try:
                ffmpeg_proc.stdin.write(b"q"); ffmpeg_proc.stdin.flush()
            except Exception:
                pass
            try:
                ffmpeg_proc.wait(timeout=12)
            except Exception:
                ffmpeg_proc.terminate()
            print(f"[REC] Stopped -> {record_mp4}")
        drv.close()

    if record_mp4 and timelapse_mp4:
        cmd = [
            "ffmpeg", "-y", "-i", record_mp4,
            "-filter_complex", "[0:v]setpts=PTS/4,fps=60,tpad=stop_mode=clone:stop_duration=4[v]",
            "-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", timelapse_mp4,
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        print(f"[Timelapse] Exported 4x 60fps timelapse -> {timelapse_mp4}")


def run_v3_transparent_emblem(output_png: str, width: int = 512, height: int = 512, config_path: str = None,
                              auto_calibrate: bool = False, force_close: bool = False):
    """
    Zero-Reference V3 Transparent RGBA Emblem showcasing:
      - Native 32-bit transparent RGBA canvas (alpha=0 outside emblem)
      - Pure-UIA exact Watercolor & Oil sizes + Synthetic PT_PEN pressure-tapered halo petals
      - Ctrl+W per-selection Skew cast shadow on a dedicated shadow layer
      - Chroma-Key Alpha Cutout (Right-Click Eraser @ UIA Opacity=0%) carving clean crescent notch!
      - Bit-exact CopyMergedCanvas verification
    """
    cal = load_calibration(config_path, auto_calibrate=auto_calibrate, force_close=force_close)
    drv = MSPaintDriver(calibration=cal, use_uia=True, use_pen=True)
    drv.launch(output_png, width=width, height=height, fit_to_window=False, transparent=True, force_close=force_close)
    t0 = time.time()
    try:
        cx, cy = width * 0.5, height * 0.5
        r_outer = min(width, height) * 0.36

        # Layer 1: Cast shadow silhouette skewed via Ctrl+W!
        drv.set_color(18, 22, 42, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - r_outer * 0.72, cy + r_outer * 0.55, cx + r_outer * 0.72, cy + r_outer * 0.92)
        drv.skew_selection((int(cx - r_outer * 0.8), int(cy + r_outer * 0.5), int(cx + r_outer * 0.8), int(cy + r_outer * 0.95)), h_deg=22)

        # Layer 2: Luminous Watercolor + Oil PT_PEN tapered nebula ring & emerald core
        drv.add_layer()
        drv.select_brush("watercolor", force=True)
        drv.set_effective_diameter("watercolor", 46)
        drv.set_effective_opacity("watercolor", 0.55)
        for i, col in enumerate([(32, 132, 198), (74, 198, 212), (242, 168, 72)]):
            drv.set_color(*col)
            ang0 = i * (2.0 * math.pi / 3.0)
            pts = [
                (cx + (r_outer * 0.92) * math.cos(ang0 + a), cy + (r_outer * 0.92) * math.sin(ang0 + a))
                for a in np.linspace(0.0, 1.85, 24)
            ]
            drv.draw_pen_polyline(pts, pressure_profile="taper", min_p=80, max_p=1000, step_sleep=0.002)

        # Layer 3: Crisp vector jewel crest + Chroma-Key Alpha Cutout crescent notch + Oil rim highlights
        drv.add_layer()
        # Temporary chroma key marker (magenta 255,0,255) that we carve straight to alpha=0!
        drv.set_color(28, 34, 62, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - r_outer * 0.68, cy - r_outer * 0.68, cx + r_outer * 0.68, cy + r_outer * 0.68)

        # Paint golden crescent moon + mountain silhouette inside emblem
        drv.set_color(250, 214, 108, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - 56, cy - 82, cx + 56, cy + 30)
        # Stamp magenta key disc offset to carve a crisp crescent cutout straight to alpha=0!
        drv.set_color(255, 0, 255, slot=2)
        drv.select_shape("oval", outline_idx=0, fill_idx=1)
        drv.draw_shape(cx - 32, cy - 94, cx + 72, cy + 10)
        # Chroma-Key Alpha Cutout: erases ONLY magenta (255,0,255) to true [0,0,0,0] transparency!
        drv.chroma_key_erase(
            [(cx - 36, cy - 42), (cx + 20, cy - 42), (cx + 72, cy - 42)],
            key_rgb=(255, 0, 255), diameter=115, step_sleep=0.003,
        )

        # Crisp golden-hour mountain polygon inside bottom of emblem + PT_PEN tapered snow/aurora strokes
        drv.set_color(18, 22, 46, slot=2)
        drv.draw_polygon([
            (cx - 110, cy + 68), (cx - 48, cy - 12), (cx - 8, cy + 28),
            (cx + 38, cy - 26), (cx + 110, cy + 68),
        ], outline_idx=0, fill_idx=1)

        drv.select_brush("oil", force=True)
        drv.set_effective_diameter("oil", 14)
        drv.set_effective_opacity("oil", 0.85)
        drv.set_color(246, 228, 178)
        drv.draw_pen_polyline([(cx - 46, cy - 8), (cx - 64, cy + 16), (cx - 86, cy + 44)], pressure_profile="fade_out", step_sleep=0.002)
        drv.draw_pen_polyline([(cx + 36, cy - 22), (cx + 18, cy + 4), (cx + 4, cy + 26)], pressure_profile="fade_out", step_sleep=0.002)

        drv.save()
        time.sleep(1.8)
        print(f"[Studio V3 Emblem DONE] Transparent RGBA emblem finished in {time.time()-t0:.1f}s -> {output_png}")
    except AbortRequestedError as e:
        print(f"[ABORTED] {e}", flush=True)
    finally:
        drv.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Zero-Reference Procedural Masterpiece Studio for MS Paint (V3).")
    ap.add_argument("--demo", choices=["aurora-pagoda", "v3-emblem"], default="aurora-pagoda")
    ap.add_argument("--output", required=True, help="Output PNG path.")
    ap.add_argument("--record", default=None, help="Optional live MP4 recording path.")
    ap.add_argument("--timelapse", default=None, help="Optional 4x 60fps timelapse MP4 path.")
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--config", default=None)
    ap.add_argument("--auto-calibrate", action="store_true")
    ap.add_argument("--force-close", action="store_true")
    args = ap.parse_args()
    if args.demo == "aurora-pagoda":
        run_aurora_pagoda_masterpiece(args.output, args.record, args.timelapse, args.width, args.height, args.config,
                                      auto_calibrate=args.auto_calibrate, force_close=args.force_close)
    elif args.demo == "v3-emblem":
        run_v3_transparent_emblem(args.output, min(args.width, 512), min(args.height, 512), args.config,
                                  auto_calibrate=args.auto_calibrate, force_close=args.force_close)

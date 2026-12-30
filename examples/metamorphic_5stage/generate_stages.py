"""
Pure-Math 2x-Supersampled 5-Stage Metamorphic Masterpiece Synthesizer (V2 Gallery Polish)
(100% pure code: NumPy + OpenCV — ZERO external images, ZERO AI image generators!)

Every stage is mathematically aligned on the exact same canvas geometry (cx=0.5, cy=0.5)
so that painting Stage 1 -> 2 -> 3 -> 4 -> 5 sequentially on ONE live MS Paint canvas
recontextualizes prior strokes into a completely different painting at every step:

  Stage 1: Golden Sunset Over a Calm Ocean
  Stage 2: Bioluminescent Jellyfish in the Deep Abyss
  Stage 3: Enchanted Golden Spirit Tree Under a Starry Midnight Sky
  Stage 4: Floating Crystal Terrarium Planet in Deep Space
  Stage 5: The Eye of the World (Chiaroscuro Oil Masterpiece holding the entire world in its iris!)
"""

import argparse
import math
import sys
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

REPO_SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"
if str(REPO_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(REPO_SCRIPTS))

from math_worlds import fbm2


def smoothstep(edge0, edge1, x):
    t = np.clip((x - edge0) / np.maximum(edge1 - edge0, 1e-6), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def to_u8(img_f: np.ndarray) -> np.ndarray:
    return np.clip(np.round(np.nan_to_num(img_f, nan=0.0) * 255.0), 0, 255).astype(np.uint8)


def _draw_tapered_stroke(canvas: np.ndarray, pts, color_rgb, w_start: float, w_end: float,
                         alpha: float = 1.0, glow_col=None, glow_mult: float = 0.0,
                         blur_sigma: float = 0.0):
    """Draws a smoothly tapering organic stroke (for branches, roots, tentacles, eyelashes)."""
    n = len(pts)
    if n < 2:
        return
    h, w = canvas.shape[:2]
    mask = np.zeros((h, w), dtype=np.uint8)
    for i in range(n - 1):
        t = i / max(1, n - 2)
        thick = max(1, int(round(w_start * (1.0 - t) + w_end * t)))
        p1 = (int(round(pts[i][0])), int(round(pts[i][1])))
        p2 = (int(round(pts[i + 1][0])), int(round(pts[i + 1][1])))
        cv2.line(mask, p1, p2, 255, thick, cv2.LINE_AA)
    mf = mask.astype(np.float32) / 255.0
    if blur_sigma > 0.0:
        mf = cv2.GaussianBlur(mf, (0, 0), blur_sigma)
    if glow_col is not None and glow_mult > 0.0:
        g = cv2.GaussianBlur(mf, (0, 0), max(2.0, w_start * 1.4))
        gc = np.array(glow_col, dtype=np.float32)[None, None, :]
        canvas[:] = np.clip(canvas + gc * (g * glow_mult)[..., None], 0.0, 1.0)
    a = mf * alpha
    col = np.array(color_rgb, dtype=np.float32)[None, None, :]
    canvas[:] = canvas * (1.0 - a[..., None]) + col * a[..., None]


def _render_stars_and_fireflies(img: np.ndarray, H: int, W: int, mask_allow: np.ndarray = None,
                                n_stars: int = 240, seed: int = 42, warm_ratio: float = 0.25):
    rng = np.random.default_rng(seed)
    for _ in range(n_stars):
        sx = int(rng.integers(6, W - 6))
        sy = int(rng.integers(6, H - 6))
        if mask_allow is not None and mask_allow[sy, sx] < 0.15:
            continue
        vis = 1.0 if mask_allow is None else float(mask_allow[sy, sx])
        r = float(rng.choice([1.2, 1.6, 2.2, 3.0], p=[0.52, 0.28, 0.14, 0.06])) * (H / 944.0)
        bright = float(rng.uniform(0.45, 1.0)) * vis
        col = np.array([1.0, 0.86, 0.56], np.float32) if rng.random() < warm_ratio else np.array([0.84, 0.92, 1.0], np.float32)
        rad = max(2, int(round(r * 3.2)))
        y0, y1 = max(0, sy - rad), min(H, sy + rad + 1)
        x0, x1 = max(0, sx - rad), min(W, sx + rad + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = np.sqrt((xx - sx) ** 2 + (yy - sy) ** 2)
        core = np.exp(-(d / max(0.8, r)) ** 2)
        halo = np.exp(-(d / max(2.2, r * 2.6)) ** 2) * 0.35
        img[y0:y1, x0:x1] = np.clip(img[y0:y1, x0:x1] + col[None, None, :] * (bright * (core + halo))[..., None], 0.0, 1.0)


# ==============================================================================
# STAGE 1: GOLDEN SUNSET OVER A CALM OCEAN
# ==============================================================================
def render_stage1_sunset(W: int, H: int, seed: int = 42) -> np.ndarray:
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect

    hor = 0.505
    sun_x, sun_y = 0.50, 0.415
    sun_r = 0.165
    d_sun = np.sqrt(((X - sun_x) * aspect) ** 2 + (Y - sun_y) ** 2)

    # --- SKY (y <= hor) ---
    t_sky = np.clip((hor - Y) / hor, 0.0, 1.0)
    c_hor = np.array([0.99, 0.60, 0.28], np.float32)
    c_cor = np.array([0.84, 0.34, 0.38], np.float32)
    c_vio = np.array([0.24, 0.18, 0.42], np.float32)
    c_zen = np.array([0.05, 0.09, 0.24], np.float32)

    w1 = smoothstep(0.0, 0.26, t_sky)
    w2 = smoothstep(0.22, 0.62, t_sky)
    w3 = smoothstep(0.55, 1.00, t_sky)
    sky = c_hor * (1 - w1)[..., None] + c_cor * w1[..., None]
    sky = sky * (1 - w2)[..., None] + c_vio * w2[..., None]
    sky = sky * (1 - w3)[..., None] + c_zen * w3[..., None]

    sky += np.exp(-d_sun * 2.5)[..., None] * np.array([0.52, 0.28, 0.08], np.float32)
    sky += np.exp(-d_sun * 6.5)[..., None] * np.array([0.55, 0.40, 0.16], np.float32)

    sun_disc = 1.0 - smoothstep(sun_r - 0.012, sun_r + 0.014, d_sun)
    sun_core_grad = np.clip(1.0 - d_sun / (sun_r * 1.05), 0.0, 1.0)
    sun_col = (
        np.array([1.00, 0.72, 0.28], np.float32) * (1 - sun_core_grad)[..., None]
        + np.array([1.00, 0.96, 0.78], np.float32) * (sun_core_grad ** 0.75)[..., None]
    )
    sun_band = smoothstep(0.45, 0.505, Y) * 0.28
    sun_col = sun_col * (1 - sun_band)[..., None] + np.array([0.96, 0.45, 0.20], np.float32) * sun_band[..., None]
    sky = sky * (1 - sun_disc)[..., None] + sun_col * sun_disc[..., None]

    # Painterly horizontal sunset cloud bands
    n_c = fbm2(X * 4.2 + 1.3, Y * 11.0 + 0.5, octaves=5, seed=seed + 11)
    n_c2 = fbm2(X * 8.5 + 3.1, Y * 18.0 + 2.2, octaves=4, seed=seed + 19)
    cloud_env = smoothstep(0.06, 0.24, t_sky) * (1.0 - smoothstep(0.68, 0.96, t_sky))
    sun_clear = smoothstep(sun_r * 0.72, sun_r * 1.45, d_sun)
    c_dens = np.clip((n_c * 0.75 + n_c2 * 0.25 - 0.44) * 3.1 * cloud_env * (0.35 + 0.65 * sun_clear), 0.0, 0.88)
    lit_c = np.exp(-d_sun * 2.1) * (1.0 - 0.55 * t_sky)
    c_dark = np.array([0.16, 0.14, 0.30], np.float32)
    c_mid = np.array([0.62, 0.28, 0.36], np.float32)
    c_gold = np.array([1.00, 0.74, 0.38], np.float32)
    cloud_rgb = c_dark * (1 - smoothstep(0.08, 0.45, lit_c))[..., None] + c_mid * smoothstep(0.08, 0.45, lit_c)[..., None]
    cloud_rgb = cloud_rgb * (1 - smoothstep(0.40, 0.85, lit_c))[..., None] + c_gold * smoothstep(0.40, 0.85, lit_c)[..., None]
    sky = sky * (1 - c_dens)[..., None] + cloud_rgb * c_dens[..., None]

    # --- OCEAN (y > hor) ---
    depth = np.clip((Y - hor) / (1.0 - hor), 0.0, 1.0)
    z_persp = 1.0 / (depth + 0.065)
    w_n1 = fbm2(DX * (2.6 + z_persp * 0.55) + 0.7, z_persp * 1.85, octaves=5, seed=seed + 31)
    w_n2 = fbm2(DX * (7.0 + z_persp * 1.1) - 1.4, z_persp * 4.2, octaves=4, seed=seed + 47)
    wave_slope = (w_n1 - 0.5) * 0.65 + (w_n2 - 0.5) * 0.35

    sea_far = np.array([0.08, 0.16, 0.30], np.float32)
    sea_mid = np.array([0.05, 0.13, 0.25], np.float32)
    sea_near = np.array([0.03, 0.07, 0.16], np.float32)
    sea = sea_far * (1 - smoothstep(0.0, 0.45, depth))[..., None] + sea_mid * smoothstep(0.0, 0.45, depth)[..., None]
    sea = sea * (1 - smoothstep(0.40, 1.0, depth))[..., None] + sea_near * smoothstep(0.40, 1.0, depth)[..., None]

    hor_refl = np.exp(-depth * 4.2) * np.exp(-np.abs(DX) * 1.35)
    sea += hor_refl[..., None] * np.array([0.38, 0.20, 0.18], np.float32)
    crest = np.clip(wave_slope * 2.2, 0.0, 1.0) * (0.25 + 0.55 * (1 - depth))
    sea += crest[..., None] * np.array([0.08, 0.18, 0.26], np.float32)

    refl_w = 0.155 * (1.0 - 0.35 * depth) + 0.035 * np.sin(depth * 9.0)
    x_dist_w = np.abs(DX + wave_slope * 0.065)
    col_env = np.exp(-(x_dist_w / np.maximum(refl_w, 0.02)) ** 2.2) * (1.0 - smoothstep(0.76, 0.98, depth))
    ripple_bars = 0.5 + 0.5 * np.sin(z_persp * 11.5 + w_n1 * 8.0)
    sparkle = smoothstep(0.32, 0.88, ripple_bars + wave_slope * 0.85)
    core_w = 0.075 * (1.0 - 0.25 * depth)
    core_env = np.exp(-(x_dist_w / core_w) ** 2.0) * (1.0 - smoothstep(0.72, 0.95, depth))

    sea += (col_env * (0.38 + 0.62 * sparkle))[..., None] * np.array([0.85, 0.44, 0.16], np.float32)
    sea += (core_env * (0.45 + 0.55 * sparkle))[..., None] * np.array([0.92, 0.76, 0.36], np.float32)

    is_sea = smoothstep(hor - 0.004, hor + 0.004, Y)
    img = sky * (1 - is_sea)[..., None] + sea * is_sea[..., None]
    img += (np.exp(-((Y - hor) / 0.022) ** 2) * np.exp(-(DX / 0.55) ** 2) * 0.22)[..., None] * np.array([1.0, 0.68, 0.36], np.float32)
    return np.clip(img, 0.0, 1.0)


# ==============================================================================
# STAGE 2: BIOLUMINESCENT JELLYFISH IN THE DEEP ABYSS
# ==============================================================================
def render_stage2_jellyfish(W: int, H: int, seed: int = 42) -> np.ndarray:
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect
    DY = Y - 0.50

    r_top = np.sqrt((DX * 0.85) ** 2 + (Y * 1.15) ** 2)
    bg_top = np.array([0.07, 0.28, 0.44], np.float32)
    bg_mid = np.array([0.04, 0.13, 0.29], np.float32)
    bg_deep = np.array([0.02, 0.05, 0.15], np.float32)
    img = bg_top * np.exp(-r_top * 1.85)[..., None] + bg_mid * (1.0 - np.exp(-r_top * 1.85))[..., None]
    img = img * (1 - smoothstep(0.35, 0.95, Y))[..., None] + bg_deep * smoothstep(0.35, 0.95, Y)[..., None]

    ang_ray = np.arctan2(Y + 0.35, DX)
    rays = (0.5 + 0.5 * np.sin(ang_ray * 19.0 + 0.4)) ** 3 * (0.5 + 0.5 * np.cos(ang_ray * 11.0 - 0.8))
    ray_fade = np.exp(-Y * 1.8) * np.exp(-(DX / 0.65) ** 2)
    img += (rays * ray_fade * 0.22)[..., None] * np.array([0.32, 0.78, 0.88], np.float32)

    abyss_n = fbm2(DX * 2.5 + 2.0, Y * 2.5 + 1.0, octaves=4, seed=seed + 60)
    img += ((abyss_n - 0.45) * 0.08 * np.exp(-np.sqrt(DX ** 2 + DY ** 2) * 0.9))[..., None] * np.array([0.15, 0.48, 0.62], np.float32)

    d_aura = np.sqrt((DX * 0.92) ** 2 + ((Y - 0.44) * 1.05) ** 2)
    img += np.exp(-d_aura * 3.1)[..., None] * np.array([0.32, 0.22, 0.16], np.float32)
    img += np.exp(-d_aura * 5.8)[..., None] * np.array([0.28, 0.16, 0.10], np.float32)

    tentacle_specs = [
        (-0.155, 0.495, 0.86, 0.032, 4.8, 0.4, (0.42, 0.86, 0.92), 2.8, 0.52),
        (-0.125, 0.500, 0.91, 0.042, 5.5, 1.3, (0.98, 0.66, 0.34), 3.2, 0.65),
        (-0.095, 0.505, 0.93, 0.038, 6.2, 2.1, (0.95, 0.52, 0.42), 3.0, 0.62),
        (-0.068, 0.505, 0.89, 0.028, 5.0, 0.9, (0.55, 0.90, 0.94), 2.5, 0.55),
        (0.068,  0.505, 0.90, 0.030, 5.2, 2.6, (0.55, 0.90, 0.94), 2.5, 0.55),
        (0.096,  0.505, 0.93, 0.040, 6.0, 0.2, (0.95, 0.54, 0.42), 3.0, 0.62),
        (0.128,  0.500, 0.91, 0.042, 5.4, 1.8, (0.98, 0.68, 0.36), 3.2, 0.65),
        (0.158,  0.495, 0.85, 0.034, 4.6, 2.9, (0.42, 0.86, 0.92), 2.8, 0.52),
        (-0.182, 0.488, 0.80, 0.036, 4.2, 1.1, (0.38, 0.82, 0.90), 2.2, 0.45),
        (0.184,  0.488, 0.81, 0.036, 4.4, 2.4, (0.38, 0.82, 0.90), 2.2, 0.45),
    ]
    sc = H / 944.0
    for dx0, y0, y1, amp, freq, ph, col, w0, alp in tentacle_specs:
        ts = np.linspace(0.0, 1.0, 48)
        pts = []
        for t in ts:
            yy = y0 + (y1 - y0) * t
            sway = math.sin(t * freq + ph) * amp * (0.25 + 0.95 * t) + math.sin(t * 2.1 + ph) * 0.015 * t
            xx = 0.50 + (dx0 * (1.0 - 0.12 * t) + sway) / aspect
            pts.append((xx * W, yy * H))
        _draw_tapered_stroke(img, pts, col, w0 * sc, 1.0, alpha=alp, glow_col=col, glow_mult=0.14)

    arm_specs = [
        (-0.052, 0.47, 0.89, 0.034, 6.4, 0.3, (1.00, 0.64, 0.30), (1.00, 0.90, 0.58), 16.0),
        (-0.020, 0.47, 0.92, 0.026, 7.2, 1.6, (0.98, 0.52, 0.36), (1.00, 0.86, 0.52), 18.0),
        (0.004,  0.47, 0.94, 0.024, 6.8, 2.8, (1.00, 0.72, 0.32), (1.00, 0.95, 0.74), 20.0),
        (0.028,  0.47, 0.91, 0.028, 7.0, 0.9, (0.96, 0.50, 0.38), (1.00, 0.86, 0.52), 18.0),
        (0.055,  0.47, 0.88, 0.035, 6.2, 2.1, (1.00, 0.64, 0.30), (1.00, 0.90, 0.58), 15.0),
    ]
    for dx0, y0, y1, amp, freq, ph, col_outer, col_core, width0 in arm_specs:
        ts = np.linspace(0.0, 1.0, 64)
        pts_c, pts_l, pts_r = [], [], []
        for t in ts:
            yy = y0 + (y1 - y0) * t
            sway = math.sin(t * freq + ph) * amp * (0.2 + 0.85 * t)
            ruff = math.sin(t * 24.0 + ph) * 0.011 * (1.0 - 0.5 * t)
            cx_n = 0.50 + (dx0 * (1.0 - 0.15 * t) + sway) / aspect
            pts_c.append((cx_n * W, yy * H))
            pts_l.append(((cx_n - (0.010 * (1 - 0.6 * t) + ruff) / aspect) * W, yy * H))
            pts_r.append(((cx_n + (0.010 * (1 - 0.6 * t) - ruff) / aspect) * W, yy * H))
        _draw_tapered_stroke(img, pts_c, col_outer, width0 * sc, 2.5 * sc, alpha=0.55, glow_col=col_outer, glow_mult=0.18)
        _draw_tapered_stroke(img, pts_l, col_core, 4.5 * sc, 1.2 * sc, alpha=0.72)
        _draw_tapered_stroke(img, pts_r, col_core, 4.5 * sc, 1.2 * sc, alpha=0.72)
        _draw_tapered_stroke(img, pts_c, col_core, width0 * 0.38 * sc, 1.4 * sc, alpha=0.82)

    bell_cy = 0.455
    bell_rx = 0.238
    bell_ry = 0.252
    u_bell = DX / bell_rx
    v_bell = (bell_cy - Y) / bell_ry
    scallop = 0.022 * np.sin(u_bell * math.pi * 6.5) + 0.010 * np.cos(u_bell * math.pi * 13.0)
    skirt_y = 0.500 - 0.032 * (u_bell ** 2) + scallop * np.clip(1.0 - np.abs(u_bell) * 0.85, 0.0, 1.0)

    dome_r = np.sqrt((u_bell * (1.0 + 0.08 * np.maximum(0.0, -v_bell))) ** 2 + (np.maximum(v_bell, 0.0)) ** 2)
    in_dome = (1.0 - smoothstep(0.955, 1.015, dome_r)) * (1.0 - smoothstep(skirt_y - 0.008, skirt_y + 0.008, Y))
    side_clip = 1.0 - smoothstep(0.96, 1.02, np.abs(u_bell) + np.maximum(0.0, Y - bell_cy) * 0.55)
    bell_mask = in_dome * side_clip

    fresnel = smoothstep(0.52, 0.99, dome_r) ** 1.4
    inner_core = np.exp(-((u_bell / 0.55) ** 2 + ((v_bell - 0.22) / 0.45) ** 2))
    theta_b = np.arctan2(u_bell, np.maximum(0.05, 1.08 - v_bell))
    ribs = (0.5 + 0.5 * np.cos(theta_b * 16.0)) ** 5 * smoothstep(0.18, 0.85, dome_r)
    spots_n = fbm2(u_bell * 9.5 + 3.0, v_bell * 9.5 + 1.5, octaves=4, seed=seed + 77)
    spots = smoothstep(0.62, 0.80, spots_n) * (1.0 - 0.4 * fresnel)

    c_core = np.array([1.00, 0.93, 0.68], np.float32)
    c_amber = np.array([0.99, 0.58, 0.24], np.float32)
    c_coral = np.array([0.86, 0.28, 0.44], np.float32)
    c_cyan_rim = np.array([0.48, 0.94, 0.98], np.float32)

    bell_rgb = (
        c_coral * (1.0 - smoothstep(0.15, 0.72, inner_core + 0.35 * (1 - fresnel)))[..., None]
        + c_amber * smoothstep(0.15, 0.72, inner_core + 0.35 * (1 - fresnel))[..., None]
    )
    bell_rgb = bell_rgb * (1 - inner_core * 0.85)[..., None] + c_core * (inner_core * 0.85)[..., None]
    bell_rgb = np.clip(bell_rgb + ribs[..., None] * np.array([0.38, 0.30, 0.16], np.float32), 0.0, 1.0)
    bell_rgb = np.clip(bell_rgb + spots[..., None] * np.array([0.34, 0.26, 0.14], np.float32), 0.0, 1.0)
    rim_mix = np.clip(fresnel * 0.78, 0.0, 0.85)
    bell_rgb = bell_rgb * (1 - rim_mix)[..., None] + c_cyan_rim * rim_mix[..., None]
    fringe = np.exp(-((Y - skirt_y) / 0.014) ** 2) * side_clip
    bell_rgb = np.clip(bell_rgb + fringe[..., None] * np.array([0.45, 0.72, 0.78], np.float32), 0.0, 1.0)

    bell_alpha = np.clip(bell_mask * (0.64 + 0.32 * fresnel + 0.22 * inner_core), 0.0, 0.96)
    img = img * (1 - bell_alpha)[..., None] + bell_rgb * bell_alpha[..., None]
    bell_edge = np.exp(-((dome_r - 0.985) / 0.022) ** 2) * (1.0 - smoothstep(skirt_y - 0.01, skirt_y + 0.015, Y))
    img = np.clip(img + bell_edge[..., None] * np.array([0.38, 0.82, 0.92], np.float32) * 0.65, 0.0, 1.0)

    rng_b = np.random.default_rng(seed + 202)
    for _ in range(44):
        bx = float(rng_b.uniform(0.06, 0.94))
        by = float(rng_b.uniform(0.06, 0.92))
        if math.hypot((bx - 0.5) * aspect, by - 0.42) < 0.22:
            continue
        br = float(rng_b.uniform(0.005, 0.019))
        px, py = int(bx * W), int(by * H)
        rp = max(3, int(br * H))
        y0, y1 = max(0, py - rp - 3), min(H, py + rp + 4)
        x0, x1 = max(0, px - rp - 3), min(W, px + rp + 4)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        rr = np.sqrt((xx - px) ** 2 + (yy - py) ** 2) / max(1.0, float(rp))
        ring = np.exp(-((rr - 0.88) / 0.16) ** 2) * 0.55
        fill = (1.0 - smoothstep(0.85, 1.05, rr)) * 0.14
        sp_d = np.sqrt((xx - (px - rp * 0.34)) ** 2 + (yy - (py - rp * 0.34)) ** 2) / max(1.0, rp * 0.28)
        spec = np.exp(-(sp_d ** 2)) * 0.85
        bcol = np.array([0.65, 0.94, 1.00], np.float32)
        img[y0:y1, x0:x1] = np.clip(img[y0:y1, x0:x1] + bcol[None, None, :] * (ring + fill)[..., None] + spec[..., None], 0.0, 1.0)

    _render_stars_and_fireflies(img, H, W, n_stars=130, seed=seed + 303, warm_ratio=0.40)
    return np.clip(img, 0.0, 1.0)


# ==============================================================================
# SHARED ORGANIC SACRED SPIRIT TREE (Ghibli / Shinkai Painterly Organic Foliage & Gnarled Roots!)
# ==============================================================================
def _build_spirit_tree_elements(W: int, H: int, seed: int = 42):
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect
    sc = H / 944.0

    # Organic, slightly asymmetric umbrella canopy with multi-scale leaf-cluster noise (NO lumpy puffballs!)
    wx = fbm2(DX * 5.2 + 2.1, Y * 5.2 + 0.9, octaves=4, seed=seed + 401) * 0.055
    wy = fbm2(DX * 5.2 - 1.3, Y * 5.2 + 3.4, octaves=4, seed=seed + 405) * 0.048
    n_med = fbm2((DX + wx) * 10.5 + 1.2, (Y + wy) * 10.5 + 0.7, octaves=5, seed=seed + 411)
    n_leaf = fbm2(DX * 28.0 - 1.1, Y * 28.0 + 2.4, octaves=4, seed=seed + 423)

    # 13 naturally varied organic canopy bough domes forming a graceful sweeping sacred tree silhouette
    clusters = [
        (0.00,  0.295, 0.165, 0.125),
        (-0.085, 0.255, 0.125, 0.095),
        (0.090,  0.265, 0.120, 0.095),
        (-0.155, 0.345, 0.128, 0.100),
        (0.160,  0.340, 0.124, 0.098),
        (-0.225, 0.420, 0.105, 0.075),
        (0.220,  0.415, 0.108, 0.078),
        (-0.055, 0.385, 0.135, 0.090),
        (0.065,  0.380, 0.130, 0.088),
        (-0.125, 0.455, 0.095, 0.065),
        (0.130,  0.452, 0.095, 0.065),
        (0.010,  0.215, 0.105, 0.072),
    ]
    can_field = np.zeros((H, W), dtype=np.float32)
    for ccx, ccy, crx, cry in clusters:
        d2 = ((DX + wx * 0.65 - ccx) / crx) ** 2 + ((Y + wy * 0.65 - ccy) / cry) ** 2
        can_field = np.maximum(can_field, np.clip(1.0 - d2, 0.0, 1.0))

    # Crisp leaf-stippled canopy silhouette with delicate dappled light holes!
    leaf_density = np.clip((can_field + (n_med - 0.48) * 0.42 + (n_leaf - 0.50) * 0.28 - 0.18) * 3.4, 0.0, 1.0)
    # Soft backlit lace openings near the outer rim & lower branch forks
    dapple = smoothstep(0.68, 0.86, n_leaf) * smoothstep(0.18, 0.55, 1.0 - can_field) * 0.45
    fork_gap = np.exp(-((DX / 0.062) ** 2 + ((Y - 0.475) / 0.058) ** 2))
    canopy_alpha = np.clip((leaf_density - dapple) * (1.0 - 0.45 * fork_gap), 0.0, 1.0)

    # Rich painterly 4-stop foliage shading: deep twilight plum underside -> crimson-amber -> radiant gold -> luminous tips!
    d_heart = np.sqrt((DX * 0.85) ** 2 + ((Y - 0.34) * 1.10) ** 2)
    top_light = 1.0 - smoothstep(0.19, 0.49, Y)
    leaf_lit = np.clip(
        0.46 * np.exp(-d_heart * 2.5)
        + 0.36 * top_light
        + (n_leaf - 0.46) * 0.52
        + (n_med - 0.48) * 0.38,
        0.0, 1.0
    )
    c_sh = np.array([0.28, 0.10, 0.20], np.float32)
    c_cor = np.array([0.84, 0.33, 0.19], np.float32)
    c_gld = np.array([0.99, 0.68, 0.24], np.float32)
    c_hi = np.array([1.00, 0.94, 0.68], np.float32)

    wa = smoothstep(0.16, 0.46, leaf_lit)
    wb = smoothstep(0.42, 0.72, leaf_lit)
    wc = smoothstep(0.70, 0.94, leaf_lit)
    canopy_rgb = c_sh * (1 - wa)[..., None] + c_cor * wa[..., None]
    canopy_rgb = canopy_rgb * (1 - wb)[..., None] + c_gld * wb[..., None]
    canopy_rgb = canopy_rgb * (1 - wc)[..., None] + c_hi * wc[..., None]

    # Curved mossy emerald-gold hillside base (fits cleanly inside r <= 0.368!)
    hill_n = fbm2(DX * 6.0 + 1.0, np.ones_like(DX) * 2.3, octaves=4, seed=seed + 455) * 0.014
    hill_y_inner = 0.742 + 0.40 * (DX ** 2) + hill_n
    hill_mask_inner = smoothstep(hill_y_inner - 0.008, hill_y_inner + 0.008, Y)

    grass_glow = np.exp(-((DX / 0.21) ** 2)) * np.exp(-np.maximum(0.0, Y - hill_y_inner) * 12.0)
    grass_tex = fbm2(DX * 24.0, Y * 28.0, octaves=4, seed=seed + 466)
    c_hill_dark = np.array([0.04, 0.08, 0.14], np.float32)
    c_hill_moss = np.array([0.08, 0.24, 0.27], np.float32)
    c_hill_gold = np.array([0.58, 0.45, 0.20], np.float32)
    hill_rgb = (
        c_hill_dark * (1.0 - grass_glow * 0.78)[..., None]
        + c_hill_moss * (grass_glow * 0.78)[..., None]
        + c_hill_gold * (grass_glow * (0.30 + 0.70 * grass_tex) * 0.58)[..., None]
    )

    return dict(
        canopy_alpha=canopy_alpha,
        canopy_rgb=canopy_rgb,
        hill_y_inner=hill_y_inner,
        hill_mask_inner=hill_mask_inner,
        hill_rgb=hill_rgb,
        sc=sc,
    )


def _catmull_rom_sample(ctrl_pts, n_per_seg: int = 8):
    """Smooth cubic spline interpolation so tree boughs & roots flow organically with zero jagged kinks."""
    pts = [ctrl_pts[0]] + list(ctrl_pts) + [ctrl_pts[-1]]
    out = []
    for i in range(1, len(pts) - 2):
        p0, p1, p2, p3 = [np.array(p, dtype=np.float32) for p in pts[i - 1:i + 3]]
        for k in range(n_per_seg):
            t = k / float(n_per_seg)
            t2, t3 = t * t, t * t * t
            pos = 0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((float(pos[0]), float(pos[1])))
    out.append(ctrl_pts[-1])
    return out


def _paint_tree_trunk_and_vines(img: np.ndarray, W: int, H: int, seed: int = 42):
    aspect = W / H
    sc = H / 944.0

    # 1) Delicate, naturally swaying golden weeping-willow strands with tiny glowing leaf beads!
    rng_v = np.random.default_rng(seed + 511)
    vine_specs = [
        (-0.228, 0.445, 0.655, 0.016, 4.2, 0.4),
        (-0.192, 0.455, 0.715, 0.020, 4.8, 1.3),
        (-0.152, 0.465, 0.745, 0.018, 5.2, 2.1),
        (-0.112, 0.470, 0.705, 0.015, 4.6, 0.8),
        (-0.078, 0.480, 0.665, 0.012, 4.4, 2.5),
        (0.082,  0.480, 0.675, 0.013, 4.5, 1.1),
        (0.116,  0.470, 0.720, 0.016, 5.0, 2.7),
        (0.156,  0.465, 0.750, 0.020, 5.3, 0.2),
        (0.196,  0.452, 0.705, 0.018, 4.7, 1.8),
        (0.232,  0.442, 0.645, 0.015, 4.3, 2.9),
    ]
    for dx0, y0, y1, amp, freq, ph in vine_specs:
        ts = np.linspace(0.0, 1.0, 34)
        pts = []
        for t in ts:
            yy = y0 + (y1 - y0) * t
            # Gentle wind drift to the right + natural wave
            sway = math.sin(t * freq + ph) * amp * (0.2 + 0.8 * t) + 0.014 * (t ** 1.6)
            xx = 0.50 + (dx0 + sway) / aspect
            pts.append((xx * W, yy * H))
        col = (1.00, 0.82, 0.42)
        _draw_tapered_stroke(img, pts, col, 2.6 * sc, 0.7, alpha=0.58, glow_col=col, glow_mult=0.14)
        # Tiny luminous blossom beads along each weeping strand
        for idx_p in range(4, len(pts) - 2, 5):
            bx, by = int(pts[idx_p][0]), int(pts[idx_p][1])
            if 4 < bx < W - 4 and 4 < by < H - 4:
                r_b = max(2, int(2.6 * sc))
                y0b, y1b = max(0, by - r_b * 2), min(H, by + r_b * 2 + 1)
                x0b, x1b = max(0, bx - r_b * 2), min(W, bx + r_b * 2 + 1)
                yy_b, xx_b = np.mgrid[y0b:y1b, x0b:x1b].astype(np.float32)
                d = np.sqrt((xx_b - bx) ** 2 + (yy_b - by) ** 2)
                img[y0b:y1b, x0b:x1b] = np.clip(
                    img[y0b:y1b, x0b:x1b] + np.array([1.0, 0.90, 0.52], np.float32)[None, None, :] * (np.exp(-(d / r_b) ** 2) * 0.55)[..., None],
                    0.0, 1.0
                )

    # 2) Organic Gnarled Curved Ancient Tree Trunk, Asymmetric Spreading Boughs & Hill-Hugging Roots!
    bark_dark = (0.075, 0.055, 0.095)
    bark_mid = (0.16, 0.10, 0.13)
    bark_rim = (0.72, 0.46, 0.24)

    # Smooth Catmull-Rom curved organic trunk, roots hugging the curved hill, and sinuous asymmetric branches!
    curves = [
        # Main softly S-curved ancient trunk core
        ([(0.502, 0.768), (0.498, 0.695), (0.494, 0.610), (0.498, 0.520), (0.501, 0.430)], 40.0, 22.0),
        # Left twisting trunk strand -> grand sweeping left bough
        ([(0.478, 0.760), (0.486, 0.680), (0.488, 0.585), (0.476, 0.485), (0.442, 0.405), (0.392, 0.355), (0.352, 0.338)], 22.0, 3.0),
        # Right twisting trunk strand -> grand sweeping right bough
        ([(0.524, 0.758), (0.514, 0.675), (0.512, 0.580), (0.524, 0.478), (0.560, 0.398), (0.610, 0.352), (0.646, 0.332)], 21.0, 3.0),
        # Upper-left crown fork
        ([(0.486, 0.485), (0.468, 0.400), (0.448, 0.320), (0.428, 0.258)], 14.0, 2.2),
        # Upper-right crown fork
        ([(0.514, 0.480), (0.534, 0.392), (0.556, 0.315), (0.578, 0.262)], 13.5, 2.2),
        # Central gnarled crown spire + secondary forks
        ([(0.498, 0.465), (0.494, 0.382), (0.506, 0.302), (0.500, 0.235)], 12.0, 2.0),
        ([(0.448, 0.395), (0.422, 0.370), (0.396, 0.315)], 7.0, 1.5),
        ([(0.556, 0.392), (0.582, 0.365), (0.606, 0.308)], 7.0, 1.5),
        # Lower sweeping side limbs
        ([(0.470, 0.460), (0.426, 0.435), (0.382, 0.432), (0.348, 0.448)], 10.0, 1.8),
        ([(0.530, 0.456), (0.574, 0.432), (0.618, 0.430), (0.650, 0.445)], 10.0, 1.8),
        # ORGANIC MOSSY HILL-HUGGING ROOTS (curved softly into the soil, NO straight sticks!)
        ([(0.490, 0.728), (0.468, 0.750), (0.438, 0.768), (0.408, 0.778)], 18.0, 2.5),
        ([(0.512, 0.728), (0.535, 0.752), (0.566, 0.770), (0.596, 0.780)], 18.0, 2.5),
        ([(0.494, 0.742), (0.478, 0.768), (0.458, 0.788)], 13.0, 2.0),
        ([(0.508, 0.742), (0.524, 0.768), (0.544, 0.788)], 13.0, 2.0),
        ([(0.500, 0.748), (0.498, 0.778), (0.494, 0.798)], 11.0, 2.0),
    ]
    for ctrl, w0, w1 in curves:
        sm = _catmull_rom_sample(ctrl, n_per_seg=8)
        pts_px = [(x * W, y * H) for x, y in sm]
        _draw_tapered_stroke(img, pts_px, bark_dark, w0 * sc, w1 * sc, alpha=0.96)
        pts_mid = [(x * W - 1.5 * sc, y * H - 1.2 * sc) for x, y in sm]
        _draw_tapered_stroke(img, pts_mid, bark_mid, max(1.8, w0 * 0.38) * sc, max(1.0, w1 * 0.35) * sc, alpha=0.48)
        # Subtle warm golden firelight rim ONLY on upper trunk/boughs (not harsh spikes on roots!)
        if ctrl[0][1] < 0.735:
            pts_rim = [(x * W - 2.6 * sc, y * H - 1.5 * sc) for x, y in sm[4:-4]]
            if len(pts_rim) >= 2:
                _draw_tapered_stroke(img, pts_rim, bark_rim, max(1.2, w0 * 0.12) * sc, 0.8, alpha=0.38)

    # Floating glowing golden fireflies & drifting petals around the canopy
    rng_f = np.random.default_rng(seed + 505)
    for _ in range(60):
        ang = float(rng_f.uniform(0, 2 * math.pi))
        rad = float(rng_f.uniform(0.11, 0.31))
        fx = int((0.50 + rad * math.cos(ang) / aspect) * W)
        fy = int((0.46 + rad * math.sin(ang) * 0.90) * H)
        if not (4 < fx < W - 4 and 4 < fy < H - 4):
            continue
        r_px = max(2, int(rng_f.uniform(1.8, 4.8) * sc))
        y0, y1 = max(0, fy - r_px * 3), min(H, fy + r_px * 3 + 1)
        x0, x1 = max(0, fx - r_px * 3), min(W, fx + r_px * 3 + 1)
        yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        d = np.sqrt((xx - fx) ** 2 + (yy - fy) ** 2)
        g = np.exp(-(d / max(1.0, r_px * 0.8)) ** 2) + 0.38 * np.exp(-(d / max(2.0, r_px * 2.2)) ** 2)
        img[y0:y1, x0:x1] = np.clip(img[y0:y1, x0:x1] + np.array([1.0, 0.86, 0.44], np.float32)[None, None, :] * (g * 0.68)[..., None], 0.0, 1.0)


# ==============================================================================
# STAGE 3: ENCHANTED GOLDEN SPIRIT TREE UNDER A STARRY MIDNIGHT SKY
# ==============================================================================
def render_stage3_spirit_tree(W: int, H: int, seed: int = 42) -> np.ndarray:
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect
    DY = Y - 0.50

    sky_top = np.array([0.03, 0.05, 0.16], np.float32)
    sky_mid = np.array([0.06, 0.10, 0.25], np.float32)
    sky_low = np.array([0.11, 0.16, 0.30], np.float32)
    img = sky_top * (1 - smoothstep(0.0, 0.55, Y))[..., None] + sky_mid * smoothstep(0.0, 0.55, Y)[..., None]
    img = img * (1 - smoothstep(0.50, 0.88, Y))[..., None] + sky_low * smoothstep(0.50, 0.88, Y)[..., None]

    mw_dist = np.abs(DY + DX * 0.42 + 0.08)
    mw_n = fbm2(DX * 3.5 + 1.1, DY * 3.5 + 2.4, octaves=5, seed=seed + 350)
    mw = np.exp(-(mw_dist / 0.24) ** 2) * smoothstep(0.32, 0.78, mw_n) * (1.0 - smoothstep(0.60, 0.86, Y))
    img += mw[..., None] * np.array([0.12, 0.20, 0.34], np.float32)

    d_tree = np.sqrt((DX * 0.88) ** 2 + ((Y - 0.39) * 1.05) ** 2)
    img += np.exp(-d_tree * 2.7)[..., None] * np.array([0.38, 0.22, 0.10], np.float32)
    img += np.exp(-d_tree * 5.2)[..., None] * np.array([0.34, 0.22, 0.08], np.float32)

    _render_stars_and_fireflies(img, H, W, mask_allow=(Y < 0.76).astype(np.float32), n_stars=250, seed=seed + 303, warm_ratio=0.22)

    far_ridge = 0.705 + 0.045 * np.sin(X * 6.8 + 0.6) - 0.065 * np.exp(-((X - 0.16) / 0.14) ** 2) - 0.075 * np.exp(-((X - 0.84) / 0.15) ** 2)
    far_ridge += (fbm2(X * 8.0, np.ones_like(X) * 1.2, octaves=4, seed=seed + 370) - 0.5) * 0.032
    in_far = smoothstep(far_ridge - 0.006, far_ridge + 0.006, Y)
    img = img * (1 - in_far)[..., None] + np.array([0.04, 0.07, 0.16], np.float32) * in_far[..., None]

    mist = np.exp(-((Y - 0.74) / 0.055) ** 2) * 0.24
    img += mist[..., None] * np.array([0.22, 0.36, 0.46], np.float32)

    tree = _build_spirit_tree_elements(W, H, seed=seed)
    hill_full_y = np.minimum(tree["hill_y_inner"], 0.815 + 0.025 * np.sin(X * 5.2) + (fbm2(X * 9.0, np.ones_like(X) * 3.1, octaves=3, seed=seed + 380) - 0.5) * 0.015)
    hill_full_m = smoothstep(hill_full_y - 0.007, hill_full_y + 0.007, Y)
    img = img * (1 - hill_full_m)[..., None] + tree["hill_rgb"] * hill_full_m[..., None]

    _paint_tree_trunk_and_vines(img, W, H, seed=seed)
    ca = tree["canopy_alpha"]
    img = img * (1 - ca * 0.89)[..., None] + tree["canopy_rgb"] * (ca * 0.89)[..., None]
    sc = tree["sc"]
    for ctrl in [
        [(0.496, 0.505), (0.476, 0.435), (0.442, 0.375)],
        [(0.504, 0.505), (0.524, 0.432), (0.558, 0.372)],
        [(0.500, 0.495), (0.498, 0.422), (0.504, 0.362)],
    ]:
        sm = _catmull_rom_sample(ctrl, n_per_seg=6)
        _draw_tapered_stroke(img, [(x * W, y * H) for x, y in sm], (0.09, 0.06, 0.11), 9.5 * sc, 2.0 * sc, alpha=0.62)

    return np.clip(img, 0.0, 1.0)


# ==============================================================================
# STAGE 4: FLOATING CRYSTAL TERRARIUM PLANET IN DEEP SPACE
# ==============================================================================
def render_stage4_crystal_planet(W: int, H: int, seed: int = 42, include_ring: bool = True) -> np.ndarray:
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect
    DY = Y - 0.50
    R = np.sqrt(DX * DX + DY * DY)
    R_ORB = 0.368

    space = np.zeros((H, W, 3), dtype=np.float32)
    space[:, :] = np.array([0.025, 0.035, 0.095], np.float32)

    n1 = fbm2(DX * 2.4 + 3.2, DY * 3.2 + 1.4, octaves=5, seed=seed + 601)
    n2 = fbm2(DX * 4.8 - 1.5 + n1 * 0.8, DY * 5.2 + 2.1 + n1 * 0.8, octaves=5, seed=seed + 613)
    neb_band = np.exp(-((DY + 0.04 * np.sin(DX * 2.2)) / 0.34) ** 2)
    neb_cyan = smoothstep(0.36, 0.78, n1) * neb_band * smoothstep(R_ORB * 0.85, R_ORB * 1.45, R)
    neb_gold = smoothstep(0.46, 0.84, n2) * np.exp(-(DY / 0.24) ** 2) * smoothstep(R_ORB * 0.90, R_ORB * 1.65, R)
    space += neb_cyan[..., None] * np.array([0.08, 0.24, 0.38], np.float32)
    space += neb_gold[..., None] * np.array([0.28, 0.16, 0.24], np.float32)

    space += np.exp(-np.maximum(0.0, R - R_ORB) * 8.5)[..., None] * np.array([0.16, 0.42, 0.56], np.float32)
    space += np.exp(-np.maximum(0.0, R - R_ORB) * 3.2)[..., None] * np.array([0.12, 0.14, 0.24], np.float32)

    _render_stars_and_fireflies(space, H, W, mask_allow=(R > R_ORB + 0.015).astype(np.float32), n_stars=290, seed=seed + 303, warm_ratio=0.28)

    ring_front = None
    ring_col = np.array([0.96, 0.78, 0.44], np.float32)
    if include_ring:
        ang_tilt = -0.22
        rx_t = DX * math.cos(ang_tilt) - DY * math.sin(ang_tilt)
        ry_t = DX * math.sin(ang_tilt) + DY * math.cos(ang_tilt)
        ring_r = np.sqrt((rx_t / 0.68) ** 2 + (ry_t / 0.145) ** 2)
        ring_n = fbm2(rx_t * 14.0, ry_t * 24.0, octaves=4, seed=seed + 631)
        ring_band = np.exp(-((ring_r - 1.0) / 0.11) ** 2) * (0.45 + 0.55 * ring_n)
        ring_back = ring_band * (ry_t < 0.0).astype(np.float32) * smoothstep(R_ORB - 0.01, R_ORB + 0.015, R)
        ring_front = ring_band * (ry_t >= 0.0).astype(np.float32)
        space = np.clip(space + ring_back[..., None] * ring_col * 0.52, 0.0, 1.0)

    # Interior Enchanted Tree world inside the crystal sphere
    in_t = np.clip((Y - (0.50 - R_ORB)) / (2 * R_ORB), 0.0, 1.0)
    inner = (
        np.array([0.04, 0.08, 0.22], np.float32) * (1 - in_t)[..., None]
        + np.array([0.08, 0.22, 0.34], np.float32) * in_t[..., None]
    )
    d_tree = np.sqrt((DX * 0.90) ** 2 + ((Y - 0.39) * 1.05) ** 2)
    inner += np.exp(-d_tree * 2.8)[..., None] * np.array([0.44, 0.26, 0.11], np.float32)
    inner += np.exp(-d_tree * 5.4)[..., None] * np.array([0.36, 0.22, 0.09], np.float32)
    _render_stars_and_fireflies(inner, H, W, mask_allow=((R < R_ORB - 0.02) & (Y < 0.70)).astype(np.float32), n_stars=95, seed=seed + 303, warm_ratio=0.32)

    tree = _build_spirit_tree_elements(W, H, seed=seed)
    inner = inner * (1 - tree["hill_mask_inner"])[..., None] + tree["hill_rgb"] * tree["hill_mask_inner"][..., None]
    rock_depth = smoothstep(0.79, 0.87, Y)
    inner = inner * (1 - rock_depth * 0.55)[..., None] + np.array([0.05, 0.09, 0.14], np.float32) * (rock_depth * 0.55)[..., None]

    _paint_tree_trunk_and_vines(inner, W, H, seed=seed)
    ca = tree["canopy_alpha"]
    inner = inner * (1 - ca * 0.89)[..., None] + tree["canopy_rgb"] * (ca * 0.89)[..., None]
    sc = tree["sc"]
    for ctrl in [
        [(0.496, 0.505), (0.476, 0.435), (0.442, 0.375)],
        [(0.504, 0.505), (0.524, 0.432), (0.558, 0.372)],
        [(0.500, 0.495), (0.498, 0.422), (0.504, 0.362)],
    ]:
        sm = _catmull_rom_sample(ctrl, n_per_seg=6)
        _draw_tapered_stroke(inner, [(x * W, y * H) for x, y in sm], (0.09, 0.06, 0.11), 9.5 * sc, 2.0 * sc, alpha=0.62)

    # 3D Optical Glass Sphere Shell
    rn = np.clip(R / R_ORB, 0.0, 1.5)
    in_orb = 1.0 - smoothstep(0.985, 1.012, rn)
    rim_dark = smoothstep(0.84, 0.97, rn) * (1.0 - smoothstep(0.97, 1.01, rn))
    inner = inner * (1.0 - 0.38 * rim_dark)[..., None]

    fresnel_glass = (smoothstep(0.68, 0.99, rn) ** 2.1) * in_orb
    ang_orb = np.arctan2(DY, DX)
    rim_warm = 0.5 + 0.5 * np.cos(ang_orb - 0.75)
    rim_col = (
        np.array([0.46, 0.90, 0.98], np.float32) * (1 - rim_warm)[..., None]
        + np.array([1.00, 0.80, 0.46], np.float32) * rim_warm[..., None]
    )
    inner = np.clip(inner + fresnel_glass[..., None] * rim_col * 0.68, 0.0, 1.0)
    glass_edge = np.exp(-((rn - 0.988) / 0.016) ** 2)
    inner = np.clip(inner + glass_edge[..., None] * np.array([0.78, 0.96, 1.00], np.float32) * 0.85, 0.0, 1.0)

    # Curved glossy specular highlight on upper-left (stays as the Eye Catchlight in Stage 5!)
    d_ang_hi = np.arctan2(np.sin(ang_orb - (-2.28)), np.cos(ang_orb - (-2.28)))
    spec_main = np.exp(-((rn - 0.64) / 0.105) ** 2) * np.exp(-(d_ang_hi / 0.30) ** 2)
    spec_crisp = smoothstep(0.30, 0.74, spec_main)
    spec_sub = np.exp(-((rn - 0.50) / 0.055) ** 2) * np.exp(-((ang_orb - (-2.60)) / 0.15) ** 2)
    inner = inner * (1 - spec_crisp * 0.80)[..., None] + np.array([0.95, 0.98, 1.00], np.float32) * (spec_crisp * 0.80)[..., None]
    inner = np.clip(inner + (spec_main * 0.28 + spec_sub * 0.50)[..., None] * np.array([0.85, 0.96, 1.00], np.float32), 0.0, 1.0)

    d_ang_caust = np.arctan2(np.sin(ang_orb - 0.78), np.cos(ang_orb - 0.78))
    caust = np.exp(-((rn - 0.85) / 0.06) ** 2) * np.exp(-(d_ang_caust / 0.50) ** 2) * 0.44
    inner = np.clip(inner + caust[..., None] * np.array([1.00, 0.82, 0.46], np.float32), 0.0, 1.0)

    img = space * (1 - in_orb)[..., None] + inner * in_orb[..., None]
    if include_ring and ring_front is not None:
        img = np.clip(img + ring_front[..., None] * ring_col * 0.48, 0.0, 1.0)
    return np.clip(img, 0.0, 1.0)


# ==============================================================================
# STAGE 5: THE EYE OF THE WORLD (MUSEUM-GRADE REMBRANDT/CHIAROSCURO OIL MASTERPIECE!)
# ==============================================================================
def render_stage5_eye_masterpiece(W: int, H: int, seed: int = 42) -> np.ndarray:
    aspect = W / H
    xs = np.linspace(0.0, 1.0, W, dtype=np.float32)
    ys = np.linspace(0.0, 1.0, H, dtype=np.float32)
    X, Y = np.meshgrid(xs, ys)
    DX = (X - 0.50) * aspect
    DY = Y - 0.50
    R = np.sqrt(DX * DX + DY * DY)
    R_IRIS = 0.368
    R_PUPIL = 0.106
    sc = H / 944.0

    # --- 1. SOULFUL, ANATOMICALLY REALISTIC ALMOND EYE APERTURE (NO NaN!) ---
    # Upper lid gracefully drapes across top ~13% of the iris (serene, soulful gaze!)
    # Lower lid kisses the bottom edge of the iris smoothly!
    x_l, x_r = 0.078, 0.905
    u = np.clip((X - x_l) / (x_r - x_l), 0.0, 1.0)
    sin_u = np.maximum(0.0, np.sin(u * math.pi))

    def eval_upper_arr(u_a):
        su = np.maximum(0.0, np.sin(u_a * math.pi))
        # Peaks gracefully at u ~ 0.44 (y ~ 0.175, overlapping top ~12% of iris at y=0.132!)
        return 0.562 * (1.0 - u_a) + 0.472 * u_a - 0.348 * (su ** 0.86) * (1.0 + 0.10 * np.sin((u_a - 0.34) * math.pi))

    def eval_lower_arr(u_a):
        su = np.maximum(0.0, np.sin(u_a * math.pi))
        # Hugs cleanly under iris bottom (y ~ 0.855 at u ~ 0.55) with natural subtle tear-duct curve at left
        car_dip = 0.024 * np.exp(-((u_a - 0.042) / 0.032) ** 2)
        return 0.562 * (1.0 - u_a) + 0.472 * u_a + 0.335 * (su ** 0.96) * (1.0 + 0.09 * np.cos((u_a - 0.56) * math.pi)) + car_dip

    y_upper = eval_upper_arr(u)
    y_lower = eval_lower_arr(u)

    # Zero-NaN clean almond mask
    in_x = smoothstep(x_l - 0.005, x_l + 0.010, X) * (1.0 - smoothstep(x_r - 0.010, x_r + 0.005, X))
    in_eye = in_x * smoothstep(y_upper - 0.006, y_upper + 0.006, Y) * (1.0 - smoothstep(y_lower - 0.006, y_lower + 0.006, Y))

    # --- 2. REALISTIC SPHERICALLY SHADED SCLERA (LUMINOUS PEARL-IVORY + SOFT ANATOMICAL CARUNCLE) ---
    eyeball_r = np.sqrt((DX * 0.82) ** 2 + (DY * 0.96) ** 2)
    sclera_hi = np.array([0.93, 0.91, 0.90], np.float32)
    sclera_sh = np.array([0.46, 0.49, 0.62], np.float32)
    sclera_rose = np.array([0.82, 0.56, 0.54], np.float32)

    sph_shade = smoothstep(0.32, 0.84, eyeball_r)
    sclera = sclera_hi * (1 - sph_shade * 0.54)[..., None] + sclera_sh * (sph_shade * 0.54)[..., None]

    # Delicate natural warmth ONLY very close to inner & outer corners (clean, healthy luminous sclera!)
    corner_warm = np.exp(-((u - 0.04) / 0.09) ** 2) * 0.62 + np.exp(-((u - 0.97) / 0.08) ** 2) * 0.35
    sclera = sclera * (1 - corner_warm * 0.45)[..., None] + sclera_rose * (corner_warm * 0.45)[..., None]

    # Smooth curved anatomical inner tear-duct (caruncle + plica crescent — ZERO straight vertical seam!)
    car_d = np.sqrt(((X - (x_l + 0.022)) * aspect / 0.115) ** 2 + ((Y - 0.558) / 0.085) ** 2)
    plica = np.exp(-((car_d - 0.92) / 0.16) ** 2) * (X > x_l + 0.015).astype(np.float32) * in_eye
    sclera = sclera * (1 - plica * 0.34)[..., None] + np.array([0.74, 0.44, 0.46], np.float32) * (plica * 0.34)[..., None]
    car_zone = (1.0 - smoothstep(0.62, 0.98, car_d)) * in_eye
    car_sh = np.array([0.54, 0.25, 0.28], np.float32)
    car_lt = np.array([0.82, 0.48, 0.47], np.float32)
    car_tex = fbm2(X * 32.0, Y * 32.0, octaves=3, seed=seed + 703)
    car_col = car_sh * (1 - car_tex)[..., None] + car_lt * car_tex[..., None]
    # Tiny wet teardrop glint inside caruncle!
    tear_glint = np.exp(-(((X - (x_l + 0.040)) * aspect / 0.015) ** 2 + ((Y - 0.562) / 0.012) ** 2)) * 0.92
    sclera = sclera * (1 - car_zone * 0.85)[..., None] + np.clip(car_col + tear_glint[..., None] * 0.72, 0.0, 1.0) * (car_zone * 0.85)[..., None]

    # Ultra-subtle micro-vessels only near far outer/inner shadows
    vein_n = fbm2(DX * 18.0 + 1.2, DY * 24.0 + 2.7, octaves=4, seed=seed + 710, ridged=True)
    veins = smoothstep(0.84, 0.96, vein_n) * smoothstep(0.55, 0.80, eyeball_r) * 0.14
    sclera = sclera * (1 - veins)[..., None] + np.array([0.78, 0.44, 0.46], np.float32) * veins[..., None]

    # Subtle golden light spilling out of the living iris onto the wet sclera
    iris_bounce = np.exp(-np.maximum(0.0, R - R_IRIS) * 9.0) * 0.16
    sclera = np.clip(sclera + iris_bounce[..., None] * np.array([0.98, 0.76, 0.42], np.float32), 0.0, 1.0)

    # --- 3. LIVING IRIS CONTAINING THE ENCHANTED TREE + GOLDEN SUNSET + INTRICATE FIBERS! ---
    stage4_iris = render_stage4_crystal_planet(W, H, seed=seed, include_ring=False)
    rn = np.clip(R / R_IRIS, 0.0, 1.5)
    in_iris = 1.0 - smoothstep(0.968, 1.012, rn)
    ang = np.arctan2(DY, DX)

    # Crisp radial iris stroma fibers & golden collarette weaving organically around the tree!
    fib_a = fbm2(np.cos(ang) * 10.0 + rn * 2.4, np.sin(ang) * 10.0 + rn * 2.4, octaves=4, seed=seed + 721)
    fib_fine = fbm2(np.cos(ang) * 32.0 + rn * 1.6, np.sin(ang) * 32.0 + rn * 1.6, octaves=3, seed=seed + 733)
    radial_strands = smoothstep(0.40, 0.80, fib_fine) * (0.50 + 0.50 * fib_a)
    ring_zone = smoothstep(0.28, 0.44, rn) * (1.0 - smoothstep(0.84, 0.96, rn))
    collarette = np.exp(-((rn - 0.37) / 0.075) ** 2) * (0.55 + 0.45 * fib_a)

    iris_rgb = stage4_iris.copy()
    iris_rgb = np.clip(iris_rgb + (radial_strands * ring_zone * 0.25)[..., None] * np.array([0.98, 0.68, 0.24], np.float32), 0.0, 1.0)
    iris_rgb = np.clip(iris_rgb + (collarette * 0.48)[..., None] * np.array([1.00, 0.78, 0.32], np.float32), 0.0, 1.0)

    # Deep velvety midnight-teal limbal ring
    limbal = smoothstep(0.84, 0.98, rn) * in_iris
    iris_rgb = iris_rgb * (1 - limbal * 0.82)[..., None] + np.array([0.03, 0.09, 0.17], np.float32) * (limbal * 0.82)[..., None]

    # Deep velvet-obsidian pupil seamlessly nestled at the heart of the tree trunk!
    pupil_m = 1.0 - smoothstep(R_PUPIL - 0.010, R_PUPIL + 0.012, R)
    iris_rgb = iris_rgb * (1 - pupil_m * 0.95)[..., None] + np.array([0.02, 0.024, 0.042], np.float32) * (pupil_m * 0.95)[..., None]

    # Glossy curved window corneal catchlight (upper-left, softly sliced by subtle reflected upper lashes!)
    d_ang_hi = np.arctan2(np.sin(ang - (-2.28)), np.cos(ang - (-2.28)))
    catch_main = smoothstep(0.26, 0.70, np.exp(-((rn - 0.62) / 0.105) ** 2) * np.exp(-(d_ang_hi / 0.29) ** 2))
    lash_ref = 0.20 * (0.5 + 0.5 * np.sin(DX * 45.0 + DY * 16.0)) * smoothstep(0.52, 0.76, rn)
    catch_val = np.clip(catch_main * (1.0 - lash_ref), 0.0, 1.0)
    iris_rgb = iris_rgb * (1 - catch_val * 0.90)[..., None] + np.array([0.98, 0.99, 1.00], np.float32) * (catch_val * 0.90)[..., None]

    # Crisp pinpoint secondary corneal glint at 4 o'clock
    d_pin = np.sqrt(((DX - 0.082) / 0.021) ** 2 + ((DY - 0.064) / 0.021) ** 2)
    iris_rgb = np.clip(iris_rgb + (np.exp(-(d_pin ** 2.3)) * 0.92)[..., None] * np.array([1.00, 0.96, 0.86], np.float32), 0.0, 1.0)

    eyeball = sclera * (1 - in_iris)[..., None] + iris_rgb * in_iris[..., None]

    # Deep, lush realistic cast shadow from upper eyelid & lashes across top of eyeball & iris!
    dist_from_upper = Y - y_upper
    lid_shadow = np.exp(-np.maximum(0.0, dist_from_upper) / 0.082) * (dist_from_upper >= -0.01).astype(np.float32)
    eyeball = eyeball * (1.0 - 0.62 * lid_shadow)[..., None] + np.array([0.03, 0.04, 0.10], np.float32) * (0.22 * lid_shadow)[..., None]
    dist_from_lower = y_lower - Y
    low_shadow = np.exp(-np.maximum(0.0, dist_from_lower) / 0.030) * (dist_from_lower >= -0.01).astype(np.float32)
    eyeball = eyeball * (1.0 - 0.28 * low_shadow)[..., None]

    # --- 4. REMBRANDT CHIAROSCURO SCULPTED EYELIDS, SKIN & WATERLINE ---
    skin_n = fbm2(X * 6.5 + 1.1, Y * 6.5 + 2.3, octaves=4, seed=seed + 760)
    skin_pores = fbm2(X * 26.0, Y * 26.0, octaves=3, seed=seed + 777)

    # Extend smooth eyelid crease & lower fold curves gently past the inner/outer corners so skin blends seamlessly!
    u_ext = np.clip((X - (x_l - 0.08)) / ((x_r + 0.08) - (x_l - 0.08)), 0.0, 1.0)
    sin_ue = np.maximum(0.0, np.sin(u_ext * math.pi))
    y_crease = y_upper - (0.042 + 0.072 * (sin_u ** 0.85))
    crease_groove = np.exp(-((Y - y_crease) / 0.024) ** 2) * smoothstep(0.04, 0.24, u) * (1.0 - smoothstep(0.84, 1.00, u))

    # Pretarsal upper lid cushion (just below crease) & warm brow bone swell (above crease)
    lid_puff = np.exp(-((Y - (y_upper - 0.044)) / 0.036) ** 2) * smoothstep(0.08, 0.30, u) * (1.0 - smoothstep(0.78, 0.98, u))
    brow_swell = smoothstep(0.01, 0.10, y_crease - Y) * (1.0 - smoothstep(0.08, 0.22, y_crease - Y)) * smoothstep(0.08, 0.50, u_ext)
    # Soft lower lid cushion & subtle lower lid fold shadow below it
    y_low_fold = y_lower + 0.068 * (0.35 + 0.65 * sin_u)
    low_cushion = np.exp(-((Y - (y_lower + 0.036)) / 0.032) ** 2) * smoothstep(0.06, 0.32, u) * (1.0 - smoothstep(0.80, 0.98, u))
    low_fold_sh = np.exp(-((Y - y_low_fold) / 0.026) ** 2) * smoothstep(0.10, 0.35, u) * (1.0 - smoothstep(0.78, 0.96, u))

    # Soft painterly chiaroscuro vignette framing left/right corners
    vig = smoothstep(0.45, 1.02, np.sqrt((DX * 0.72) ** 2 + (DY * 1.12) ** 2))

    # Warm museum portrait skin palette (deep plum-umber shadow -> terracotta sienna -> luminous peach-gold!)
    c_sk_sh = np.array([0.07, 0.06, 0.13], np.float32)
    c_sk_mid = np.array([0.44, 0.25, 0.22], np.float32)
    c_sk_warm = np.array([0.80, 0.53, 0.39], np.float32)
    c_sk_gold = np.array([0.97, 0.80, 0.60], np.float32)

    lum_skin = np.clip(
        0.38
        + 0.34 * lid_puff
        + 0.32 * brow_swell
        + 0.30 * low_cushion
        + 0.22 * np.exp(-((X - 0.34) / 0.30) ** 2 - ((Y - 0.24) / 0.28) ** 2)
        - 0.44 * crease_groove
        - 0.22 * low_fold_sh
        - 0.46 * vig
        + (skin_n - 0.5) * 0.08
        + (skin_pores - 0.5) * 0.025,
        0.0, 1.0
    )
    ws1 = smoothstep(0.10, 0.44, lum_skin)
    ws2 = smoothstep(0.40, 0.74, lum_skin)
    ws3 = smoothstep(0.72, 0.96, lum_skin)
    skin = c_sk_sh * (1 - ws1)[..., None] + c_sk_mid * ws1[..., None]
    skin = skin * (1 - ws2)[..., None] + c_sk_warm * ws2[..., None]
    skin = skin * (1 - ws3)[..., None] + c_sk_gold * ws3[..., None]

    # Subtle golden-teal celestial sheen in the outer temple shadows (harmonizes with Stage 4 cosmos!)
    shimmer = smoothstep(0.56, 0.88, skin_n) * (0.28 + 0.72 * vig) * 0.20
    skin = np.clip(skin + shimmer[..., None] * np.array([0.22, 0.48, 0.66], np.float32), 0.0, 1.0)

    # Glistening wet lower waterline (conjunctiva margin with soft specular moisture!)
    d_lo_rim = Y - y_lower
    waterline_m = (
        smoothstep(-0.004, 0.004, d_lo_rim)
        * (1.0 - smoothstep(0.014, 0.025, d_lo_rim))
        * smoothstep(0.06, 0.18, u) * (1.0 - smoothstep(0.86, 0.97, u))
    )
    wl_spec = np.exp(-((X - 0.46) / 0.14) ** 2) * 0.42 + np.exp(-((X - 0.31) / 0.06) ** 2) * 0.32
    wl_col = np.array([0.78, 0.47, 0.46], np.float32) + wl_spec[..., None] * np.array([0.26, 0.22, 0.18], np.float32)
    skin = skin * (1 - waterline_m * 0.84)[..., None] + np.clip(wl_col, 0.0, 1.0) * (waterline_m * 0.84)[..., None]

    # Dark velvety upper lash-line rim & subtle lower lash shadow
    lash_rim_u = np.exp(-((Y - y_upper) / 0.011) ** 2) * in_x * smoothstep(0.03, 0.12, u)
    outer_wing = np.exp(-(((X - (x_r + 0.018)) / 0.032) ** 2 + ((Y - (0.465 - 0.012 * (X - x_r) * 10)) / 0.014) ** 2)) * 0.55
    img = skin * (1 - in_eye)[..., None] + eyeball * in_eye[..., None]
    img = img * (1 - np.clip(lash_rim_u * 0.86 + outer_wing, 0.0, 0.88))[..., None] + np.array([0.04, 0.03, 0.06], np.float32) * np.clip(lash_rim_u * 0.86 + outer_wing, 0.0, 0.88)[..., None]

    # --- 5. LUSH, NATURALLY CURVED, ORGANICALLY CLUSTERED EYELASHES (ZERO FENCE-PICKET SPIKES!) ---
    def eval_y_upper(x_val):
        uu = max(0.0, min(1.0, (x_val - x_l) / (x_r - x_l)))
        su = max(0.0, math.sin(uu * math.pi))
        return 0.562 * (1.0 - uu) + 0.472 * uu - 0.348 * (su ** 0.86) * (1.0 + 0.10 * math.sin((uu - 0.34) * math.pi))

    def eval_y_lower(x_val):
        uu = max(0.0, min(1.0, (x_val - x_l) / (x_r - x_l)))
        su = max(0.0, math.sin(uu * math.pi))
        car = 0.024 * math.exp(-((uu - 0.042) / 0.032) ** 2)
        return 0.562 * (1.0 - uu) + 0.472 * uu + 0.335 * (su ** 0.96) * (1.0 + 0.09 * math.cos((uu - 0.56) * math.pi)) + car

    rng_l = np.random.default_rng(seed + 808)

    # Upper eyelashes: 26 organic natural clusters (each cluster = 2-3 fine overlapping lashes curling gracefully outward!)
    for c_i in range(26):
        t_base = 0.11 + 0.85 * ((c_i / 25.0) ** 0.96) + float(rng_l.uniform(-0.010, 0.010))
        t_base = max(0.09, min(0.97, t_base))
        # Natural sweep grows lush and dramatic from inner corner -> outer wing!
        base_len = (0.065 + 0.115 * math.sin(t_base * math.pi) + 0.095 * (t_base ** 1.35))
        # Real lashes emerge slightly forward/downward from the lid rim, then curl gracefully UP and OUTWARD!
        base_sweep_x = (-0.28 + 1.52 * (t_base ** 0.90))
        n_hairs = 3 if t_base > 0.30 else 2
        for h_k in range(n_hairs):
            t_pos = max(0.08, min(0.98, t_base + float(rng_l.uniform(-0.008, 0.008))))
            x0 = x_l + t_pos * (x_r - x_l)
            y0 = eval_y_upper(x0) + 0.005
            L = base_len * float(rng_l.uniform(0.76, 1.15))
            sx_dir = base_sweep_x + float(rng_l.uniform(-0.18, 0.18))
            curl_up = 0.62 + 0.32 * math.sin(t_pos * math.pi) - 0.25 * max(0.0, t_pos - 0.72)
            # Graceful cubic Bezier curve: leaves lid slightly downward/outward, then curls smoothly upward!
            p0 = (x0, y0)
            p1 = (x0 + (sx_dir * L * 0.32) / aspect, y0 + 0.014 * (1.0 - 0.4 * t_pos))
            p2 = (x0 + (sx_dir * L * 0.72) / aspect, y0 - L * curl_up * 0.48)
            p3 = (x0 + (sx_dir * L * 1.10) / aspect, y0 - L * curl_up * 1.05)
            pts = []
            for s in np.linspace(0.0, 1.0, 16):
                u1 = 1.0 - s
                bx = u1**3 * p0[0] + 3 * u1**2 * s * p1[0] + 3 * u1 * s**2 * p2[0] + s**3 * p3[0]
                by = u1**3 * p0[1] + 3 * u1**2 * s * p1[1] + 3 * u1 * s**2 * p2[1] + s**3 * p3[1]
                pts.append((bx * W, by * H))
            w0 = (3.8 + 1.8 * math.sin(t_pos * math.pi)) * sc * float(rng_l.uniform(0.75, 1.15))
            _draw_tapered_stroke(img, pts, (0.04, 0.03, 0.06), w0, 0.6, alpha=0.86)
            if h_k == 0 and c_i % 3 == 1:
                pts_g = [(px - 1.0 * sc, py - 0.5 * sc) for px, py in pts[5:]]
                _draw_tapered_stroke(img, pts_g, (0.86, 0.64, 0.36), 1.3 * sc, 0.4, alpha=0.38)

    # Lower eyelashes: 18 ultra-delicate, softly curving wispy lashes sweeping gracefully outward below the waterline
    for c_i in range(18):
        t_pos = 0.20 + 0.72 * (c_i / 17.0) + float(rng_l.uniform(-0.012, 0.012))
        x0 = x_l + t_pos * (x_r - x_l)
        y0 = eval_y_lower(x0) + 0.017
        L = (0.032 + 0.040 * math.sin(t_pos * math.pi)) * float(rng_l.uniform(0.75, 1.18))
        sx_dir = -0.15 + 1.35 * t_pos + float(rng_l.uniform(-0.18, 0.18))
        p0 = (x0, y0)
        p1 = (x0 + (sx_dir * L * 0.40) / aspect, y0 + L * 0.55)
        p2 = (x0 + (sx_dir * L * 0.90) / aspect, y0 + L * 0.90)
        p3 = (x0 + (sx_dir * L * 1.25) / aspect, y0 + L * 0.72)
        pts = []
        for s in np.linspace(0.0, 1.0, 12):
            u1 = 1.0 - s
            bx = u1**3 * p0[0] + 3 * u1**2 * s * p1[0] + 3 * u1 * s**2 * p2[0] + s**3 * p3[0]
            by = u1**3 * p0[1] + 3 * u1**2 * s * p1[1] + 3 * u1 * s**2 * p2[1] + s**3 * p3[1]
            pts.append((bx * W, by * H))
        _draw_tapered_stroke(img, pts, (0.09, 0.06, 0.09), 2.1 * sc, 0.5, alpha=0.58)

    # Subtle golden stardust sparkles floating softly in the outer twilight temple shadows
    _render_stars_and_fireflies(img, H, W, mask_allow=(1.0 - in_eye) * (vig > 0.38).astype(np.float32), n_stars=38, seed=seed + 909, warm_ratio=0.82)
    return np.clip(img, 0.0, 1.0)


def generate_all_stages(out_dir: Path, width: int = 840, height: int = 472, seed: int = 42):
    out_dir.mkdir(parents=True, exist_ok=True)
    W2, H2 = width * 2, height * 2
    stages = [
        ("stage1_sunset",         "1. Golden Sunset Over Ocean",     render_stage1_sunset),
        ("stage2_jellyfish",      "2. Bioluminescent Jellyfish",     render_stage2_jellyfish),
        ("stage3_spirit_tree",    "3. Enchanted Golden Spirit Tree", render_stage3_spirit_tree),
        ("stage4_crystal_planet", "4. Floating Crystal Planet",      render_stage4_crystal_planet),
        ("stage5_eye_masterpiece","5. The Eye of the World",         render_stage5_eye_masterpiece),
    ]
    results = []
    for fname, title, fn in stages:
        t0 = time.time()
        hi = to_u8(fn(W2, H2, seed=seed))
        lo = cv2.resize(hi, (width, height), interpolation=cv2.INTER_AREA)
        p = out_dir / f"{fname}_target.png"
        Image.fromarray(lo).save(p)
        results.append((fname, title, lo, p))
        print(f"[GEN] {title:34s} -> {p.name} ({width}x{height} from {W2}x{H2} in {time.time()-t0:.1f}s)", flush=True)

    strip = np.vstack([
        np.hstack([results[0][2], results[1][2]]),
        np.hstack([results[2][2], results[3][2]]),
    ])
    Image.fromarray(strip).save(out_dir / "targets_stages_1_to_4_grid.png")
    return results


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Generate pure-math 2x-supersampled targets for the 5-stage metamorphic showcase.")
    ap.add_argument("--out-dir", default="./metamorphic_output", help="Directory where stage target PNGs will be written.")
    ap.add_argument("--width", type=int, default=840)
    ap.add_argument("--height", type=int, default=472)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--only-stage5", action="store_true", help="Generate only Stage 5 target.")
    args = ap.parse_args()
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    if args.only_stage5:
        t0 = time.time()
        hi = to_u8(render_stage5_eye_masterpiece(args.width * 2, args.height * 2, seed=args.seed))
        lo = cv2.resize(hi, (args.width, args.height), interpolation=cv2.INTER_AREA)
        p = out / "stage5_eye_masterpiece_target.png"
        Image.fromarray(lo).save(p)
        print(f"[GEN] 5. The Eye of the World -> {p.name} ({args.width}x{args.height} in {time.time()-t0:.1f}s)", flush=True)
    else:
        generate_all_stages(out, width=args.width, height=args.height, seed=args.seed)

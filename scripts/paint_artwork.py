"""
Universal Closed-Loop Multi-Style Painting Engine (V3) for Windows 11 Microsoft Paint.
Handles BOTH Reference Images (--input photo.jpg) AND Zero-Reference Pure-Math Worlds (--world sky-citadel|shinkai-alpine|...)!

V2 Grandmaster Upgrades:
  - CIELAB Perceptual Color Scoring, K-Means, Deduplication & LRU Ribbon Matching with Chroma-Overshoot Guard
    (eliminates vivid accent color bleed onto dark shadows/cliffs and produces natural warm/cool transitions)
  - True 4-Layer Semantic Decomposition (--multilayer) on native Windows 11 MS Paint Layers:
      Layer 1: Sky / Atmosphere
      Layer 2: Midground / Terrain / Water
      Layer 3: Hero Subject (isolated palette, zero bleed!)
      Layer 4: Lighting / Rim-Glow / Ink / Particles
  - Realistic Per-Brush Footprint Modeling (Watercolor soft tapered wash, Oil bristle texture, slanted Calligraphy nibs, Crayon grain)
  - New Artistic Style: Weighted Voronoi Pointillism / Seurat Divisionist Stippling (--style pointillism)
  - Live VLM Self-Critique & Surgical Touch-Up Workflow (--keep-open + --touchup-json attaching live via MSPaintDriver.attach_running)
  - Full V1 Superpowers Preserved: Hertzmann Gaussian Pyramids, Curl-Noise Impasto, 2x Supersampling (--supersample),
    Bicubic Sky Base (--bicubic-base), True 2-Layer Ink-and-Wash (--style ink-wash), MP4 & 60fps Timelapse Export.
"""

import argparse
import json
import math
import subprocess
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image

from mspaint_driver import (
    AbortRequestedError,
    MSPaintDriver,
    PRESSURE_SENSITIVE_BRUSHES,
    check_abort,
    get_calibration_timing,
    load_calibration,
    screen_size,
)
from math_worlds import WORLDS, WORLD_LAYER_RENDERERS, curl_flow_field
from procedural_studio import paint_bicubic_gradient_sky


# ==============================================================================
# CIELAB PERCEPTUAL COLOR ENGINE & CHROMA-OVERSHOOT GUARD
# ==============================================================================
LAB_SCALE_FACTOR = 6.5  # Aligns CIELAB deltaE^2 numerically with calibrated RGB MSE pass thresholds


def rgb255_to_lab(rgb_f: np.ndarray) -> np.ndarray:
    """Converts float32/uint8 RGB [0..255] image to true float32 CIE L*a*b* (L in [0,100], a/b in [-127,127])."""
    arr = np.clip(rgb_f.astype(np.float32) * (1.0 / 255.0), 0.0, 1.0)
    return cv2.cvtColor(arr, cv2.COLOR_RGB2LAB)


def rgb_tuple_to_lab(col_rgb) -> np.ndarray:
    arr = np.array([[[float(col_rgb[0]), float(col_rgb[1]), float(col_rgb[2])]]], dtype=np.float32) * (1.0 / 255.0)
    return cv2.cvtColor(np.clip(arr, 0.0, 1.0), cv2.COLOR_RGB2LAB)[0, 0]


def lab_delta_e(c1_lab: np.ndarray, c2_lab: np.ndarray) -> float:
    d = c1_lab - c2_lab
    return float(math.sqrt(float(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])))


def compute_mean_delta_e(target_rgb: np.ndarray, pred_rgb: np.ndarray, mask: np.ndarray = None) -> float:
    t_lab = rgb255_to_lab(target_rgb)
    p_lab = rgb255_to_lab(pred_rgb)
    de = np.sqrt(np.sum((t_lab - p_lab) ** 2, axis=2))
    if mask is not None and np.any(mask > 0.5):
        return float(np.mean(de[mask > 0.5]))
    return float(np.mean(de))


def compute_perceptual_error_sq(target_lab: np.ndarray, pred_lab: np.ndarray,
                                target_chroma: np.ndarray = None,
                                old_chroma: np.ndarray = None,
                                col_chroma: float = 0.0,
                                w_ab: float = 1.35,
                                chroma_guard: bool = True) -> np.ndarray:
    """
    Perceptual CIELAB squared error scaled to RGB-MSE magnitude, with Chroma-Overshoot Guard:
    prevents vivid saturated swatches (crimson, turquoise, neon) from bleeding onto muted shadows/cliffs
    merely to reduce luminance error.
    """
    d = target_lab - pred_lab
    err = LAB_SCALE_FACTOR * (d[:, :, 0] ** 2 + w_ab * (d[:, :, 1] ** 2 + d[:, :, 2] ** 2))
    if chroma_guard and target_chroma is not None and col_chroma > 22.0:
        pred_c = np.sqrt(pred_lab[:, :, 1] ** 2 + pred_lab[:, :, 2] ** 2)
        ref_c = target_chroma if old_chroma is None else np.maximum(target_chroma, old_chroma)
        # Penalize pixels where a vivid paint swatch overshoots a muted target's chroma
        vivid_excess = np.maximum(0.0, col_chroma - target_chroma - 12.0)
        overshoot = np.maximum(0.0, pred_c - ref_c - 2.0)
        penalty = (LAB_SCALE_FACTOR * 12.0) * (overshoot ** 2) + (LAB_SCALE_FACTOR * 2.5) * overshoot * vivid_excess
        err = err + np.where(vivid_excess > 0.0, penalty, 0.0)
    return err.astype(np.float32)


def compute_gamut_safe_inverse_glaze_target(target_rgb: np.ndarray, canvas_rgb: np.ndarray,
                                            alpha: float, max_boost: float = 0.82) -> np.ndarray:
    """
    Exact sRGB inverse alpha-over glazing with chroma-preserving gamut projection:
      C_out = (1 - a) * C_bg + a * C_fg  ==>  C_fg* = C_tgt + ((1 - a) / a) * (C_tgt - C_bg)
    Ray-clamps along delta = (C_tgt - C_bg) inside [0, 255]^3 so there is ZERO hue shift!
    """
    if alpha >= 0.82 or max_boost <= 0.0:
        return target_rgb
    tgt = target_rgb.astype(np.float32)
    bg = canvas_rgb.astype(np.float32)
    gain = min(2.4, (1.0 - alpha) / max(alpha, 0.14)) * max_boost
    delta = (tgt - bg) * gain

    t_max = np.ones(tgt.shape[:2], dtype=np.float32)
    for c in range(3):
        dc = delta[:, :, c]
        tc = tgt[:, :, c]
        pos = dc > 1e-4
        neg = dc < -1e-4
        t_c = np.ones_like(t_max)
        t_c[pos] = (255.0 - tc[pos]) / dc[pos]
        t_c[neg] = (0.0 - tc[neg]) / dc[neg]
        t_max = np.minimum(t_max, np.clip(t_c, 0.0, 1.0))

    return np.clip(np.round(tgt + delta * t_max[:, :, None]), 0, 255).astype(np.uint8)


# ==============================================================================
# TRUE PIXEL ART ENGINE (BAYER 4x4 ORDERED DITHER + HUE SHIFTING + SEL-OUT)
# ==============================================================================
BAYER_4X4 = (
    np.array(
        [
            [0, 8, 2, 10],
            [12, 4, 14, 6],
            [3, 11, 1, 9],
            [15, 7, 13, 5],
        ],
        dtype=np.float32,
    )
    / 16.0
    - 0.5
)


def _hue_shift_palette(palette_rgb: np.ndarray, shadow_cool: float = 10.0, hi_warm: float = 8.0) -> np.ndarray:
    """Applies classic pixel-art hue shifting: cools shadows toward violet/blue and warms highlights toward gold."""
    if len(palette_rgb) == 0:
        return palette_rgb
    hsv = cv2.cvtColor(palette_rgb.reshape(-1, 1, 3), cv2.COLOR_RGB2HSV).reshape(-1, 3).astype(np.float32)
    lums = (0.299 * palette_rgb[:, 0] + 0.587 * palette_rgb[:, 1] + 0.114 * palette_rgb[:, 2]) / 255.0
    for i in range(len(palette_rgb)):
        lum = float(lums[i])
        if hsv[i, 1] < 18:
            continue  # preserve neutral grays/whites
        if lum < 0.42:
            # Pull shadow hue subtly toward cool blue/indigo (OpenCV H ~ 115) & boost saturation slightly
            t = (0.42 - lum) / 0.42
            dh = ((115.0 - hsv[i, 0] + 90.0) % 180.0) - 90.0
            hsv[i, 0] = (hsv[i, 0] + np.clip(dh, -shadow_cool, shadow_cool) * t) % 180.0
            hsv[i, 1] = min(255.0, hsv[i, 1] * (1.0 + 0.12 * t))
        elif lum > 0.62:
            # Pull highlight hue subtly toward warm yellow/gold (OpenCV H ~ 24)
            t = (lum - 0.62) / 0.38
            dh = ((24.0 - hsv[i, 0] + 90.0) % 180.0) - 90.0
            hsv[i, 0] = (hsv[i, 0] + np.clip(dh, -hi_warm, hi_warm) * t) % 180.0
    out = cv2.cvtColor(np.clip(np.round(hsv), 0, 255).astype(np.uint8).reshape(-1, 1, 3), cv2.COLOR_HSV2RGB).reshape(-1, 3)
    return out


def build_pixel_art_plan(target_rgb: np.ndarray, n_colors: int = 16, dither_strength: float = 28.0,
                         sel_out: bool = True, seed: int = 42):
    """
    Produces a true Pixel Art rendering + horizontal 1px Pencil run-length scanlines:
      1. K-means CIELAB palette extraction + classic Pixel Art Hue Shifting (cool shadows, warm highlights)
      2. Bayer 4x4 ordered dithering (crisp checkerboard transitions, zero noisy error diffusion!)
      3. Selective Colored Outlines (Sel-Out): major silhouettes outlined with darkened local hue instead of harsh black
      4. Greedy horizontal run-length scanlines grouped by color (minimal strokes, pixel-exact at 200-400% zoom!)
    """
    h, w = target_rgb.shape[:2]
    # Extract compact cohesive pixel palette in CIELAB
    samples = target_rgb.reshape(-1, 3)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(samples), size=min(24000, len(samples)), replace=False)
    s_lab = rgb255_to_lab(samples[idx].reshape(-1, 1, 3)).reshape(-1, 3).astype(np.float32)
    K = min(int(n_colors), len(np.unique(samples[idx], axis=0)))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 0.3)
    _, _, centers_lab = cv2.kmeans(s_lab, K, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    pal_rgb = np.clip(np.round(cv2.cvtColor(centers_lab.reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3) * 255.0), 0, 255).astype(np.uint8)
    pal_rgb = _hue_shift_palette(pal_rgb)

    # Bayer 4x4 ordered dither in RGB -> nearest palette entry in CIELAB
    bayer_tile = np.tile(BAYER_4X4, (h // 4 + 1, w // 4 + 1))[:h, :w]
    dithered = np.clip(target_rgb.astype(np.float32) + bayer_tile[:, :, None] * dither_strength, 0, 255).astype(np.uint8)
    d_lab = rgb255_to_lab(dithered).reshape(-1, 3)
    p_lab = rgb255_to_lab(pal_rgb.reshape(-1, 1, 3)).reshape(-1, 3)

    # Vectorized nearest-palette lookup
    # dist^2 = ||d||^2 + ||p||^2 - 2 d.p
    d2 = np.sum(d_lab ** 2, axis=1, keepdims=True) + np.sum(p_lab ** 2, axis=1)[None, :] - 2.0 * (d_lab @ p_lab.T)
    labels = np.argmin(d2, axis=1).reshape(h, w)
    pix_img = pal_rgb[labels]

    # Optional Sel-Out (Selective Colored Outlines): darken high-contrast structural boundary pixels by 45% toward cool shadow
    if sel_out:
        gray = cv2.cvtColor(target_rgb, cv2.COLOR_RGB2GRAY)
        edges = cv2.Canny(cv2.GaussianBlur(gray, (3, 3), 0.7), 65, 165) > 0
        # Pick 3 compact Sel-Out ink tones from darkest palette colors / darkened midtones
        sel_pixels = pix_img[edges]
        if len(sel_pixels) > 20:
            dark_sel = np.clip(np.round(sel_pixels.astype(np.float32) * np.array([0.42, 0.44, 0.54])), 12, 240).astype(np.uint8)
            # Quantize Sel-Out outlines to 3 crisp ink hues so palette stays tiny & authentic
            ds_lab = rgb255_to_lab(dark_sel.reshape(-1, 1, 3)).reshape(-1, 3).astype(np.float32)
            Ks = min(3, len(np.unique(dark_sel, axis=0)))
            _, sl, sc_lab = cv2.kmeans(ds_lab, Ks, None, crit, 2, cv2.KMEANS_PP_CENTERS)
            sel_pal = np.clip(np.round(cv2.cvtColor(sc_lab.reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3) * 255.0), 0, 255).astype(np.uint8)
            base_k = len(pal_rgb)
            pal_rgb = np.vstack([pal_rgb, sel_pal])
            ys_e, xs_e = np.where(edges)
            labels[ys_e, xs_e] = base_k + sl.ravel()
            pix_img = pal_rgb[labels]

    # Dominant background color = flood fill base (saves huge stroke count!)
    counts = np.bincount(labels.ravel(), minlength=len(pal_rgb))
    bg_idx = int(np.argmax(counts))
    bg_col = tuple(int(v) for v in pal_rgb[bg_idx])

    # Build horizontal run-length scanlines per non-background color
    batches = []
    for c_idx in range(len(pal_rgb)):
        if c_idx == bg_idx or counts[c_idx] == 0:
            continue
        mask = (labels == c_idx)
        runs = []
        for y in range(h):
            row = mask[y]
            if not np.any(row):
                continue
            # Find contiguous True runs in row
            padded = np.concatenate(([False], row, [False]))
            diff = np.diff(padded.astype(np.int8))
            starts = np.where(diff == 1)[0]
            ends = np.where(diff == -1)[0] - 1
            for x1, x2 in zip(starts, ends):
                if x1 == x2:
                    runs.append([(int(x1), int(y))])
                else:
                    runs.append([(int(x1), int(y)), (int(x2), int(y))])
        if runs:
            batches.append((tuple(int(v) for v in pal_rgb[c_idx]), runs))
    return pix_img, bg_col, batches, pal_rgb


# ==============================================================================
# CEL-SHADING ENGINE (BILATERAL FLATTING + FILL TOLERANCE + LAYER 2 INK)
# ==============================================================================
def build_cel_shading_plan(target_rgb: np.ndarray, n_colors: int = 10, seed: int = 42):
    """
    Produces crisp anime/comic Cel-Shading:
      1. Bilateral edge-preserving smoothing -> clean quantized cel color planes (K colors)
      2. Connected-component flat regions with seed points (for Fill tool @ Tolerance=22% OR polygon/brush fill)
      3. Coherent Layer-2 ink linework (Calligraphy pen primary + 1px Pencil detail)
    """
    h, w = target_rgb.shape[:2]
    smooth = target_rgb.copy()
    for _ in range(3):
        smooth = cv2.bilateralFilter(smooth, d=9, sigmaColor=38, sigmaSpace=9)

    # Quantize to crisp cel bands in CIELAB
    s_lab = rgb255_to_lab(smooth).reshape(-1, 3).astype(np.float32)
    rng = np.random.default_rng(seed)
    idx = rng.choice(len(s_lab), size=min(25000, len(s_lab)), replace=False)
    K = min(int(n_colors), len(np.unique(smooth.reshape(-1, 3)[idx], axis=0)))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.35)
    _, _, centers_lab = cv2.kmeans(s_lab[idx], K, None, crit, 3, cv2.KMEANS_PP_CENTERS)
    pal_rgb = np.clip(np.round(cv2.cvtColor(centers_lab.reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3) * 255.0), 0, 255).astype(np.uint8)
    p_lab = rgb255_to_lab(pal_rgb.reshape(-1, 1, 3)).reshape(-1, 3)

    d2 = np.sum(s_lab ** 2, axis=1, keepdims=True) + np.sum(p_lab ** 2, axis=1)[None, :] - 2.0 * (s_lab @ p_lab.T)
    labels = np.argmin(d2, axis=1).reshape(h, w).astype(np.uint8)
    # Clean tiny noisy islands via median filter
    labels = cv2.medianBlur(labels, 5)
    cel_flat = pal_rgb[labels]

    # Extract closed region contours + interior flood-fill seed points for native MS Paint Fill Tolerance!
    counts = np.bincount(labels.ravel(), minlength=len(pal_rgb))
    bg_idx = int(np.argmax(counts))
    bg_col = tuple(int(v) for v in pal_rgb[bg_idx])
    regions = []
    for c_idx in range(len(pal_rgb)):
        if c_idx == bg_idx:
            continue
        mask = (labels == c_idx).astype(np.uint8)
        n_cc, cc_lbl, stats, _ = cv2.connectedComponentsWithStats(mask)
        for ci in range(1, n_cc):
            area = int(stats[ci, cv2.CC_STAT_AREA])
            if area < 36:
                continue
            comp = (cc_lbl == ci).astype(np.uint8)
            # Distance transform finds guaranteed interior point deepest inside region!
            dist = cv2.distanceTransform(comp, cv2.DIST_L2, 5)
            _, _, _, max_loc = cv2.minMaxLoc(dist)
            cnts, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if not cnts:
                continue
            cnt = max(cnts, key=cv2.contourArea)
            approx = cv2.approxPolyDP(cnt, epsilon=2.2, closed=True).reshape(-1, 2)
            pts = [(int(p[0]), int(p[1])) for p in approx]
            if len(pts) >= 3:
                regions.append({
                    "area": area,
                    "color": tuple(int(v) for v in pal_rgb[c_idx]),
                    "seed": (int(max_loc[0]), int(max_loc[1])),
                    "polygon": pts,
                })
    # Paint largest flat regions first, then smaller shadow/highlight cel bands on top!
    regions.sort(key=lambda r: -r["area"])
    # Extract crisp cel-boundary ink contours from the smoothed cel_flat image (NEVER raw noisy photo texture!)
    cel_gray = cv2.cvtColor(cel_flat, cv2.COLOR_RGB2GRAY)
    cel_edges = cv2.Canny(cel_gray, 40, 120)
    # Add major structural boundaries from heavily bilateral-smoothed target
    s_gray = cv2.cvtColor(smooth, cv2.COLOR_RGB2GRAY)
    struct_edges = cv2.Canny(s_gray, 85, 195)
    comb = cv2.bitwise_or(cel_edges, struct_edges)
    cnts_c, _ = cv2.findContours(comb, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    primary, fine = [], []
    for c in sorted(cnts_c, key=lambda x: len(x), reverse=True):
        if len(c) < 18:
            continue
        pts_raw = c[: max(2, len(c) // 2 + 1)].reshape(-1, 2)
        approx = cv2.approxPolyDP(pts_raw.reshape(-1, 1, 2), epsilon=2.0, closed=False).reshape(-1, 2)
        seg = [(int(approx[0][0]), int(approx[0][1]))]
        target_list = primary if len(c) >= 48 else fine
        for p in approx[1:]:
            pt = (int(p[0]), int(p[1]))
            if math.hypot(pt[0] - seg[-1][0], pt[1] - seg[-1][1]) > 24.0:
                if len(seg) >= 2:
                    target_list.append(seg)
                seg = [pt]
            else:
                seg.append(pt)
        if len(seg) >= 2:
            target_list.append(seg)
        if len(primary) >= 220 and len(fine) >= 220:
            break
    primary = primary[:220]
    fine = fine[:220]
    return cel_flat, bg_col, regions, primary, fine


# ==============================================================================
# TANGENT FLOW, CURL NOISE & PYRAMID HELPERS
# ==============================================================================
def compute_tangent_flow(img_rgb: np.ndarray, sigma: float = 3.5):
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    k = int(max(3, round(sigma * 3) * 2 + 1))
    jxx = cv2.GaussianBlur(gx * gx, (k, k), sigma)
    jxy = cv2.GaussianBlur(gx * gy, (k, k), sigma)
    jyy = cv2.GaussianBlur(gy * gy, (k, k), sigma)
    angle = 0.5 * np.arctan2(2.0 * jxy, jxx - jyy) + math.pi * 0.5
    return np.cos(angle), np.sin(angle)


def compute_hybrid_flow(img_rgb: np.ndarray, sigma: float, curl_weight: float = 0.0, seed: int = 42):
    etx, ety = compute_tangent_flow(img_rgb, sigma=sigma)
    if curl_weight <= 0.01:
        return etx, ety
    h, w = img_rgb.shape[:2]
    ctx, cty = curl_flow_field(h, w, scale=95.0, seed=seed)
    gray = cv2.cvtColor(img_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    grad = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    edge_conf = np.clip(cv2.GaussianBlur(grad, (9, 9), 2.0) * 3.8, 0.0, 1.0)
    cw = curl_weight * (1.0 - edge_conf)
    sign = np.where((etx * ctx + ety * cty) < 0, -1.0, 1.0).astype(np.float32)
    tx = (1.0 - cw) * etx + cw * ctx * sign
    ty = (1.0 - cw) * ety + cw * cty * sign
    nrm = np.sqrt(tx * tx + ty * ty) + 1e-6
    return (tx / nrm).astype(np.float32), (ty / nrm).astype(np.float32)


def get_scale_target(target_rgb: np.ndarray, sigma: float) -> np.ndarray:
    if sigma <= 0.1:
        return target_rgb
    k = int(round(sigma * 3) * 2 + 1)
    return cv2.GaussianBlur(target_rgb, (k, k), sigma)


def extract_vertical_stops(target_rgb: np.ndarray, n_stops: int = 6) -> list:
    h = target_rgb.shape[0]
    stops = []
    for i in range(n_stops):
        y1, y2 = int(i * h / n_stops), int((i + 1) * h / n_stops)
        med = np.median(target_rgb[y1:y2].reshape(-1, 3), axis=0)
        stops.append(tuple(int(round(v)) for v in med))
    return stops


def reorder_lru_warm(palette: np.ndarray, hot_colors: list, tol: int = 9, color_space: str = "lab") -> np.ndarray:
    """Snaps near-matching colors to hot ribbon swatches & moves them to front for zero-popup hits."""
    if len(palette) == 0 or not hot_colors:
        return palette
    warm, cold = [], []
    if color_space == "lab":
        hot_labs = [rgb_tuple_to_lab(h) for h in hot_colors]
        max_de = tol * 0.44  # ~4.0 deltaE perceptual snap threshold (safe in dark shadows)
        for c in palette:
            ct = (int(c[0]), int(c[1]), int(c[2]))
            cl = rgb_tuple_to_lab(ct)
            best_h, best_d = None, 999.0
            for h_rgb, h_lab in zip(hot_colors, hot_labs):
                d = lab_delta_e(cl, h_lab)
                if d < best_d:
                    best_d, best_h = d, h_rgb
            if best_d <= max_de:
                warm.append(best_h)
            else:
                cold.append(ct)
    else:
        for c in palette:
            ct = (int(c[0]), int(c[1]), int(c[2]))
            best_h, best_d = None, 999
            for h in hot_colors:
                d = max(abs(ct[0] - h[0]), abs(ct[1] - h[1]), abs(ct[2] - h[2]))
                if d < best_d:
                    best_d, best_h = d, h
            if best_d <= tol:
                warm.append(best_h)
            else:
                cold.append(ct)
    return np.array(warm + cold, dtype=np.uint8)


def build_importance_map(target_rgb: np.ndarray, style: str, focus_ellipse=None):
    h, w = target_rgb.shape[:2]
    yy, xx = np.mgrid[0:h, 0:w]
    gray = cv2.cvtColor(target_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    grad = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    saliency = cv2.GaussianBlur(grad, (15, 15), 4.0)
    saliency = saliency / max(float(saliency.max()), 1e-5)

    W = (1.0 + 3.2 * saliency).astype(np.float32)
    if focus_ellipse is not None:
        fcx, fcy, frx, fry = focus_ellipse
    elif style == "portrait" or (style == "charcoal" and h > w):
        fcx, fcy, frx, fry = w * 0.48, h * 0.44, w * 0.28, h * 0.28
    else:
        fcx, fcy, frx, fry = w * 0.50, h * 0.50, w * 0.42, h * 0.40

    d_focus = ((xx - fcx) / max(frx, 1.0)) ** 2 + ((yy - fcy) / max(fry, 1.0)) ** 2
    focus_mask = np.clip(1.0 - np.maximum(0.0, d_focus - 0.65) / 0.45, 0.0, 1.0).astype(np.float32)

    if style == "portrait" or (style == "charcoal" and h > w):
        W = np.maximum(W, (1.0 + 7.5 * focus_mask).astype(np.float32))
        d_eyes = ((xx - fcx) / max(frx * 0.85, 1.0)) ** 2 + ((yy - (fcy - fry * 0.14)) / max(fry * 0.25, 1.0)) ** 2
        W = np.maximum(W, (1.0 + 16.0 * np.clip(1.0 - d_eyes, 0.0, 1.0)).astype(np.float32))
    else:
        W = np.maximum(W, (1.0 + 2.0 * focus_mask).astype(np.float32))

    detail_mask = np.clip(np.maximum(focus_mask * 0.85, 0.22 + 1.15 * saliency), 0.0, 1.0).astype(np.float32)
    micro_mask = focus_mask if (style == "portrait" or (style == "charcoal" and h > w)) else np.clip((saliency - 0.12) * 2.5, 0.0, 1.0).astype(np.float32)
    return W, focus_mask, detail_mask, micro_mask


def extract_kmeans_colors(target_rgb: np.ndarray, canvas_rgb: np.ndarray, weight: np.ndarray,
                          n_colors: int, seed: int = 42, color_space: str = "lab") -> list:
    if n_colors <= 0:
        return []
    if color_space == "lab":
        t_lab = rgb255_to_lab(target_rgb)
        c_lab = rgb255_to_lab(canvas_rgb)
        d = t_lab - c_lab
        err = d[:, :, 0] ** 2 + 1.35 * (d[:, :, 1] ** 2 + d[:, :, 2] ** 2)
    else:
        err = np.sum((target_rgb.astype(np.float32) - canvas_rgb.astype(np.float32)) ** 2, axis=2)

    score = (err * np.maximum(0.0, weight)).astype(np.float64)
    flat = score.ravel()
    total = float(flat.sum())
    if total <= 1e-6:
        return []
    rng = np.random.default_rng(seed)
    n_samples = min(20000, flat.size)
    idx = rng.choice(flat.size, size=n_samples, replace=True, p=flat / total)
    samples_rgb = target_rgb.reshape(-1, 3)[idx]
    K = min(n_colors, len(np.unique(samples_rgb, axis=0)))
    if K <= 0:
        return []

    if color_space == "lab":
        samples_lab = rgb255_to_lab(samples_rgb.reshape(-1, 1, 3)).reshape(-1, 3).astype(np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.35)
        _, _, centers_lab = cv2.kmeans(samples_lab, K, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
        centers_rgb_f = cv2.cvtColor(centers_lab.reshape(-1, 1, 3), cv2.COLOR_LAB2RGB).reshape(-1, 3)
        centers_rgb = np.clip(np.round(centers_rgb_f * 255.0), 0, 255).astype(np.uint8)
    else:
        samples_lab = cv2.cvtColor(samples_rgb.reshape(-1, 1, 3), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)
        criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 25, 0.5)
        _, _, centers_lab = cv2.kmeans(samples_lab, K, None, criteria, 3, cv2.KMEANS_PP_CENTERS)
        centers_u8 = np.clip(np.round(centers_lab), 0, 255).astype(np.uint8).reshape(-1, 1, 3)
        centers_rgb = cv2.cvtColor(centers_u8, cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return [tuple(int(v) for v in c) for c in centers_rgb]


def deduplicate_colors(colors: list, min_dist: float = 6.5, color_space: str = "lab") -> np.ndarray:
    unique = []
    if color_space == "lab":
        unique_lab = []
        min_de = min_dist * 0.62  # ~4.0 deltaE
        for c in colors:
            cl = rgb_tuple_to_lab(c)
            if all(lab_delta_e(cl, ul) >= min_de for ul in unique_lab):
                unique.append(c)
                unique_lab.append(cl)
    else:
        for c in colors:
            if all(math.dist(c, u) >= min_dist for u in unique):
                unique.append(c)
    return np.array(unique, dtype=np.uint8) if unique else np.zeros((0, 3), dtype=np.uint8)


def order_palette(colors: np.ndarray, target_rgb: np.ndarray, mode: str = "bg_to_fg") -> np.ndarray:
    if len(colors) <= 1:
        return colors
    h, w = target_rgb.shape[:2]
    t_flat = target_rgb.reshape(-1, 3).astype(np.float32)
    yy, xx = np.mgrid[0:h, 0:w]
    dist_c = np.sqrt(((xx - w * 0.5) / (w * 0.3)) ** 2 + ((yy - h * 0.45) / (h * 0.3)) ** 2).ravel()
    keys = []
    for c in colors:
        d_col = np.sum((t_flat - c.astype(np.float32)) ** 2, axis=1)
        near = d_col < 1100.0
        md = float(dist_c[near].mean()) if np.any(near) else 2.0
        lum = 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]
        keys.append((lum, -md) if mode == "dark_to_light" else (-md, lum * 0.002))
    return colors[sorted(range(len(colors)), key=lambda i: keys[i])]


# ==============================================================================
# REALISTIC PER-BRUSH FOOTPRINT KERNELS & LOCAL ALPHA STAMPS
# ==============================================================================
_KERNEL_CACHE = {}


def get_brush_kernel(brush_name: str, diameter: int) -> np.ndarray:
    """Returns a brush-matched spatial scoring kernel (soft feathered Watercolor, fuller Oil, slanted Calligraphy nib)."""
    key = (brush_name, int(diameter))
    if key not in _KERNEL_CACHE:
        if diameter <= 1:
            _KERNEL_CACHE[key] = np.ones((1, 1), dtype=np.float32)
        else:
            r = max(1, diameter // 2)
            y, x = np.ogrid[-r:r + 1, -r:r + 1]
            rad = max(1.0, diameter / 2.0)
            dist = np.sqrt((x * x + y * y).astype(np.float32)) / rad
            if brush_name == "watercolor":
                # Smooth cosine/Gaussian feathered falloff (models soft wet watercolor dispersion)
                m = np.clip(0.5 * (1.0 + np.cos(np.clip(dist, 0.0, 1.0) * math.pi)), 0.0, 1.0).astype(np.float32)
                m = np.where(dist <= 1.0, m ** 0.72, 0.0).astype(np.float32)
            elif brush_name == "oil":
                # Slightly fuller bristle footprint with softened edge
                m = np.clip(1.0 - np.maximum(0.0, dist - 0.72) / 0.34, 0.0, 1.0).astype(np.float32)
            elif brush_name in ("calligraphy_pen", "calligraphy_brush"):
                # Slanted 45-degree elliptical nib ('\' for pen, '/' for brush)
                ang = math.radians(45 if brush_name == "calligraphy_pen" else -45)
                xr = x * math.cos(ang) - y * math.sin(ang)
                yr = x * math.sin(ang) + y * math.cos(ang)
                m = ((xr / rad) ** 2 + (yr / max(0.8, rad * 0.28)) ** 2 <= 1.0).astype(np.float32)
            else:
                m = (dist <= 1.0).astype(np.float32)
            if m.sum() <= 1e-5:
                m[r, r] = 1.0
            _KERNEL_CACHE[key] = m
    return _KERNEL_CACHE[key]


def render_brush_stamp(brush_name: str, diameter: int, shifted: np.ndarray,
                       shape_hw: tuple, alpha: float, seed_val: int = 0) -> np.ndarray:
    """Renders a realistic local per-pixel alpha footprint matching MS Paint's actual brush physics."""
    bh, bw = shape_hw
    radius = max(1, diameter // 2) if diameter > 1 else 0
    local_mask = np.zeros((bh, bw), dtype=np.uint8)

    if diameter <= 1:
        if len(shifted) == 1:
            local_mask[int(shifted[0, 1]), int(shifted[0, 0])] = 255
        else:
            cv2.polylines(local_mask, [shifted], False, 255, thickness=1, lineType=cv2.LINE_8)
        return (local_mask.astype(np.float32) / 255.0) * alpha

    if brush_name in ("calligraphy_pen", "calligraphy_brush"):
        ang = 45 if brush_name == "calligraphy_pen" else -45
        ax1 = max(1, radius)
        ax2 = max(1, int(round(radius * 0.28)))
        if len(shifted) == 1:
            cv2.ellipse(local_mask, (int(shifted[0, 0]), int(shifted[0, 1])), (ax1, ax2), ang, 0, 360, 255, -1, cv2.LINE_AA)
        else:
            for i in range(len(shifted) - 1):
                p0, p1 = shifted[i], shifted[i + 1]
                steps = max(1, int(math.hypot(float(p1[0] - p0[0]), float(p1[1] - p0[1]))))
                for s in range(steps + 1):
                    t = s / steps
                    px = int(round(p0[0] + (p1[0] - p0[0]) * t))
                    py = int(round(p0[1] + (p1[1] - p0[1]) * t))
                    cv2.ellipse(local_mask, (px, py), (ax1, ax2), ang, 0, 360, 255, -1, cv2.LINE_AA)
        return (local_mask.astype(np.float32) / 255.0) * alpha

    if len(shifted) == 1:
        cv2.circle(local_mask, (int(shifted[0, 0]), int(shifted[0, 1])), max(1, radius), 255, -1, lineType=cv2.LINE_AA)
    else:
        thick = max(1, int(round(diameter * (1.06 if brush_name == "oil" else 1.0))))
        cv2.polylines(local_mask, [shifted], False, 255, thickness=thick, lineType=cv2.LINE_AA)

    mask_f = local_mask.astype(np.float32) / 255.0
    if brush_name == "watercolor" and diameter >= 5:
        # Soft feathered watercolor edges + tapered wet wash fade (eliminates harsh capsule ends!)
        k = max(3, int(round(diameter * 0.42)) | 1)
        soft = cv2.GaussianBlur(mask_f, (k, k), max(0.8, diameter * 0.16))
        # Subtle pigment pooling near outer rim + soft fade
        rim = np.clip(soft * (1.0 - soft) * 2.2, 0.0, 0.22)
        mask_f = np.clip(soft * 0.92 + rim * 0.35, 0.0, 1.0)
    elif brush_name == "oil" and diameter >= 5:
        # Organic bristle texture modulation along stroke direction
        if len(shifted) >= 2:
            vx = float(shifted[-1, 0] - shifted[0, 0])
            vy = float(shifted[-1, 1] - shifted[0, 1])
            nrm = math.hypot(vx, vy) + 1e-5
            nx, ny = -vy / nrm, vx / nrm
        else:
            nx, ny = 0.0, 1.0
        yy_l, xx_l = np.mgrid[0:bh, 0:bw].astype(np.float32)
        perp = xx_l * nx + yy_l * ny
        bristle = 0.84 + 0.16 * np.sin(perp * 2.3 + (seed_val % 17) * 0.7) * np.cos(perp * 1.1 + 0.4)
        k_o = max(3, int(round(diameter * 0.18)) | 1)
        mask_f = cv2.GaussianBlur(mask_f, (k_o, k_o), max(0.5, diameter * 0.06)) * bristle
    elif brush_name in ("crayon", "natural_pencil") and diameter >= 3:
        # Dry media paper-tooth grain
        yy_l, xx_l = np.mgrid[0:bh, 0:bw]
        tooth = (((xx_l * 73 + yy_l * 151 + seed_val * 29) & 31).astype(np.float32) / 31.0)
        mask_f = mask_f * (0.64 + 0.36 * tooth)

    return np.clip(mask_f, 0.0, 1.0) * alpha


# ==============================================================================
# CORE CLOSED-LOOP STROKE PLANNER (CIELAB + BRUSH REALISM + LAYER BUFFER SUPPORT)
# ==============================================================================
def plan_pass_strokes(target_rgb: np.ndarray, canvas_f: np.ndarray, W: np.ndarray,
                      tx: np.ndarray, ty: np.ndarray, palette: np.ndarray,
                      diameter: int, alpha: float, max_per_col: int, max_total: int,
                      min_gain_px: float, max_pts: int, region_mask: np.ndarray = None,
                      brush_name: str = "brush", color_space: str = "lab",
                      layer_rgba_f: np.ndarray = None):
    h, w = target_rgb.shape[:2]
    target_f = target_rgb.astype(np.float32)
    use_lab = (color_space == "lab")
    if use_lab:
        target_lab = rgb255_to_lab(target_f)
        target_chroma = np.sqrt(target_lab[:, :, 1] ** 2 + target_lab[:, :, 2] ** 2).astype(np.float32)
        canvas_lab = rgb255_to_lab(canvas_f)

    disk = get_brush_kernel(brush_name, diameter)
    disk_area = float(disk.sum())
    step_len = max(1.0, diameter * 0.45) if diameter > 1 else 1.2
    radius = max(1, diameter // 2) if diameter > 1 else 0
    W_eff = (W if region_mask is None else (W * region_mask)).astype(np.float32)
    mask_bin = (region_mask > 0.25) if region_mask is not None else None

    batches = []
    total_strokes = 0
    n_pal = max(1, len(palette))

    for c_idx, col in enumerate(palette):
        rem_cols = n_pal - c_idx
        rem_bud = max_total - total_strokes
        if rem_bud <= 0:
            break
        cap = min(max_per_col, max(10, int(rem_bud / rem_cols * 1.7)))
        col_f = col.astype(np.float32)

        c_new = (1.0 - alpha) * canvas_f + alpha * col_f
        if use_lab:
            col_lab = rgb_tuple_to_lab(col_f)
            col_chroma = float(math.hypot(float(col_lab[1]), float(col_lab[2])))
            old_c = np.sqrt(canvas_lab[:, :, 1] ** 2 + canvas_lab[:, :, 2] ** 2).astype(np.float32)
            e_old = compute_perceptual_error_sq(target_lab, canvas_lab, chroma_guard=False)
            c_new_lab = rgb255_to_lab(c_new)
            e_new = compute_perceptual_error_sq(target_lab, c_new_lab, target_chroma, old_c, col_chroma, chroma_guard=True)
        else:
            d_old = target_f - canvas_f
            e_old = np.sum(d_old * d_old, axis=2)
            d_new = target_f - c_new
            e_new = np.sum(d_new * d_new, axis=2)

        gain_map = ((e_old - e_new) * W_eff).astype(np.float32)
        if mask_bin is not None:
            # Penalize spillover outside semantic layer mask so strokes stay crisp inside layer boundaries!
            gain_map = np.where(mask_bin, gain_map, np.minimum(gain_map, -min_gain_px * 0.6))

        border_mode = cv2.BORDER_CONSTANT if mask_bin is not None else cv2.BORDER_REPLICATE
        score_map = gain_map.copy() if diameter <= 1 else cv2.filter2D(gain_map, cv2.CV_32F, disk, borderType=border_mode)
        if mask_bin is not None:
            score_map = np.where(mask_bin, score_map, -1e9)
        min_stroke_gain = min_gain_px * disk_area
        strokes_col = []

        for s_iter in range(cap):
            if total_strokes >= max_total:
                break
            idx = int(np.argmax(score_map))
            if float(score_map.ravel()[idx]) < min_stroke_gain:
                break
            y0, x0 = divmod(idx, w)

            def trace(sx, sy, sign):
                pts = []
                cx_p, cy_p = float(sx), float(sy)
                vx, vy = float(tx[sy, sx]) * sign, float(ty[sy, sx]) * sign
                for _s in range(max_pts // 2):
                    nx, ny = cx_p + vx * step_len, cy_p + vy * step_len
                    ix, iy = int(round(nx)), int(round(ny))
                    if ix < 0 or ix >= w or iy < 0 or iy >= h:
                        break
                    if mask_bin is not None and not mask_bin[iy, ix]:
                        break
                    if score_map[iy, ix] < min_stroke_gain * 0.28:
                        break
                    if not pts or (ix, iy) != pts[-1]:
                        pts.append((ix, iy))
                    ntx, nty = float(tx[iy, ix]), float(ty[iy, ix])
                    if ntx * vx + nty * vy < 0:
                        ntx, nty = -ntx, -nty
                    vx, vy = 0.65 * vx + 0.35 * ntx, 0.65 * vy + 0.35 * nty
                    nrm = math.hypot(vx, vy)
                    if nrm < 1e-4:
                        break
                    vx /= nrm; vy /= nrm
                    cx_p, cy_p = nx, ny
                return pts

            poly = list(reversed(trace(x0, y0, -1.0))) + [(x0, y0)] + trace(x0, y0, 1.0)
            clean = [poly[0]]
            for p in poly[1:]:
                if p != clean[-1]:
                    clean.append(p)
            poly = clean

            xs, ys = [p[0] for p in poly], [p[1] for p in poly]
            pad = radius + (4 if brush_name == "watercolor" else 2)
            bx1, by1 = max(0, min(xs) - pad), max(0, min(ys) - pad)
            bx2, by2 = min(w, max(xs) + pad + 1), min(h, max(ys) + pad + 1)
            shifted = np.array([(px - bx1, py - by1) for px, py in poly], dtype=np.int32)
            eff_a = render_brush_stamp(brush_name, diameter, shifted, (by2 - by1, bx2 - bx1), alpha, seed_val=c_idx * 997 + s_iter)

            rc = canvas_f[by1:by2, bx1:bx2]
            rw = W_eff[by1:by2, bx1:bx2]
            rc_new = rc * (1.0 - eff_a[:, :, None]) + col_f[None, None, :] * eff_a[:, :, None]

            if use_lab:
                rt_lab = target_lab[by1:by2, bx1:bx2]
                rc_lab = canvas_lab[by1:by2, bx1:bx2]
                rc_new_lab = rgb255_to_lab(rc_new)
                rt_c = target_chroma[by1:by2, bx1:bx2]
                ro_c = np.sqrt(rc_lab[:, :, 1] ** 2 + rc_lab[:, :, 2] ** 2).astype(np.float32)
                eo = compute_perceptual_error_sq(rt_lab, rc_lab, chroma_guard=False)
                en = compute_perceptual_error_sq(rt_lab, rc_new_lab, rt_c, ro_c, col_chroma, chroma_guard=True)
            else:
                rt = target_f[by1:by2, bx1:bx2]
                eo = np.sum((rt - rc) ** 2, axis=2)
                en = np.sum((rt - rc_new) ** 2, axis=2)

            if float(np.sum((eo - en) * rw)) < min_stroke_gain * 0.45:
                sr = max(1, radius)
                score_map[max(0, y0 - sr):min(h, y0 + sr + 1), max(0, x0 - sr):min(w, x0 + sr + 1)] = -1e9
                continue

            canvas_f[by1:by2, bx1:bx2] = rc_new
            if use_lab:
                canvas_lab[by1:by2, bx1:bx2] = rc_new_lab
            if layer_rgba_f is not None:
                # Porter-Duff "source over" onto simulated transparent layer buffer
                la_old = layer_rgba_f[by1:by2, bx1:bx2, 3:4]
                lrgb_old = layer_rgba_f[by1:by2, bx1:bx2, :3]
                sa = eff_a[:, :, None]
                la_new = sa + la_old * (1.0 - sa)
                lrgb_new = np.where(la_new > 1e-5, (col_f[None, None, :] * sa + lrgb_old * la_old * (1.0 - sa)) / np.maximum(la_new, 1e-5), lrgb_old)
                layer_rgba_f[by1:by2, bx1:bx2, :3] = lrgb_new
                layer_rgba_f[by1:by2, bx1:bx2, 3:4] = la_new

            strokes_col.append(poly)
            total_strokes += 1

            uy1, ux1 = max(0, by1 - radius - 1), max(0, bx1 - radius - 1)
            uy2, ux2 = min(h, by2 + radius + 1), min(w, bx2 + radius + 1)
            sc_u = canvas_f[uy1:uy2, ux1:ux2]
            sw_u = W_eff[uy1:uy2, ux1:ux2]
            sc_un = (1.0 - alpha) * sc_u + alpha * col_f
            if use_lab:
                st_lab = target_lab[uy1:uy2, ux1:ux2]
                sc_lab = canvas_lab[uy1:uy2, ux1:ux2]
                sc_un_lab = rgb255_to_lab(sc_un)
                st_c = target_chroma[uy1:uy2, ux1:ux2]
                so_c = np.sqrt(sc_lab[:, :, 1] ** 2 + sc_lab[:, :, 2] ** 2).astype(np.float32)
                se_o = compute_perceptual_error_sq(st_lab, sc_lab, chroma_guard=False)
                se_n = compute_perceptual_error_sq(st_lab, sc_un_lab, st_c, so_c, col_chroma, chroma_guard=True)
            else:
                st_u = target_f[uy1:uy2, ux1:ux2]
                se_o = np.sum((st_u - sc_u) ** 2, axis=2)
                se_n = np.sum((st_u - sc_un) ** 2, axis=2)

            local_gain = ((se_o - se_n) * sw_u).astype(np.float32)
            if mask_bin is not None:
                local_gain = np.where(mask_bin[uy1:uy2, ux1:ux2], local_gain, np.minimum(local_gain, -min_gain_px * 0.6))
            gain_map[uy1:uy2, ux1:ux2] = local_gain

            if diameter <= 1:
                score_map[uy1:uy2, ux1:ux2] = local_gain
            else:
                cy1, cx1 = max(0, uy1 - radius), max(0, ux1 - radius)
                cy2, cx2 = min(h, uy2 + radius), min(w, ux2 + radius)
                ss = cv2.filter2D(gain_map[cy1:cy2, cx1:cx2], cv2.CV_32F, disk, borderType=border_mode)
                score_map[uy1:uy2, ux1:ux2] = ss[uy1 - cy1:uy1 - cy1 + (uy2 - uy1), ux1 - cx1:ux1 - cx1 + (ux2 - ux1)]
            if mask_bin is not None:
                score_map[uy1:uy2, ux1:ux2] = np.where(mask_bin[uy1:uy2, ux1:ux2], score_map[uy1:uy2, ux1:ux2], -1e9)

        if strokes_col:
            ordered = [strokes_col[0]]
            rem = strokes_col[1:]
            while rem:
                lp = ordered[-1][-1]
                bj = min(range(len(rem)), key=lambda j: (rem[j][0][0] - lp[0]) ** 2 + (rem[j][0][1] - lp[1]) ** 2)
                ordered.append(rem.pop(bj))
            batches.append((tuple(int(v) for v in col), ordered))
    return batches


# ==============================================================================
# WEIGHTED VORONOI POINTILLISM / SEURAT DIVISIONIST STIPPLING ENGINE
# ==============================================================================
def _lloyd_voronoi_sites(density: np.ndarray, n_sites: int, seed: int = 42, n_iter: int = 2) -> np.ndarray:
    """Generates importance-weighted Centroidal Voronoi stipple sites (fast vectorized Lloyd relaxation)."""
    h, w = density.shape
    flat = np.maximum(0.0, density.ravel().astype(np.float64))
    tot = float(flat.sum())
    n_nonzero = int(np.count_nonzero(flat > 0.0))
    if tot <= 1e-6 or n_sites <= 0 or n_nonzero == 0:
        return np.zeros((0, 2), dtype=np.int32)
    rng = np.random.default_rng(seed)
    idx = rng.choice(flat.size, size=min(n_sites, n_nonzero), replace=False, p=flat / tot)
    ys, xs = np.divmod(idx, w)
    pts = np.stack([xs.astype(np.float32), ys.astype(np.float32)], axis=1)

    # Fast downsampled Lloyd relaxation for even organic stipple spacing
    scale = 2 if (w >= 480 and h >= 270) else 1
    hs, ws = max(16, h // scale), max(16, w // scale)
    dens_s = cv2.resize(density.astype(np.float32), (ws, hs), interpolation=cv2.INTER_AREA)
    yy_s, xx_s = np.mgrid[0:hs, 0:ws].astype(np.float32)

    for _ in range(n_iter):
        # Assign each pixel to nearest stipple site via OpenCV Voronoi distanceTransformWithLabels
        seed_img = np.ones((hs, ws), dtype=np.uint8)
        px_i = np.clip(np.round(pts[:, 0] / scale).astype(np.int32), 0, ws - 1)
        py_i = np.clip(np.round(pts[:, 1] / scale).astype(np.int32), 0, hs - 1)
        seed_img[py_i, px_i] = 0
        _, labels = cv2.distanceTransformWithLabels(seed_img, cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL)
        max_l = int(labels.max())
        if max_l <= 0:
            break
        w_flat = dens_s.ravel()
        l_flat = labels.ravel()
        sum_w = np.bincount(l_flat, weights=w_flat, minlength=max_l + 1)
        sum_x = np.bincount(l_flat, weights=w_flat * xx_s.ravel(), minlength=max_l + 1)
        sum_y = np.bincount(l_flat, weights=w_flat * yy_s.ravel(), minlength=max_l + 1)
        site_l = labels[py_i, px_i]
        valid = sum_w[site_l] > 1e-5
        pts[valid, 0] = np.clip((sum_x[site_l[valid]] / sum_w[site_l[valid]]) * scale, 1, w - 2)
        pts[valid, 1] = np.clip((sum_y[site_l[valid]] / sum_w[site_l[valid]]) * scale, 1, h - 2)

    return np.round(pts).astype(np.int32)


def plan_pointillism_pass(target_rgb: np.ndarray, canvas_f: np.ndarray, W: np.ndarray,
                          palette: np.ndarray, diameter: int, alpha: float,
                          n_sites: int, division_jitter: float = 0.0,
                          region_mask: np.ndarray = None, brush_name: str = "oil",
                          seed: int = 42, layer_rgba_f: np.ndarray = None,
                          color_space: str = "lab"):
    """
    Plans Weighted Voronoi / Seurat Divisionist stipple dabs:
    assigns each Lloyd-relaxed site to its best CIELAB palette pigment (with optional optical warm/cool split)
    and accepts only dabs that perceptually improve the active dab footprint (with Chroma-Overshoot Guard!).
    """
    h, w = target_rgb.shape[:2]
    if len(palette) == 0 or n_sites <= 0:
        return []
    use_lab = (color_space == "lab")
    t_lab = rgb255_to_lab(target_rgb)
    t_chroma = np.sqrt(t_lab[:, :, 1] ** 2 + t_lab[:, :, 2] ** 2).astype(np.float32)
    c_lab = rgb255_to_lab(canvas_f)
    de2 = np.sum((t_lab - c_lab) ** 2, axis=2)
    # Blend perceptual error with baseline coverage density so open areas still receive rich pointillist texture
    dens = (np.sqrt(de2 + 4.0) + 1.5) * W
    if region_mask is not None:
        dens = dens * region_mask

    # Scale site budget sensibly for non-960x540 canvases (prevents starvation on HD or oversaturation on tiny canvases)
    area_scale = max(0.28, min(1.5, math.sqrt((w * h) / (960.0 * 540.0))))
    eff_sites = max(40, int(round(n_sites * area_scale)))
    sites = _lloyd_voronoi_sites(dens, n_sites=eff_sites, seed=seed, n_iter=2)
    if len(sites) == 0:
        return []

    pal_lab = rgb255_to_lab(palette.reshape(-1, 1, 3)).reshape(-1, 3)
    pal_chroma = np.sqrt(pal_lab[:, 1] ** 2 + pal_lab[:, 2] ** 2).astype(np.float32)
    rng = np.random.default_rng(seed + 77)
    radius = max(1, diameter // 2) if diameter > 1 else 0
    buckets = {i: [] for i in range(len(palette))}

    for x0, y0 in sites:
        tgt_l = t_lab[y0, x0].copy()
        if division_jitter > 0.0:
            # Seurat optical divisionism: nudge a*/b* subtly so neighboring dots vibrate optically!
            tgt_l[1] += float(rng.uniform(-division_jitter, division_jitter))
            tgt_l[2] += float(rng.uniform(-division_jitter, division_jitter))
        dists = np.sum((pal_lab - tgt_l[None, :]) ** 2, axis=1)
        best_c = int(np.argmin(dists))
        col_f = palette[best_c].astype(np.float32)
        col_c = float(pal_chroma[best_c])

        pad = radius + 2
        bx1, by1 = max(0, x0 - pad), max(0, y0 - pad)
        bx2, by2 = min(w, x0 + pad + 1), min(h, y0 + pad + 1)
        shifted = np.array([[x0 - bx1, y0 - by1]], dtype=np.int32)
        eff_a = render_brush_stamp(brush_name, diameter, shifted, (by2 - by1, bx2 - bx1), alpha, seed_val=x0 * 31 + y0)
        active = eff_a > 0.04
        if not np.any(active):
            continue
        rc = canvas_f[by1:by2, bx1:bx2]
        rc_new = rc * (1.0 - eff_a[:, :, None]) + col_f[None, None, :] * eff_a[:, :, None]

        rt_l = t_lab[by1:by2, bx1:bx2]
        rc_l = c_lab[by1:by2, bx1:bx2]
        rn_l = rgb255_to_lab(rc_new)
        rw = W[by1:by2, bx1:bx2]
        if use_lab:
            rt_c = t_chroma[by1:by2, bx1:bx2]
            ro_c = np.sqrt(rc_l[:, :, 1] ** 2 + rc_l[:, :, 2] ** 2).astype(np.float32)
            eo_m = compute_perceptual_error_sq(rt_l, rc_l, chroma_guard=False) * rw
            en_m = compute_perceptual_error_sq(rt_l, rn_l, rt_c, ro_c, col_c, chroma_guard=True) * rw
        else:
            eo_m = np.sum((target_rgb[by1:by2, bx1:bx2].astype(np.float32) - rc) ** 2, axis=2) * rw
            en_m = np.sum((target_rgb[by1:by2, bx1:bx2].astype(np.float32) - rc_new) ** 2, axis=2) * rw

        eo = float(np.sum(eo_m[active]))
        en = float(np.sum(en_m[active]))
        if en < eo * 0.995:
            canvas_f[by1:by2, bx1:bx2] = rc_new
            c_lab[by1:by2, bx1:bx2] = rn_l
            if layer_rgba_f is not None:
                la_old = layer_rgba_f[by1:by2, bx1:bx2, 3:4]
                lrgb_old = layer_rgba_f[by1:by2, bx1:bx2, :3]
                sa = eff_a[:, :, None]
                la_new = sa + la_old * (1.0 - sa)
                layer_rgba_f[by1:by2, bx1:bx2, :3] = np.where(la_new > 1e-5, (col_f[None, None, :] * sa + lrgb_old * la_old * (1.0 - sa)) / np.maximum(la_new, 1e-5), lrgb_old)
                layer_rgba_f[by1:by2, bx1:bx2, 3:4] = la_new
            buckets[best_c].append([(int(x0), int(y0))])

    batches = []
    for c_idx, pts_list in buckets.items():
        if not pts_list:
            continue
        # Fast spatial nearest-neighbor order so live MS Paint cursor glides smoothly
        ordered = [pts_list[0]]
        rem = pts_list[1:]
        while rem:
            lp = ordered[-1][0]
            bj = min(range(len(rem)), key=lambda j: (rem[j][0][0] - lp[0]) ** 2 + (rem[j][0][1] - lp[1]) ** 2)
            ordered.append(rem.pop(bj))
        batches.append((tuple(int(v) for v in palette[c_idx]), ordered))
    return batches


# ==============================================================================
# TRUE 4-LAYER SEMANTIC DECOMPOSITION (WORLD-NATIVE OR AUTOMATIC UNIVERSAL)
# ==============================================================================
def auto_decompose_layers(target_rgb: np.ndarray, focus_mask: np.ndarray, detail_mask: np.ndarray,
                          explicit_focus: bool = False) -> list:
    """
    Universal 4-layer semantic decomposition for ANY reference image or legacy world:
      - Layer 1: Sky / Atmosphere (inpainted clean backdrop with hero colors removed!)
      - Layer 2: Midground / Terrain / Water (non-hero context with smooth saliency transition, no knife-cuts!)
      - Layer 3: Hero Subject (CIELAB border-contrast + saliency tight mask -> works for off-center heroes!)
      - Layer 4: Lighting / Local Specular Highlights / Crisp Rim Details (excludes flat bright skies!)
    """
    h, w = target_rgb.shape[:2]
    gray = cv2.cvtColor(target_rgb, cv2.COLOR_RGB2GRAY).astype(np.float32) / 255.0
    grad = cv2.magnitude(cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3), cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3))
    grad_n = grad / max(float(grad.max()), 1e-5)

    lab = rgb255_to_lab(target_rgb)
    # Estimate background LAB distribution from top & outer upper border strips
    top_strip = lab[:max(4, int(h * 0.12)), :, :].reshape(-1, 3)
    left_strip = lab[:int(h * 0.65), :max(4, int(w * 0.08)), :].reshape(-1, 3)
    right_strip = lab[:int(h * 0.65), w - max(4, int(w * 0.08)):, :].reshape(-1, 3)
    bg_samples = np.vstack([top_strip, left_strip, right_strip])
    bg_med = np.median(bg_samples, axis=0)
    d_bg = lab - bg_med[None, None, :]
    bg_dist = np.sqrt(0.45 * d_bg[:, :, 0] ** 2 + d_bg[:, :, 1] ** 2 + d_bg[:, :, 2] ** 2)
    bg_dist_n = np.clip(bg_dist / max(float(np.percentile(bg_dist, 96)), 12.0), 0.0, 1.0)

    chroma = np.sqrt(lab[:, :, 1] ** 2 + lab[:, :, 2] ** 2)
    chroma_n = np.clip(chroma / max(float(np.percentile(chroma, 96)), 15.0), 0.0, 1.0)
    edge_density = cv2.GaussianBlur(np.clip(grad_n * 2.8, 0.0, 1.0), (25, 25), 7.0)
    edge_density = edge_density / max(float(edge_density.max()), 1e-5)

    # Hero score: driven by real visual saliency (border contrast + edges + chroma), gentle focus prior unless --focus given
    if explicit_focus:
        hero_raw = 0.55 * focus_mask + 0.25 * bg_dist_n + 0.20 * edge_density
    else:
        hero_raw = 0.42 * bg_dist_n + 0.34 * edge_density + 0.14 * chroma_n + 0.10 * focus_mask
    hero_s = cv2.GaussianBlur(hero_raw.astype(np.float32), (17, 17), 4.5)

    # Adaptive threshold targeting top ~28% most salient region (tight mask, zero halo dilation!)
    thr = float(np.percentile(hero_s, 72))
    l3_u8 = (hero_s >= max(thr, 0.28)).astype(np.uint8) * 255
    k_morph = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    l3_u8 = cv2.morphologyEx(l3_u8, cv2.MORPH_CLOSE, k_morph)
    l3_u8 = cv2.morphologyEx(l3_u8, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)))
    l3_mask = (l3_u8 > 127).astype(np.float32)
    if float(l3_mask.mean()) < 0.05:
        l3_mask = (hero_s >= float(np.percentile(hero_s, 80))).astype(np.float32)

    # Layer 1: Clean backdrop with hero subject fast-inpainted away so hero accents don't pollute Layer 1!
    l1_mask = np.ones((h, w), dtype=np.float32)
    sw_in, sh_in = max(64, w // 4), max(64, h // 4)
    small_rgb = cv2.resize(target_rgb, (sw_in, sh_in), interpolation=cv2.INTER_AREA)
    small_m = cv2.resize((l3_mask * 255).astype(np.uint8), (sw_in, sh_in), interpolation=cv2.INTER_NEAREST)
    small_m = cv2.dilate(small_m, np.ones((5, 5), np.uint8), iterations=1)
    if np.any(small_m > 0) and np.mean(small_m > 0) < 0.72:
        inpainted = cv2.inpaint(small_rgb, small_m, 5, cv2.INPAINT_TELEA)
        l1_target = cv2.GaussianBlur(cv2.resize(inpainted, (w, h), interpolation=cv2.INTER_CUBIC), (13, 13), 3.2)
    else:
        l1_target = cv2.GaussianBlur(target_rgb, (15, 15), 4.0)

    # Layer 2: Midground / Terrain / Surrounding context (non-hero areas with structure or departure from top sky)
    sky_med = np.median(top_strip, axis=0)
    d_sky = np.sqrt(np.sum((lab - sky_med[None, None, :]) ** 2, axis=2))
    not_sky = np.clip((d_sky - 14.0) / 18.0, 0.0, 1.0)
    mid_score = cv2.GaussianBlur(np.maximum(not_sky, edge_density * 0.9), (15, 15), 4.0)
    l2_mask = ((mid_score > 0.35) & (l3_mask < 0.5)).astype(np.float32)
    if float(l2_mask.mean()) < 0.08:
        l2_mask = (1.0 - l3_mask).astype(np.float32)

    # Layer 4: Local specular highlights & crisp high-gradient rims (local contrast excludes flat bright skies!)
    local_bg = cv2.GaussianBlur(gray, (31, 31), 9.0)
    local_hi = ((gray - local_bg) > 0.11) & (gray > 0.52)
    crisp_rim = (grad_n > 0.25) & (detail_mask > 0.35)
    l4_u8 = (local_hi | crisp_rim).astype(np.uint8) * 255
    l4_mask = (cv2.dilate(l4_u8, np.ones((3, 3), np.uint8)) > 127).astype(np.float32)

    return [
        {"name": "L1_SkyAtmosphere",     "target": l1_target,  "mask": l1_mask},
        {"name": "L2_MidgroundTerrain",  "target": target_rgb, "mask": l2_mask},
        {"name": "L3_HeroSubject",       "target": target_rgb, "mask": l3_mask},
        {"name": "L4_LightingDetails",   "target": target_rgb, "mask": l4_mask},
    ]


def build_multilayer_pass_plan(layers: list, style: str, use_pyramid: bool = True, curl_base: float = 0.0) -> list:
    """Creates a clean 4-layer semantic pass schedule with native Paint layer transitions and isolated palettes."""
    p = 1.0 if use_pyramid else 0.0
    cw = max(curl_base, 0.55 if style == "curl-impasto" else 0.0)
    plan = []

    # Layer 1 (index 0): Sky & Atmosphere — silky broad Watercolor + Oil washes
    l1 = layers[0]
    plan += [
        dict(layer_idx=0, layer_name=l1["name"], layer_target=l1["target"], mask=l1["mask"],
             name="L1_SkyWash",       tool="brush", brush="watercolor", diam=44, alpha=0.52, sigma=8.5*p, curl=cw,      n_col=12, max_pc=45, max_tot=320, min_g=48.0, max_pts=14, order="bg_to_fg"),
        dict(layer_idx=0, layer_name=l1["name"], layer_target=l1["target"], mask=l1["mask"],
             name="L1_CloudVolume",   tool="brush", brush="oil",        diam=23, alpha=0.54, sigma=4.2*p, curl=cw*0.8,  n_col=14, max_pc=55, max_tot=460, min_g=42.0, max_pts=12, order="bg_to_fg"),
        dict(layer_idx=0, layer_name=l1["name"], layer_target=l1["target"], mask=l1["mask"],
             name="L1_SkyGlaze",      tool="brush", brush="watercolor", diam=19, alpha=0.38, sigma=2.2*p, curl=cw*0.5,  n_col=12, max_pc=60, max_tot=380, min_g=26.0, max_pts=10, order="bg_to_fg"),
        dict(layer_idx=0, layer_name=l1["name"], layer_target=l1["target"], mask=l1["mask"],
             name="L1_CloudFine",     tool="brush", brush="watercolor", diam=12, alpha=0.40, sigma=0.8*p, curl=cw*0.3,  n_col=14, max_pc=65, max_tot=420, min_g=22.0, max_pts=9,  order="bg_to_fg"),
    ]

    # Layer 2 (index 1): Midground / Archipelago / Terrain / Water
    if len(layers) >= 2:
        l2 = layers[1]
        plan += [
            dict(layer_idx=1, layer_name=l2["name"], layer_target=l2["target"], mask=l2["mask"],
                 name="L2_MidBroad",   tool="brush", brush="oil",        diam=19, alpha=0.62, sigma=2.0*p, curl=cw*0.3, n_col=12, max_pc=55, max_tot=340, min_g=32.0, max_pts=10, order="dark_to_light"),
            dict(layer_idx=1, layer_name=l2["name"], layer_target=l2["target"], mask=l2["mask"],
                 name="L2_MidSculpt",  tool="brush", brush="brush",      diam=7,  alpha=0.66, sigma=0.0,   curl=0.0,    n_col=14, max_pc=75, max_tot=520, min_g=20.0, max_pts=7,  order="dark_to_light"),
        ]

    # Layer 3 (index 2): Hero Subject (strictly isolated palette -> zero color bleed!)
    if len(layers) >= 3:
        l3 = layers[2]
        plan += [
            dict(layer_idx=2, layer_name=l3["name"], layer_target=l3["target"], mask=l3["mask"],
                 name="L3_HeroBlock",  tool="brush",  brush="oil",        diam=19, alpha=0.68, sigma=2.2*p, curl=cw*0.2, n_col=16, max_pc=65,  max_tot=460,  min_g=28.0, max_pts=10, order="dark_to_light"),
            dict(layer_idx=2, layer_name=l3["name"], layer_target=l3["target"], mask=l3["mask"],
                 name="L3_HeroPlanes", tool="brush",  brush="oil",        diam=12, alpha=0.66, sigma=0.8*p, curl=0.0,    n_col=18, max_pc=80,  max_tot=680,  min_g=22.0, max_pts=8,  order="dark_to_light"),
            dict(layer_idx=2, layer_name=l3["name"], layer_target=l3["target"], mask=l3["mask"],
                 name="L3_HeroSculpt", tool="brush",  brush="brush",      diam=7,  alpha=0.68, sigma=0.0,   curl=0.0,    n_col=20, max_pc=95,  max_tot=900,  min_g=16.0, max_pts=6,  order="dark_to_light"),
            dict(layer_idx=2, layer_name=l3["name"], layer_target=l3["target"], mask=l3["mask"],
                 name="L3_HeroCrisp",  tool="brush",  brush="brush",      diam=3,  alpha=0.78, sigma=0.0,   curl=0.0,    n_col=20, max_pc=120, max_tot=1150, min_g=12.0, max_pts=5,  order="dark_to_light"),
            dict(layer_idx=2, layer_name=l3["name"], layer_target=l3["target"], mask=l3["mask"],
                 name="L3_HeroMicro",  tool="pencil", brush="brush",      diam=1,  alpha=0.82, sigma=0.0,   curl=0.0,    n_col=14, max_pc=140, max_tot=750,  min_g=70.0, max_pts=5,  order="dark_to_light"),
        ]

    # Layer 4 (index 3): Lighting / Rim-Glow / Windows / Silhouettes / Micro-Sparkles
    if len(layers) >= 4:
        l4 = layers[3]
        plan += [
            dict(layer_idx=3, layer_name=l4["name"], layer_target=l4["target"], mask=l4["mask"],
                 name="L4_GlowAndRim", tool="brush",  brush="watercolor", diam=10, alpha=0.44, sigma=0.8*p, curl=0.0, n_col=10, max_pc=65,  max_tot=260, min_g=22.0, max_pts=8, order="dark_to_light"),
            dict(layer_idx=3, layer_name=l4["name"], layer_target=l4["target"], mask=l4["mask"],
                 name="L4_CrispIcons", tool="brush",  brush="brush",      diam=3,  alpha=0.84, sigma=0.0,   curl=0.0, n_col=14, max_pc=110, max_tot=620, min_g=14.0, max_pts=5, order="dark_to_light"),
            dict(layer_idx=3, layer_name=l4["name"], layer_target=l4["target"], mask=l4["mask"],
                 name="L4_MicroLight", tool="pencil", brush="brush",      diam=1,  alpha=0.92, sigma=0.0,   curl=0.0, n_col=10, max_pc=160, max_tot=850, min_g=65.0, max_pts=5, order="dark_to_light"),
        ]
    return plan


# ==============================================================================
# INK-AND-WASH CONTOUR EXTRACTOR & STYLE PASS PLANS
# ==============================================================================
def extract_ink_wash_strokes(target_rgb: np.ndarray, max_primary: int = 340, max_fine: int = 440, max_hatch: int = 260):
    h, w = target_rgb.shape[:2]
    # Light bilateral denoise keeps crisp architectural/organic edges while killing noisy cobblestone/sky speckles!
    clean_rgb = cv2.bilateralFilter(target_rgb, d=7, sigmaColor=36, sigmaSpace=7)
    gray = cv2.cvtColor(clean_rgb, cv2.COLOR_RGB2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0.7)

    def contours_to_clean_polys(cnts, eps, min_len, max_count):
        out = []
        for c in sorted(cnts, key=lambda x: len(x), reverse=True):
            if len(c) < min_len:
                continue
            pts_raw = c[: max(2, len(c) // 2 + 1)].reshape(-1, 2)
            approx = cv2.approxPolyDP(pts_raw.reshape(-1, 1, 2), epsilon=eps, closed=False).reshape(-1, 2)
            seg = [(int(approx[0][0]), int(approx[0][1]))]
            for p in approx[1:]:
                pt = (int(p[0]), int(p[1]))
                if math.hypot(pt[0] - seg[-1][0], pt[1] - seg[-1][1]) > 24.0:
                    if len(seg) >= 2:
                        out.append(seg)
                    seg = [pt]
                else:
                    seg.append(pt)
            if len(seg) >= 2:
                out.append(seg)
            if len(out) >= max_count:
                break
        return out[:max_count]

    edges_hi = cv2.Canny(blur, 95, 205)
    cnts_hi, _ = cv2.findContours(edges_hi, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    primary = contours_to_clean_polys(cnts_hi, eps=1.5, min_len=16, max_count=max_primary)

    g1 = cv2.GaussianBlur(gray.astype(np.float32), (3, 3), 0.9)
    g2 = cv2.GaussianBlur(gray.astype(np.float32), (7, 7), 2.1)
    xdog = ((g1 - 0.96 * g2) < -4.2).astype(np.uint8) * 255
    edges_lo = cv2.bitwise_and(cv2.Canny(blur, 42, 115), cv2.bitwise_not(cv2.dilate(edges_hi, np.ones((3, 3), np.uint8))))
    edges_fine = cv2.bitwise_or(edges_lo, cv2.Canny(xdog, 55, 160))
    cnts_lo, _ = cv2.findContours(edges_fine, cv2.RETR_LIST, cv2.CHAIN_APPROX_NONE)
    fine = contours_to_clean_polys(cnts_lo, eps=1.3, min_len=14, max_count=max_fine)

    # Restrict shadow crosshatching to genuine deep shadowed structures (exclude smooth dark twilight skies!)
    grad = cv2.magnitude(cv2.Sobel(gray.astype(np.float32), cv2.CV_32F, 1, 0, ksize=3),
                         cv2.Sobel(gray.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3))
    local_struct = cv2.GaussianBlur(grad, (21, 21), 6.0)
    hatches = []
    dark = (gray < 82) & (local_struct > 18.0)
    step_sp = max(7, h // 64)
    for y in range(int(h * 0.14), h - 6, step_sp):
        x = 6
        while x < w - 12:
            if dark[y, x]:
                seg = [(x, y)]
                cx, cy = x, y
                for _ in range(14):
                    nx, ny = cx + 2, cy - 2
                    if nx >= w - 4 or ny < 4 or not dark[ny, nx]:
                        break
                    seg.append((nx, ny))
                    cx, cy = nx, ny
                if len(seg) >= 4:
                    hatches.append([seg[0], seg[-1]])
                x += 12
            else:
                x += 4
            if len(hatches) >= max_hatch:
                break
        if len(hatches) >= max_hatch:
            break

    def order_nn(polys):
        if len(polys) <= 1:
            return polys
        out = [polys[0]]
        rem = polys[1:]
        while rem:
            lp = out[-1][-1]
            bj = min(range(len(rem)), key=lambda j: (rem[j][0][0] - lp[0]) ** 2 + (rem[j][0][1] - lp[1]) ** 2)
            out.append(rem.pop(bj))
        return out

    return order_nn(primary), order_nn(fine), order_nn(hatches)


def compute_psnr(target: np.ndarray, pred: np.ndarray, mask: np.ndarray = None) -> float:
    diff = (target.astype(np.float64) - pred.astype(np.float64)) ** 2
    mse = float(np.mean(diff[mask > 0.5])) if (mask is not None and np.any(mask > 0.5)) else float(np.mean(diff))
    return 10.0 * math.log10(255.0 * 255.0 / max(mse, 1e-9))


def style_pass_plan(style: str, focus_mask: np.ndarray, detail_mask: np.ndarray, micro_mask: np.ndarray,
                    use_pyramid: bool = True, curl_base: float = 0.0):
    p = 1.0 if use_pyramid else 0.0
    if style == "portrait":
        return [
            dict(name="P1_Underpainting",   tool="brush",  brush="brush", diam=44, alpha=1.00, sigma=8.0*p, curl=0.0, n_col=16, max_pc=45,  max_tot=320,  min_g=110.0, max_pts=12, mask=None,        order="bg_to_fg"),
            dict(name="P2_BroadForms",      tool="brush",  brush="brush", diam=24, alpha=0.68, sigma=4.0*p, curl=0.0, n_col=22, max_pc=55,  max_tot=560,  min_g=80.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P3_SoftGlaze",       tool="brush",  brush="brush", diam=18, alpha=0.34, sigma=2.5*p, curl=0.0, n_col=20, max_pc=65,  max_tot=620,  min_g=28.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P4_MediumPlanes",    tool="brush",  brush="brush", diam=12, alpha=0.54, sigma=1.2*p, curl=0.0, n_col=24, max_pc=80,  max_tot=1150, min_g=28.0,  max_pts=8,  mask=None,        order="bg_to_fg"),
            dict(name="P5_FineSculpting",   tool="brush",  brush="brush", diam=7,  alpha=0.50, sigma=0.0,   curl=0.0, n_col=24, max_pc=95,  max_tot=1450, min_g=18.0,  max_pts=6,  mask=None,        order="bg_to_fg"),
            dict(name="P6_SilkSkinGlaze",   tool="brush",  brush="brush", diam=7,  alpha=0.26, sigma=0.0,   curl=0.0, n_col=20, max_pc=90,  max_tot=800,  min_g=10.0,  max_pts=6,  mask=focus_mask,  order="dark_to_light"),
            dict(name="P7_FullSilkBridge",  tool="brush",  brush="brush", diam=5,  alpha=0.48, sigma=0.0,   curl=0.0, n_col=24, max_pc=105, max_tot=1500, min_g=14.0,  max_pts=6,  mask=None,        order="dark_to_light"),
            dict(name="P8_CrispLikeness",   tool="brush",  brush="brush", diam=3,  alpha=0.60, sigma=0.0,   curl=0.0, n_col=24, max_pc=125, max_tot=1800, min_g=13.0,  max_pts=5,  mask=detail_mask, order="dark_to_light"),
            dict(name="P9_FaceUltraSculpt", tool="brush",  brush="brush", diam=2,  alpha=0.66, sigma=0.0,   curl=0.0, n_col=22, max_pc=130, max_tot=1500, min_g=14.0,  max_pts=5,  mask=focus_mask,  order="dark_to_light"),
            dict(name="P10_MicroPencil",    tool="pencil", brush="brush", diam=1,  alpha=0.70, sigma=0.0,   curl=0.0, n_col=20, max_pc=165, max_tot=2000, min_g=60.0,  max_pts=5,  mask=micro_mask,  order="dark_to_light"),
            dict(name="P11_Catchlights",    tool="pencil", brush="brush", diam=1,  alpha=0.94, sigma=0.0,   curl=0.0, n_col=10, max_pc=120, max_tot=550,  min_g=95.0,  max_pts=4,  mask=micro_mask,  order="dark_to_light"),
        ]
    elif style in ("oil-watercolor", "curl-impasto"):
        cw = max(curl_base, 0.65 if style == "curl-impasto" else 0.0)
        return [
            dict(name="P1_WatercolorWash",  tool="brush",  brush="watercolor", diam=42, alpha=0.50, sigma=9.5*p, curl=cw,       n_col=12, max_pc=45,  max_tot=340,  min_g=55.0,  max_pts=14, mask=None,        order="bg_to_fg"),
            dict(name="P2_OilBroadSwirls",  tool="brush",  brush="oil",        diam=23, alpha=0.58, sigma=4.8*p, curl=cw*0.85,  n_col=16, max_pc=55,  max_tot=580,  min_g=48.0,  max_pts=12, mask=None,        order="bg_to_fg"),
            dict(name="P3_WatercolorGlaze", tool="brush",  brush="watercolor", diam=19, alpha=0.38, sigma=3.2*p, curl=cw*0.65,  n_col=14, max_pc=65,  max_tot=520,  min_g=26.0,  max_pts=11, mask=None,        order="bg_to_fg"),
            dict(name="P4_OilImpasto",      tool="brush",  brush="oil",        diam=13, alpha=0.60, sigma=1.4*p, curl=cw*0.45,  n_col=18, max_pc=75,  max_tot=920,  min_g=26.0,  max_pts=9,  mask=None,        order="dark_to_light"),
            dict(name="P5_FineSculpt",      tool="brush",  brush="brush",      diam=8,  alpha=0.58, sigma=0.0,   curl=cw*0.20,  n_col=20, max_pc=85,  max_tot=1100, min_g=22.0,  max_pts=7,  mask=detail_mask, order="dark_to_light"),
            dict(name="P6_CrispDetails",    tool="brush",  brush="brush",      diam=3,  alpha=0.72, sigma=0.0,   curl=0.0,       n_col=18, max_pc=115, max_tot=1250, min_g=16.0,  max_pts=5,  mask=detail_mask, order="dark_to_light"),
            dict(name="P7_MicroSparkles",   tool="pencil", brush="brush",      diam=1,  alpha=0.88, sigma=0.0,   curl=0.0,       n_col=10, max_pc=160, max_tot=1450, min_g=90.0,  max_pts=5,  mask=micro_mask,  order="dark_to_light"),
        ]
    elif style == "pointillism":
        return [
            dict(name="P1_LinenWash",       mode="stroke",  tool="brush",  brush="watercolor", diam=38, alpha=0.56, sigma=9.5*p,  curl=0.0, n_col=12, max_pc=45, max_tot=340, min_g=42.0, max_pts=12, mask=None,        order="bg_to_fg"),
            dict(name="P2_VoronoiBroad",    mode="stipple", tool="brush",  brush="brush",      diam=12, alpha=0.82, sigma=2.8*p,  curl=0.0, n_col=18, n_sites=2400, div_jit=7.0, mask=None,        order="bg_to_fg"),
            dict(name="P3_DivisionistMid",  mode="stipple", tool="brush",  brush="brush",      diam=7,  alpha=0.86, sigma=0.8*p,  curl=0.0, n_col=22, n_sites=3200, div_jit=5.5, mask=None,        order="dark_to_light"),
            dict(name="P4_FocalStipples",   mode="stipple", tool="brush",  brush="brush",      diam=3,  alpha=0.90, sigma=0.0,    curl=0.0, n_col=22, n_sites=3600, div_jit=3.0, mask=detail_mask, order="dark_to_light"),
            dict(name="P5_SparkleMicro",    mode="stipple", tool="pencil", brush="brush",      diam=1,  alpha=0.92, sigma=0.0,    curl=0.0, n_col=12, n_sites=1600, div_jit=0.0, mask=micro_mask,  order="dark_to_light"),
        ]
    elif style == "ink-wash":
        return [
            dict(name="L1_PaperWash",      tool="brush", brush="watercolor", diam=44, alpha=0.54, sigma=8.0*p, curl=curl_base,     n_col=14, max_pc=55, max_tot=440, min_g=42.0, max_pts=14, mask=None,        order="bg_to_fg"),
            dict(name="L1_LuminousForms",  tool="brush", brush="watercolor", diam=23, alpha=0.52, sigma=3.5*p, curl=curl_base*0.6, n_col=18, max_pc=65, max_tot=620, min_g=32.0, max_pts=11, mask=None,        order="bg_to_fg"),
            dict(name="L1_PigmentDepth",   tool="brush", brush="oil",        diam=13, alpha=0.58, sigma=1.1*p, curl=0.0,           n_col=20, max_pc=80, max_tot=860, min_g=24.0, max_pts=9,  mask=None,        order="dark_to_light"),
            dict(name="L1_SoftAccents",    tool="brush", brush="brush",      diam=7,  alpha=0.58, sigma=0.0,   curl=0.0,           n_col=20, max_pc=95, max_tot=980, min_g=18.0, max_pts=7,  mask=detail_mask, order="dark_to_light"),
            dict(name="L1_CrispGlows",     tool="brush", brush="brush",      diam=3,  alpha=0.72, sigma=0.0,   curl=0.0,           n_col=14, max_pc=90, max_tot=680, min_g=20.0, max_pts=5,  mask=detail_mask, order="dark_to_light"),
        ]
    elif style == "vintage-photo":
        # Authentic archival 1900s-1920s silver-gelatin sepia photograph pyramid (rich darks + crisp 2px/1px film & damage detail!)
        return [
            dict(name="P1_ArchivalGround", tool="brush",  brush="brush", diam=42, alpha=1.00, sigma=7.5*p, curl=0.0, n_col=14, max_pc=45,  max_tot=320,  min_g=95.0,  max_pts=12, mask=None,        order="bg_to_fg"),
            dict(name="P2_SepiaBroad",     tool="brush",  brush="brush", diam=22, alpha=0.68, sigma=3.5*p, curl=0.0, n_col=18, max_pc=55,  max_tot=560,  min_g=68.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P3_AlbumenGlaze",   tool="brush",  brush="brush", diam=16, alpha=0.34, sigma=2.0*p, curl=0.0, n_col=16, max_pc=65,  max_tot=580,  min_g=24.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P4_Architecture",   tool="brush",  brush="brush", diam=10, alpha=0.56, sigma=0.9*p, curl=0.0, n_col=20, max_pc=85,  max_tot=1100, min_g=24.0,  max_pts=8,  mask=None,        order="bg_to_fg"),
            dict(name="P5_MidDetail",      tool="brush",  brush="brush", diam=6,  alpha=0.54, sigma=0.0,   curl=0.0, n_col=22, max_pc=95,  max_tot=1450, min_g=16.0,  max_pts=6,  mask=None,        order="dark_to_light"),
            dict(name="P6_CrowdAndTrim",   tool="brush",  brush="brush", diam=3,  alpha=0.66, sigma=0.0,   curl=0.0, n_col=22, max_pc=125, max_tot=1950, min_g=14.0,  max_pts=5,  mask=None,        order="dark_to_light"),
            dict(name="P7_FineEdges",      tool="brush",  brush="brush", diam=2,  alpha=0.70, sigma=0.0,   curl=0.0, n_col=20, max_pc=130, max_tot=1550, min_g=14.0,  max_pts=5,  mask=detail_mask, order="dark_to_light"),
            dict(name="P8_EmulsionMicro",  tool="pencil", brush="brush", diam=1,  alpha=0.76, sigma=0.0,   curl=0.0, n_col=16, max_pc=170, max_tot=2200, min_g=55.0,  max_pts=5,  mask=detail_mask, order="dark_to_light"),
            dict(name="P9_ScratchesDust",  tool="pencil", brush="brush", diam=1,  alpha=0.94, sigma=0.0,   curl=0.0, n_col=8,  max_pc=120, max_tot=650,  min_g=90.0,  max_pts=4,  mask=None,        order="dark_to_light"),
        ]
    elif style == "charcoal":
        return [
            dict(name="P1_CharcoalWash",   tool="brush",  brush="natural_pencil", diam=26, alpha=0.52, sigma=5.0*p, curl=0.0, n_col=5, max_pc=120, max_tot=420,  min_g=35.0,  max_pts=11, mask=None,        order="dark_to_light"),
            dict(name="P2_CharcoalPlanes", tool="brush",  brush="natural_pencil", diam=13, alpha=0.55, sigma=1.5*p, curl=0.0, n_col=6, max_pc=150, max_tot=780,  min_g=25.0,  max_pts=8,  mask=None,        order="dark_to_light"),
            dict(name="P3_ChalkHighlights",tool="brush",  brush="crayon",         diam=8,  alpha=0.60, sigma=0.0,   curl=0.0, n_col=4, max_pc=150, max_tot=520,  min_g=26.0,  max_pts=7,  mask=None,        order="dark_to_light"),
            dict(name="P4_FineGraphite",   tool="brush",  brush="natural_pencil", diam=4,  alpha=0.65, sigma=0.0,   curl=0.0, n_col=5, max_pc=160, max_tot=850,  min_g=24.0,  max_pts=6,  mask=detail_mask, order="dark_to_light"),
            dict(name="P5_CalligAccents",  tool="brush",  brush="calligraphy_pen",diam=3,  alpha=0.82, sigma=0.0,   curl=0.0, n_col=3, max_pc=160, max_tot=480,  min_g=40.0,  max_pts=6,  mask=detail_mask, order="dark_to_light"),
            dict(name="P6_PencilMicro",    tool="pencil", brush="brush",          diam=1,  alpha=0.85, sigma=0.0,   curl=0.0, n_col=4, max_pc=180, max_tot=800,  min_g=120.0, max_pts=5,  mask=micro_mask,  order="dark_to_light"),
        ]
    else:  # painterly
        return [
            dict(name="P1_Underpainting", tool="brush",  brush="brush", diam=41, alpha=1.00, sigma=8.5*p, curl=curl_base,     n_col=14, max_pc=40,  max_tot=280,  min_g=120.0, max_pts=12, mask=None,        order="bg_to_fg"),
            dict(name="P2_BroadForms",    tool="brush",  brush="brush", diam=23, alpha=0.68, sigma=4.2*p, curl=curl_base*0.7, n_col=18, max_pc=55,  max_tot=540,  min_g=85.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P3_SoftGlaze",     tool="brush",  brush="brush", diam=19, alpha=0.35, sigma=2.8*p, curl=curl_base*0.5, n_col=14, max_pc=60,  max_tot=520,  min_g=34.0,  max_pts=10, mask=None,        order="bg_to_fg"),
            dict(name="P4_MediumPlanes",  tool="brush",  brush="brush", diam=12, alpha=0.56, sigma=1.2*p, curl=curl_base*0.3, n_col=22, max_pc=75,  max_tot=1100, min_g=38.0,  max_pts=8,  mask=None,        order="bg_to_fg"),
            dict(name="P5_FineDetails",   tool="brush",  brush="brush", diam=7,  alpha=0.55, sigma=0.0,   curl=0.0,           n_col=22, max_pc=90,  max_tot=1350, min_g=26.0,  max_pts=6,  mask=detail_mask, order="dark_to_light"),
            dict(name="P6_CrispFinish",   tool="brush",  brush="brush", diam=3,  alpha=0.68, sigma=0.0,   curl=0.0,           n_col=20, max_pc=110, max_tot=1400, min_g=22.0,  max_pts=5,  mask=detail_mask, order="dark_to_light"),
        ]


def load_custom_pass_plan(json_path: str, focus_mask: np.ndarray, detail_mask: np.ndarray,
                          micro_mask: np.ndarray, use_pyramid: bool = True, curl_base: float = 0.0):
    """
    Loads a user-authored custom pass plan JSON so artists/agents can invent completely new styles
    (e.g. sumi-e calligraphy, neon airbrush, pastel chalk, crayon illustration, mixed-media) without
    editing code! Returns (passes, optional_ground_rgb).
    """
    raw = json.loads(Path(json_path).read_text(encoding="utf-8"))
    if isinstance(raw, list):
        items, ground_rgb = raw, None
    else:
        items = raw.get("passes", [])
        g = raw.get("ground_rgb")
        ground_rgb = tuple(int(v) for v in g) if (isinstance(g, (list, tuple)) and len(g) == 3) else None
    mask_lookup = {None: None, "none": None, "full": None, "focus": focus_mask, "detail": detail_mask, "micro": micro_mask}
    p_scale = 1.0 if use_pyramid else 0.0
    out = []
    for i, item in enumerate(items):
        m_key = item.get("mask", None)
        entry = dict(
            name=str(item.get("name", f"CustomPass_{i + 1}")),
            mode=str(item.get("mode", "stroke")),
            tool=str(item.get("tool", "brush")),
            brush=str(item.get("brush", "brush")),
            diam=int(item.get("diam", 12)),
            alpha=float(item.get("alpha", 0.65)),
            sigma=float(item.get("sigma", 0.0)) * p_scale,
            curl=float(item.get("curl", curl_base)),
            n_col=int(item.get("n_col", 16)),
            max_pc=int(item.get("max_pc", 75)),
            max_tot=int(item.get("max_tot", 900)),
            min_g=float(item.get("min_g", 24.0)),
            max_pts=int(item.get("max_pts", 8)),
            mask=mask_lookup.get(m_key, None),
            order=str(item.get("order", "bg_to_fg")),
        )
        if "n_sites" in item:
            entry["n_sites"] = int(item["n_sites"])
        if "div_jit" in item:
            entry["div_jit"] = float(item["div_jit"])
        if "layer_idx" in item:
            entry["layer_idx"] = int(item["layer_idx"])
        out.append(entry)
    if not out:
        raise ValueError(f"Custom pass plan '{json_path}' contains no passes.")
    return out, ground_rgb


def prepare_target(input_path: str, world_name: str, width: int, height: int, style: str, seed: int = 42,
                   want_layers: bool = False, max_auto_w: int = 960, max_auto_h: int = 500):
    layers = None
    if world_name:
        w = width if width > 0 else 960
        h = height if height > 0 else 540
        if want_layers and world_name in WORLD_LAYER_RENDERERS:
            res = WORLD_LAYER_RENDERERS[world_name](w, h, seed=seed)
            rgb, layers = res["target"], res["layers"]
        else:
            rgb = WORLDS[world_name](w, h, seed=seed)
    else:
        im = Image.open(input_path).convert("RGB")
        sw, sh = im.size
        if width <= 0 and height <= 0:
            scale = min(float(max_auto_w) / sw, float(max_auto_h) / sh)
            width, height = max(120, int(round(sw * scale))), max(120, int(round(sh * scale)))
        elif width <= 0:
            width = max(120, int(round(height * sw / sh)))
        elif height <= 0:
            height = max(120, int(round(width * sh / sw)))
        tgt_ar, src_ar = width / height, sw / sh
        if src_ar > tgt_ar:
            nw = int(round(sh * tgt_ar))
            im = im.crop(((sw - nw) // 2, 0, (sw + nw) // 2, sh))
        elif src_ar < tgt_ar:
            nh = int(round(sw / tgt_ar))
            im = im.crop((0, (sh - nh) // 2, sw, (sh + nh) // 2))
        rgb = np.array(im.resize((width, height), Image.Resampling.LANCZOS))

    if style == "charcoal":
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(gray).astype(np.float32) / 255.0
        toned = np.zeros_like(rgb)
        toned[:, :, 0] = np.clip(22 + 230 * (g ** 0.92), 0, 255)
        toned[:, :, 1] = np.clip(18 + 224 * (g ** 0.98), 0, 255)
        toned[:, :, 2] = np.clip(16 + 210 * (g ** 1.08), 0, 255)
        return toned, None
    return rgb, layers


# ==============================================================================
# LIVE SURGICAL TOUCH-UP EXECUTOR & VIDEO UTILITIES
# ==============================================================================
def run_surgical_touchup_live(drv: MSPaintDriver, target_rgb: np.ndarray, spec: dict,
                              color_space: str = "lab", step_sleep: float = 0.0011,
                              fast_palette: bool = True, native_capture: bool = True,
                              inverse_glaze: bool = True):
    """
    Executes targeted VLM-guided surgical touch-ups directly on an open MS Paint canvas:
      - refine_roi: closed-loop CIELAB fine brush/pencil polish restricted to [x1, y1, x2, y2]
        (supports zero-popup Palette Scratchpad, bit-exact CopyMergedCanvas, and Inverse Alpha-Over Glazing!)
      - strokes: explicit brush/pencil polylines (rim highlights, catchlights, crisp lines)
      - color_swap: right-click Eraser selective color replacement (zero damage to neighbors)
    """
    h, w = target_rgb.shape[:2]
    W_base = np.ones((h, w), dtype=np.float32)
    tot_ops = 0

    ops = list(spec.get("operations", []))
    add_layer = bool(spec.get("add_layer", False))

    # color_swap_eraser only affects pixels on the ACTIVE layer; if add_layer=True and a color_swap op
    # doesn't specify layer_index, execute it BEFORE creating a blank polish layer so it isn't a no-op!
    pre_swaps = []
    main_ops = []
    for op in ops:
        if add_layer and op.get("type") == "color_swap" and "layer_index" not in op:
            pre_swaps.append(op)
        else:
            main_ops.append(op)

    def _exec_op(idx, op):
        nonlocal tot_ops
        if "layer_index" in op:
            drv.select_layer(int(op["layer_index"]))
        kind = op.get("type", "refine_roi")
        if kind == "refine_roi":
            x1, y1, x2, y2 = [int(v) for v in op["box"]]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            roi_mask = np.zeros((h, w), dtype=np.float32)
            roi_mask[y1:y2, x1:x2] = 1.0

            live_rgb = drv.grab_canvas(native=native_capture)
            if live_rgb.shape[1] != w or live_rgb.shape[0] != h:
                live_rgb = cv2.resize(live_rgb, (w, h), interpolation=cv2.INTER_AREA)
            canvas_f = live_rgb.astype(np.float32)
            tool = op.get("tool", "brush")
            brush = op.get("brush", "brush")
            diam = int(op.get("diam", 3))
            alpha = float(op.get("alpha", 0.78))
            n_col = int(op.get("n_col", 10))
            max_tot = int(op.get("max_strokes", 260))
            min_g = float(op.get("min_gain", 16.0))
            max_pts = int(op.get("max_pts", 5))

            if inverse_glaze and alpha <= 0.72:
                inv_ref = compute_gamut_safe_inverse_glaze_target(target_rgb, live_rgb, alpha, max_boost=0.80)
                n_inv = max(2, int(round(n_col * 0.60)))
                n_dir = max(2, n_col - n_inv)
                cols = (
                    extract_kmeans_colors(inv_ref, live_rgb, W_base * roi_mask, n_inv, seed=700 + idx, color_space=color_space)
                    + extract_kmeans_colors(target_rgb, live_rgb, W_base * roi_mask, n_dir, seed=900 + idx, color_space=color_space)
                )
            else:
                cols = extract_kmeans_colors(target_rgb, live_rgb, W_base * roi_mask, n_col, seed=700 + idx, color_space=color_space)
            pal = order_palette(deduplicate_colors(cols, color_space=color_space), target_rgb, mode="dark_to_light")
            pal = reorder_lru_warm(pal, drv.read_hot_ribbon_colors(), tol=8, color_space=color_space)
            tx, ty = compute_hybrid_flow(target_rgb, sigma=max(1.2, diam * 0.25), curl_weight=0.0, seed=700 + idx)
            batches = plan_pass_strokes(target_rgb, canvas_f, W_base, tx, ty, pal,
                                        diam, alpha, max_per_col=max(30, max_tot // max(1, len(pal)) * 2),
                                        max_total=max_tot, min_gain_px=min_g, max_pts=max_pts,
                                        region_mask=roi_mask, brush_name=brush, color_space=color_space)
            use_scratch = bool(fast_palette) and len(batches) >= 4
            if use_scratch:
                sw_sz = max(14, min(20, drv.canvas_w // max(12, len(batches) + 2)))
                drv.load_palette_scratchpad([c for c, _ in batches], swatch_size=sw_sz)
            ns = 0
            try:
                if tool == "pencil":
                    drv.select_pencil(force=True)
                    drv.set_diameter(1, tool="pencil")
                    drv.set_opacity(alpha)
                else:
                    drv.select_brush(brush, force=True)
                    drv.set_effective_diameter(brush, diam)
                    drv.set_effective_opacity(brush, alpha)

                for col_rgb, strokes in batches:
                    if not drv.set_color(*col_rgb):
                        continue
                    for poly in strokes:
                        if len(poly) == 1:
                            drv.draw_dot(poly[0][0], poly[0][1])
                        else:
                            drv.draw_polyline(poly, step_sleep=step_sleep)
                        ns += 1
                        tot_ops += 1
            finally:
                if use_scratch:
                    drv.remove_palette_scratchpad()
            after_t = drv.grab_canvas(native=native_capture)
            print(f"[TOUCHUP] refine_roi #{idx} {op['box']} ({tool}/{brush} d={diam}): {ns} strokes | PSNR={compute_psnr(target_rgb, after_t):.2f} dB | dE={compute_mean_delta_e(target_rgb, after_t):.2f} (picker={drv.picker_hits}, dialogs={drv.dialog_picks})", flush=True)

        elif kind == "strokes":
            tool = op.get("tool", "brush")
            brush = op.get("brush", "brush")
            diam = int(op.get("diam", 3))
            alpha = float(op.get("alpha", 0.85))
            col = tuple(int(v) for v in op["color"])
            if tool == "pencil":
                drv.select_pencil()
                drv.set_diameter(1, tool="pencil")
                drv.set_opacity(alpha)
            else:
                drv.select_brush(brush, force=True)
                drv.set_effective_diameter(brush, diam)
                drv.set_effective_opacity(brush, alpha)
            if drv.set_color(*col):
                for poly in op.get("polylines", []):
                    pts = [(float(p[0]), float(p[1])) for p in poly]
                    if len(pts) == 1:
                        drv.draw_dot(pts[0][0], pts[0][1])
                    else:
                        drv.draw_polyline(pts, step_sleep=step_sleep)
                    tot_ops += 1
            print(f"[TOUCHUP] strokes #{idx} ({brush} d={diam} col={col}): {len(op.get('polylines', []))} strokes", flush=True)

        elif kind == "color_swap":
            from_rgb = tuple(int(v) for v in op["from_rgb"])
            to_rgb = tuple(int(v) for v in op["to_rgb"])
            diam = int(op.get("diam", 12))
            for poly in op.get("polylines", []):
                drv.color_swap_eraser([(float(p[0]), float(p[1])) for p in poly], from_rgb, to_rgb, diameter=diam, step_sleep=max(0.0015, step_sleep))
                tot_ops += 1
            print(f"[TOUCHUP] color_swap #{idx} {from_rgb}->{to_rgb} (d={diam})", flush=True)

    for idx, op in enumerate(pre_swaps):
        print(f"[TOUCHUP] Running color_swap #{idx} on active painted layer before adding blank polish layer...", flush=True)
        _exec_op(idx, op)

    if add_layer:
        print("[TOUCHUP] Adding dedicated surgical touch-up layer...", flush=True)
        drv.add_layer()

    for idx, op in enumerate(main_ops):
        _exec_op(len(pre_swaps) + idx, op)

    return tot_ops


def concat_videos(video_paths: list, out_mp4: str):
    """Seamlessly concatenates multiple live recording MP4 segments into one unbroken video."""
    list_file = Path(out_mp4).with_suffix(".concat.txt")
    lines = [f"file '{Path(p).resolve().as_posix()}'" for p in video_paths]
    list_file.write_text("\n".join(lines), encoding="utf-8")
    try:
        cmd = [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file),
            "-c", "copy", "-movflags", "+faststart", str(out_mp4),
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        if list_file.exists():
            list_file.unlink()
    print(f"[Video] Concatenated {len(video_paths)} segments -> {out_mp4}")


def export_timelapse(live_mp4: str, out_mp4: str, speed: float = 8.0, hold_sec: float = 4.0):
    cmd = [
        "ffmpeg", "-y", "-i", live_mp4,
        "-filter_complex", f"[0:v]setpts=PTS/{speed},fps=60,tpad=stop_mode=clone:stop_duration={hold_sec}[v]",
        "-map", "[v]", "-c:v", "libx264", "-preset", "medium", "-crf", "17",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", out_mp4,
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[Timelapse] Exported {speed}x 60fps timelapse -> {out_mp4}")


def write_run_stats(out_path: Path, stats: dict) -> Path:
    """Persists verifiable run metrics (strokes, layers, timings, PSNR, deltaE) to <stem>.stats.json."""
    stats_path = out_path.with_name(out_path.stem + ".stats.json")
    stats_path.write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats_path


def _start_recorder(record_path: str, fps: int = 30):
    Path(record_path).parent.mkdir(parents=True, exist_ok=True)
    sw_scr, sh_scr = screen_size()
    fps = max(10, min(60, int(fps)))
    cmd = [
        "ffmpeg", "-y", "-f", "gdigrab", "-framerate", str(fps),
        "-offset_x", "0", "-offset_y", "0", "-video_size", f"{sw_scr}x{sh_scr}",
        "-i", "desktop", "-c:v", "libx264", "-preset", "veryfast", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", record_path,
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(1.1)
    print(f"[REC] Recording {sw_scr}x{sh_scr}@{fps}fps -> {record_path}", flush=True)
    return proc


def _stop_recorder(proc, record_path: str):
    if not proc:
        return
    try:
        proc.stdin.write(b"q")
        proc.stdin.flush()
    except Exception:
        pass
    try:
        proc.wait(timeout=12)
    except Exception:
        proc.terminate()
    print(f"[REC] Stopped -> {record_path}", flush=True)


def main():
    ap = argparse.ArgumentParser(description="V3 Grandmaster closed-loop painting engine for Windows 11 MS Paint.")
    ap.add_argument("--input", default=None, help="Source reference image path.")
    ap.add_argument("--world", default=None, choices=list(WORLDS.keys()), help="Zero-reference pure-math 3D world to synthesize & paint.")
    ap.add_argument("--output", required=True, help="Output PNG path.")
    ap.add_argument("--style", default="painterly", choices=["portrait", "painterly", "oil-watercolor", "charcoal", "curl-impasto", "ink-wash", "pointillism", "pixel-art", "cel-shading", "vintage-photo"])
    ap.add_argument("--pass-plan", default=None, help="Optional custom pass-plan JSON path to define any creative brush/style sequence.")
    ap.add_argument("--color-space", default="lab", choices=["lab", "rgb"], help="Perceptual CIELAB (default, zero accent bleed) or legacy RGB MSE.")
    ap.add_argument("--multilayer", action="store_true", help="Enable 4-layer semantic decomposition on real native MS Paint layers.")
    ap.add_argument("--inverse-glaze", action="store_true", default=None, help="Enable Gamut-Safe Inverse Alpha-Over Glazing (default ON for portrait & oil-watercolor).")
    ap.add_argument("--no-inverse-glaze", action="store_true", help="Disable inverse glazing (use V2 direct-target glazing).")
    ap.add_argument("--imprimatura", action="store_true", help="Flood-fill dark/dominant ground tone before underpainting (auto-ON for chiaroscuro portraits).")
    ap.add_argument("--pen-taper", action="store_true", help="Use Synthetic PT_PEN pressure-tapered brushwork on Watercolor/Oil/Airbrush.")
    ap.add_argument("--native-capture", action="store_true", help="Force bit-exact CopyMergedCanvas (Ctrl+Shift+C PNG) feedback (auto-ON when zoomed out).")
    ap.add_argument("--fast-palette", action="store_true", help="Use temporary top-layer Palette Scratchpad + Color Picker ('I') for 15x faster zero-popup color selection.")
    ap.add_argument("--pixel-colors", type=int, default=16, help="Palette size for --style pixel-art (default 16) or cel-shading (default 10).")
    ap.add_argument("--save-project", default=None, help="Optional path to also save editable multi-layer .paint project.")
    ap.add_argument("--overwrite-project", action="store_true", help="Allow overwriting an existing .paint project file.")
    ap.add_argument("--width", type=int, default=0)
    ap.add_argument("--height", type=int, default=0)
    ap.add_argument("--fit-to-window", action="store_true")
    ap.add_argument("--focus", default=None, help="Optional focal ellipse 'cx,cy,rx,ry' in normalized [0..1] coords.")
    ap.add_argument("--curl", type=float, default=0.0, help="Curl-noise fluid swirl blend [0.0..1.0].")
    ap.add_argument("--bicubic-base", action="store_true", help="Start with native Ctrl+W 6-stop bicubic gradient underpainting.")
    ap.add_argument("--supersample", action="store_true", help="Paint coarse/mid passes at 2x resolution, Ctrl+W downscale to 1x for silky AA, then paint crisp 3px/1px details!")
    ap.add_argument("--no-pyramid", action="store_true", help="Disable Hertzmann multi-scale Gaussian pyramid.")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--simulate", action="store_true")
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--keep-open", action="store_true", help="Keep MS Paint open after live run for VLM visual critique + surgical touch-up.")
    ap.add_argument("--touchup-json", default=None, help="Attach to already-open MS Paint canvas and execute surgical touch-up JSON spec.")
    ap.add_argument("--record", default=None)
    ap.add_argument("--record-fps", type=int, default=30, help="Live gdigrab capture framerate (default 30; up to 60).")
    ap.add_argument("--timelapse", default=None)
    ap.add_argument("--speed", type=float, default=8.0)
    ap.add_argument("--sleep", type=float, default=None, help="Per-step mouse sleep in seconds (default: auto-read from calibration.json).")
    ap.add_argument("--signature", default=None)
    ap.add_argument("--config", default=None)
    ap.add_argument("--auto-calibrate", action="store_true", help="Automatically run calibrate_mspaint.py if no matching calibration exists.")
    ap.add_argument("--force-close", action="store_true", help="Terminate ALL running mspaint.exe processes before launching.")
    args = ap.parse_args()

    if not args.input and not args.world:
        ap.error("Specify either --input <image> or --world <pure-math world>.")
    if not args.simulate and not args.live and not args.touchup_json:
        ap.error("Specify --simulate, --live, or --touchup-json.")

    # Resolve display-aware default ceiling and calibrated PC speed when available
    cal_cached = None
    max_auto_w, max_auto_h = 960, 500
    try:
        if args.live or args.touchup_json:
            cal_cached = load_calibration(args.config, auto_calibrate=args.auto_calibrate, force_close=args.force_close)
            rec = cal_cached.get("recommended_max_canvas")
            if rec and len(rec) == 2:
                max_auto_w = max(360, min(960, int(rec[0])))
                max_auto_h = max(360, min(720, int(rec[1])))
            elif "workspace_roi" in cal_cached:
                rx1, ry1, rx2, ry2 = cal_cached["workspace_roi"]
                max_auto_w = max(360, min(960, int((rx2 - rx1) - 180)))
                max_auto_h = max(360, min(720, int((ry2 - ry1) - 48)))
    except Exception:
        if args.live or args.touchup_json:
            raise

    timing_cfg = get_calibration_timing(cal_cached) if cal_cached else {"step_sleep": 0.0011, "pen_step_sleep": 0.0018, "timing_scale": 1.0}
    step_sleep = float(args.sleep) if args.sleep is not None else timing_cfg["step_sleep"]
    pen_sleep = max(timing_cfg["pen_step_sleep"], step_sleep)

    target, world_layers = prepare_target(
        args.input, args.world, args.width, args.height, args.style, seed=args.seed,
        want_layers=args.multilayer, max_auto_w=max_auto_w, max_auto_h=max_auto_h,
    )
    h, w = target.shape[:2]
    out_path = Path(args.output)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    # --- LIVE SURGICAL TOUCH-UP ATTACH MODE ---
    if args.touchup_json:
        spec = json.loads(Path(args.touchup_json).read_text(encoding="utf-8"))
        cal = cal_cached if cal_cached is not None else load_calibration(args.config, auto_calibrate=args.auto_calibrate, force_close=args.force_close)
        drv = MSPaintDriver(calibration=cal)
        rect_att = drv.attach_running(width=w, height=h, fit_to_window=args.fit_to_window, rect_hint_path=str(out_path))
        print(f"[TOUCHUP] Attached rect={rect_att} for {w}x{h} (hold Esc to abort)", flush=True)
        use_inv_tu = not bool(args.no_inverse_glaze)
        ffmpeg_proc = _start_recorder(args.record, fps=args.record_fps) if args.record else None
        aborted = False
        try:
            n_ops = run_surgical_touchup_live(
                drv, target, spec, color_space=args.color_space, step_sleep=step_sleep,
                fast_palette=bool(args.fast_palette or True),
                native_capture=True,
                inverse_glaze=use_inv_tu,
            )
            if args.signature:
                drv.set_color(245, 242, 236)
                drv.draw_text(max(10, w - 165), max(10, h - 38), args.signature)
            drv.save()
            # Park cursor cleanly off-canvas for a spotless hero reveal before stopping ffmpeg!
            from mspaint_driver import mouse_move as _mm
            _mm(max(10, drv.sx - 60), drv.sy + drv.sh // 2)
            time.sleep(4.0)
            final = drv.grab_canvas(native=True)
            if out_path.exists():
                disk_im = Image.open(out_path).convert("RGB")
                if disk_im.size != (w, h):
                    print(f"[WARNING] Saved PNG size on disk is {disk_im.size}, expected {(w, h)}!", flush=True)
                else:
                    final = np.array(disk_im)
            Image.fromarray(np.hstack([target, final]) if w <= h else np.vstack([target, final])).save(
                out_path.with_name(out_path.stem + "_comparison.png")
            )
            print(f"[TOUCHUP DONE] {n_ops} ops | PSNR={compute_psnr(target, final):.2f} dB | dE={compute_mean_delta_e(target, final):.2f}")
        except AbortRequestedError as e:
            aborted = True
            print(f"[ABORTED] {e}", flush=True)
        finally:
            _stop_recorder(ffmpeg_proc, args.record)
            if args.save_project and not aborted:
                try:
                    ok_proj = drv.save_paint_project(args.save_project, overwrite=args.overwrite_project)
                    print(f"[TOUCHUP] Saved editable .paint project -> {args.save_project} (ok={ok_proj})", flush=True)
                except Exception as e:
                    print(f"[TOUCHUP] .paint save skipped: {e}", flush=True)
            drv.close()
        if args.record and args.timelapse and not aborted:
            export_timelapse(args.record, args.timelapse, speed=args.speed)
        return

    focus_el = None
    if args.focus:
        fx, fy, frx, fry = [float(v) for v in args.focus.split(",")]
        focus_el = (fx * w, fy * h, frx * w, fry * h)

    W, focus_mask, detail_mask, micro_mask = build_importance_map(target, args.style, focus_ellipse=focus_el)

    # --- DEDICATED PIXEL ART PIPELINE (BAYER 4x4 + HUE SHIFT + 200-400% ZOOM + SEL-OUT) ---
    if args.style == "pixel-art":
        pix_img, bg_col, pix_batches, pix_pal = build_pixel_art_plan(
            target, n_colors=args.pixel_colors, dither_strength=28.0, sel_out=True, seed=args.seed
        )
        if args.simulate:
            Image.fromarray(pix_img).save(out_path)
            Image.fromarray(np.hstack([target, pix_img]) if w <= h else np.vstack([target, pix_img])).save(
                out_path.with_name(out_path.stem + "_comparison.png")
            )
            tot_runs = sum(len(r) for _, r in pix_batches)
            psnr_px = round(compute_psnr(target, pix_img), 2)
            de_px = round(compute_mean_delta_e(target, pix_img), 2)
            write_run_stats(out_path, {
                "mode": "simulate", "style": "pixel-art", "world": args.world,
                "width": w, "height": h, "layers": 1, "total_strokes": tot_runs,
                "palette_colors": len(pix_pal), "psnr_db": psnr_px, "mean_delta_e": de_px,
            })
            print(f"[SIM PIXEL-ART] {w}x{h} ({len(pix_pal)} colors, Bayer 4x4 + HueShift + Sel-Out): {tot_runs} runs | PSNR={psnr_px:.2f} dB | dE={de_px:.2f} -> {out_path}")
            return
        cal = cal_cached if cal_cached is not None else load_calibration(args.config, auto_calibrate=args.auto_calibrate, force_close=args.force_close)
        drv = MSPaintDriver(calibration=cal, use_pen=False)
        drv.launch(str(out_path), width=w, height=h, fit_to_window=False, force_close=args.force_close)
        # Pick largest clean integer zoom (100..400%) that fits completely inside workspace with ZERO ribbon clipping/scrollbars!
        rx1, ry1, rx2, ry2 = drv.cal["workspace_roi"]
        max_z_w = int(((rx2 - rx1) - 80) // max(1, w)) * 100
        max_z_h = int(((ry2 - ry1) - 80) // max(1, h)) * 100
        zoom_pct = max(100, min(400, max_z_w, max_z_h))
        if zoom_pct > 100:
            drv.set_zoom_percent(zoom_pct, settle_canvas=True, any_color=False)
        ffmpeg_proc = _start_recorder(args.record, fps=args.record_fps) if args.record else None
        t0 = time.time()
        tot_s = 0
        aborted = False
        try:
            drv.set_color(*bg_col)
            drv.flood_fill(w // 2, h // 2, tolerance=0)
            drv.select_pencil(force=True)
            drv.set_diameter(1, tool="pencil")
            drv.set_opacity(1.0)
            from mspaint_driver import mouse_move as _mm, mouse_down as _md, mouse_up as _mu
            for col_rgb, runs in pix_batches:
                check_abort()
                if not drv.set_color(*col_rgb):
                    continue
                for seg in runs:
                    check_abort()
                    # Pixel-center mapping ((x + 0.5) / w * sw): lands dead-center inside every zoomed pixel & avoids resize handles!
                    p1 = (drv.sx + (seg[0][0] + 0.5) * drv.sw / w, drv.sy + (seg[0][1] + 0.5) * drv.sh / h)
                    if len(seg) == 1:
                        _mm(*p1); time.sleep(0.0012); _md(*p1); time.sleep(0.004); _mu(*p1); time.sleep(0.0012)
                    else:
                        p2 = (drv.sx + (seg[-1][0] + 0.5) * drv.sw / w, drv.sy + (seg[-1][1] + 0.5) * drv.sh / h)
                        _mm(*p1); time.sleep(0.0012); _md(*p1); time.sleep(0.002)
                        _mm(*p2); time.sleep(max(0.0015, step_sleep)); _mu(*p2); time.sleep(0.0015)
                    tot_s += 1
            if zoom_pct > 100:
                drv.set_zoom_percent(100)
            drv.save()
            _mm(max(10, drv.sx - 60), drv.sy + drv.sh // 2)
            time.sleep(3.0 if not args.keep_open else 1.2)
            final = np.array(Image.open(out_path).convert("RGB")) if out_path.exists() else drv.grab_canvas(native=True)
            Image.fromarray(np.hstack([target, final]) if w <= h else np.vstack([target, final])).save(
                out_path.with_name(out_path.stem + "_comparison.png")
            )
            print(f"[LIVE PIXEL-ART DONE] {w}x{h} @ {zoom_pct}% zoom: {tot_s} runs in {time.time()-t0:.1f}s | PSNR={compute_psnr(target, final):.2f} dB | dE={compute_mean_delta_e(target, final):.2f}")
        except AbortRequestedError as e:
            aborted = True
            print(f"[ABORTED] {e}", flush=True)
        finally:
            _stop_recorder(ffmpeg_proc, args.record)
            if args.save_project and not args.keep_open and not aborted:
                try:
                    ok_proj = drv.save_paint_project(args.save_project, overwrite=args.overwrite_project)
                    print(f"[LIVE] Saved editable .paint project -> {args.save_project} (ok={ok_proj})", flush=True)
                except Exception as e:
                    print(f"[LIVE] .paint save skipped: {e}", flush=True)
            drv.close()
        if args.record and args.timelapse and not args.keep_open and not aborted:
            export_timelapse(args.record, args.timelapse, speed=args.speed)
        return

    # --- DEDICATED CEL-SHADING PIPELINE (LAYER 1 CRISP FLAT CEL PLANES + FILL TOLERANCE + LAYER 2 INK) ---
    if args.style == "cel-shading":
        cel_k = args.pixel_colors if args.pixel_colors != 16 else 10
        cel_flat, bg_col, regions, primary_ink, fine_ink = build_cel_shading_plan(target, n_colors=cel_k, seed=args.seed)
        if args.simulate:
            sim = cel_flat.astype(np.float32)
            ink_col = np.array([28, 22, 26], np.float32)
            for poly in fine_ink:
                m = np.zeros((h, w), np.uint8); cv2.polylines(m, [np.array(poly, np.int32)], False, 255, 1, cv2.LINE_AA)
                a = (m.astype(np.float32) / 255.0) * 0.72
                sim = sim * (1 - a[..., None]) + ink_col * a[..., None]
            for poly in primary_ink:
                m = np.zeros((h, w), np.uint8); cv2.polylines(m, [np.array(poly, np.int32)], False, 255, 2, cv2.LINE_AA)
                a = (m.astype(np.float32) / 255.0) * 0.90
                sim = sim * (1 - a[..., None]) + ink_col * a[..., None]
            pred = np.clip(np.round(sim), 0, 255).astype(np.uint8)
            Image.fromarray(pred).save(out_path)
            Image.fromarray(np.hstack([target, pred]) if w <= h else np.vstack([target, pred])).save(
                out_path.with_name(out_path.stem + "_comparison.png")
            )
            psnr_cs = round(compute_psnr(target, pred), 2)
            de_cs = round(compute_mean_delta_e(target, pred), 2)
            write_run_stats(out_path, {
                "mode": "simulate", "style": "cel-shading", "world": args.world,
                "width": w, "height": h, "layers": 2, "regions": len(regions),
                "total_strokes": len(primary_ink) + len(fine_ink), "psnr_db": psnr_cs, "mean_delta_e": de_cs,
            })
            print(f"[SIM CEL-SHADING] {w}x{h} ({cel_k} tones, {len(regions)} regions, {len(primary_ink)+len(fine_ink)} ink strokes): PSNR={psnr_cs:.2f} dB | dE={de_cs:.2f}")
            return
        cal = cal_cached if cal_cached is not None else load_calibration(args.config, auto_calibrate=args.auto_calibrate, force_close=args.force_close)
        drv = MSPaintDriver(calibration=cal, use_pen=False)
        drv.launch(str(out_path), width=w, height=h, fit_to_window=args.fit_to_window, force_close=args.force_close)
        use_native_cap = bool(args.native_capture) or args.fit_to_window or (drv.sw < drv.canvas_w) or (drv.sh < drv.canvas_h)
        ffmpeg_proc = _start_recorder(args.record, fps=args.record_fps) if args.record else None
        t0 = time.time()
        tot_s = 0
        aborted = False
        try:
            # Layer 1: Flood-fill dominant cel ground (Fill Tolerance 22%) + crisp 100%-opaque Brush cel flatting!
            drv.set_color(*bg_col)
            drv.flood_fill(w // 2, h // 2, tolerance=22)
            cel_pal_uniq = np.unique(cel_flat.reshape(-1, 3), axis=0)
            cel_passes = [
                dict(name="L1_CelBroad",  diam=32, max_pc=60,  max_tot=340, min_g=60.0, max_pts=12),
                dict(name="L1_CelMid",    diam=14, max_pc=90,  max_tot=620, min_g=35.0, max_pts=9),
                dict(name="L1_CelCrisp",  diam=6,  max_pc=120, max_tot=900, min_g=24.0, max_pts=7),
                dict(name="L1_CelEdge",   diam=3,  max_pc=130, max_tot=850, min_g=22.0, max_pts=5),
            ]
            W_cel = np.ones((h, w), dtype=np.float32)
            for p_i, cp in enumerate(cel_passes):
                live_rgb = drv.grab_canvas(native=use_native_cap)
                if live_rgb.shape[1] != w or live_rgb.shape[0] != h:
                    live_rgb = cv2.resize(live_rgb, (w, h), interpolation=cv2.INTER_AREA)
                canvas_f = live_rgb.astype(np.float32)
                pal_ord = order_palette(cel_pal_uniq, cel_flat, mode="bg_to_fg" if p_i < 2 else "dark_to_light")
                pal_ord = reorder_lru_warm(pal_ord, drv.read_hot_ribbon_colors(), tol=6, color_space=args.color_space)
                tx, ty = compute_hybrid_flow(cel_flat, sigma=max(1.2, cp["diam"] * 0.25), curl_weight=0.0, seed=args.seed + p_i)
                batches = plan_pass_strokes(cel_flat, canvas_f, W_cel, tx, ty, pal_ord,
                                            cp["diam"], 1.0, cp["max_pc"], cp["max_tot"],
                                            cp["min_g"], cp["max_pts"], brush_name="brush",
                                            color_space=args.color_space)
                use_scratch = bool(args.fast_palette) and len(batches) >= 4
                if use_scratch:
                    drv.load_palette_scratchpad([c for c, _ in batches], swatch_size=max(12, min(20, drv.canvas_w // max(12, len(batches) + 2))))
                try:
                    drv.select_brush("brush", force=True)
                    drv.set_diameter(cp["diam"], tool="brush")
                    drv.set_opacity(1.0)
                    ns = 0
                    for col_rgb, strokes in batches:
                        if not drv.set_color(*col_rgb):
                            continue
                        for poly in strokes:
                            if len(poly) == 1:
                                drv.draw_dot(poly[0][0], poly[0][1])
                            else:
                                drv.draw_polyline(poly, step_sleep=step_sleep)
                            ns += 1
                            tot_s += 1
                finally:
                    if use_scratch:
                        drv.remove_palette_scratchpad()
                after_c = drv.grab_canvas(native=use_native_cap)
                print(f"[LIVE] L1 {cp['name']:18s}: strokes={ns:4d} | vs_cel={compute_psnr(cel_flat, after_c):.2f} dB | vs_ref={compute_psnr(target, after_c):.2f} dB", flush=True)

            # Layer 2: Crisp non-destructive Anime/Comic Ink Contours on top!
            drv.add_layer()
            drv.select_pencil(force=True)
            drv.set_diameter(1, tool="pencil")
            drv.set_opacity(0.75)
            drv.set_color(34, 26, 30)
            for poly in fine_ink:
                drv.draw_polyline(poly, step_sleep=step_sleep)
                tot_s += 1
            drv.select_brush("calligraphy_pen", force=True)
            drv.set_diameter(3, tool="brush")
            drv.set_opacity(0.92)
            drv.set_color(24, 18, 22)
            for poly in primary_ink:
                drv.draw_polyline(poly, step_sleep=step_sleep)
                tot_s += 1
            drv.save()
            from mspaint_driver import mouse_move as _mm
            _mm(max(10, drv.sx - 60), drv.sy + drv.sh // 2)
            time.sleep(3.0 if not args.keep_open else 1.2)
            final = np.array(Image.open(out_path).convert("RGB")) if out_path.exists() else drv.grab_canvas(native=True)
            Image.fromarray(np.hstack([target, final]) if w <= h else np.vstack([target, final])).save(
                out_path.with_name(out_path.stem + "_comparison.png")
            )
            print(f"[LIVE CEL-SHADING DONE] {w}x{h}: {tot_s} ops in {time.time()-t0:.1f}s | PSNR={compute_psnr(target, final):.2f} dB | dE={compute_mean_delta_e(target, final):.2f}")
        except AbortRequestedError as e:
            aborted = True
            print(f"[ABORTED] {e}", flush=True)
        finally:
            _stop_recorder(ffmpeg_proc, args.record)
            if args.save_project and not args.keep_open and not aborted:
                try:
                    ok_proj = drv.save_paint_project(args.save_project, overwrite=args.overwrite_project)
                    print(f"[LIVE] Saved editable .paint project -> {args.save_project} (ok={ok_proj})", flush=True)
                except Exception as e:
                    print(f"[LIVE] .paint save skipped: {e}", flush=True)
            drv.close()
        if args.record and args.timelapse and not args.keep_open and not aborted:
            export_timelapse(args.record, args.timelapse, speed=args.speed)
        return

    use_inverse_glaze = (not args.no_inverse_glaze) and (
        bool(args.inverse_glaze) or args.style in ("portrait", "oil-watercolor", "ink-wash", "curl-impasto", "vintage-photo")
    )

    semantic_layers = None
    custom_ground_rgb = None
    if args.pass_plan:
        passes, custom_ground_rgb = load_custom_pass_plan(
            args.pass_plan, focus_mask, detail_mask, micro_mask,
            use_pyramid=not args.no_pyramid, curl_base=args.curl,
        )
    elif args.multilayer and args.style not in ("ink-wash", "charcoal", "pointillism"):
        semantic_layers = world_layers if world_layers is not None else auto_decompose_layers(
            target, focus_mask, detail_mask, explicit_focus=(args.focus is not None)
        )
        passes = build_multilayer_pass_plan(semantic_layers, args.style, use_pyramid=not args.no_pyramid, curl_base=args.curl)
    else:
        passes = style_pass_plan(args.style, focus_mask, detail_mask, micro_mask,
                                 use_pyramid=not args.no_pyramid, curl_base=args.curl)

    sky_ref = semantic_layers[0]["target"] if semantic_layers else target
    # Detect dark chiaroscuro portraits automatically for Rembrandt imprimatura ground!
    border_px = np.vstack([target[:max(4, h // 12), :, :].reshape(-1, 3), target[:, :max(4, w // 12), :].reshape(-1, 3)])
    border_med = np.median(border_px, axis=0)
    border_lum = float(0.299 * border_med[0] + 0.587 * border_med[1] + 0.114 * border_med[2])
    auto_imprimatura = bool(args.imprimatura) or (args.style == "portrait" and border_lum < 88.0)

    use_bicubic = args.bicubic_base or (args.world == "shinkai-alpine" and args.style not in ("pointillism", "ink-wash", "charcoal") and not args.pass_plan)
    use_flood_base = (not use_bicubic) and (
        custom_ground_rgb is not None or auto_imprimatura or args.style in ("oil-watercolor", "charcoal", "curl-impasto", "ink-wash", "pointillism", "vintage-photo")
    )
    if custom_ground_rgb is not None:
        base_col = custom_ground_rgb
    elif args.style == "ink-wash":
        base_col = (246, 240, 228)
    elif args.style == "vintage-photo":
        base_col = (224, 208, 182)
    elif args.style == "pointillism":
        base_col = (246, 242, 232)
    elif args.style == "charcoal":
        base_col = (236, 224, 206)
    elif auto_imprimatura:
        base_col = tuple(int(round(v)) for v in border_med)
    else:
        base_col = tuple(int(v) for v in np.percentile(sky_ref.reshape(-1, 3), 18, axis=0))
    stops = extract_vertical_stops(sky_ref, n_stops=6) if use_bicubic else None

    # --- OFFLINE SIMULATION MODE ---
    if args.simulate:
        t0 = time.time()
        if use_bicubic:
            strip = np.array(stops, dtype=np.uint8).reshape(len(stops), 1, 3)
            canvas_f = cv2.resize(strip, (w, h), interpolation=cv2.INTER_CUBIC).astype(np.float32)
        else:
            canvas_f = np.full((h, w, 3), base_col if use_flood_base else (255, 255, 255), dtype=np.float32)

        layer_bufs = None
        if semantic_layers:
            layer_bufs = [np.zeros((h, w, 4), dtype=np.float32) for _ in range(len(semantic_layers))]
            layer_bufs[0][:, :, :3] = canvas_f
            layer_bufs[0][:, :, 3] = 1.0

        tot_s = 0
        pass_stats = []
        for idx, p in enumerate(passes):
            pass_target = p.get("layer_target", target)
            ref = get_scale_target(pass_target, p["sigma"])
            cu8 = np.clip(np.round(canvas_f), 0, 255).astype(np.uint8)
            w_eff = W if p["mask"] is None else (W * p["mask"])
            if use_inverse_glaze and p.get("mode") != "stipple" and p["alpha"] <= 0.72 and idx >= 1:
                inv_ref = compute_gamut_safe_inverse_glaze_target(ref, cu8, p["alpha"], max_boost=0.82)
                n_inv = max(2, int(round(p["n_col"] * 0.60)))
                n_dir = max(2, p["n_col"] - n_inv)
                cols = (
                    extract_kmeans_colors(inv_ref, cu8, w_eff, n_inv, seed=100 + idx, color_space=args.color_space)
                    + extract_kmeans_colors(ref, cu8, w_eff, n_dir, seed=300 + idx, color_space=args.color_space)
                )
            else:
                cols = extract_kmeans_colors(ref, cu8, w_eff, p["n_col"], seed=100 + idx, color_space=args.color_space)
            pal = order_palette(deduplicate_colors(cols, color_space=args.color_space), ref, mode=p["order"])
            lbuf = layer_bufs[p["layer_idx"]] if (layer_bufs is not None and "layer_idx" in p) else None

            if p.get("mode") == "stipple":
                batches = plan_pointillism_pass(ref, canvas_f, W, pal, p["diam"], p["alpha"],
                                                n_sites=p["n_sites"], division_jitter=p.get("div_jit", 0.0),
                                                region_mask=p["mask"], brush_name=p["brush"],
                                                seed=args.seed + idx * 17, layer_rgba_f=lbuf,
                                                color_space=args.color_space)
            else:
                tx, ty = compute_hybrid_flow(ref, sigma=max(1.2, p["diam"] * 0.25), curl_weight=p["curl"], seed=args.seed + idx)
                batches = plan_pass_strokes(ref, canvas_f, W, tx, ty, pal,
                                            p["diam"], p["alpha"], p["max_pc"], p["max_tot"],
                                            p["min_g"], p["max_pts"], region_mask=p["mask"],
                                            brush_name=p["brush"], color_space=args.color_space,
                                            layer_rgba_f=lbuf)
            ns = sum(len(st) for _, st in batches)
            tot_s += ns
            pred = np.clip(np.round(canvas_f), 0, 255).astype(np.uint8)
            psnr_p = compute_psnr(target, pred)
            de_p = compute_mean_delta_e(target, pred)
            pass_stats.append({
                "name": p["name"], "brush": p["brush"], "diam": p["diam"],
                "strokes": ns, "psnr_db": round(psnr_p, 2), "mean_delta_e": round(de_p, 2),
                "layer": p.get("layer_idx", 0) + 1,
            })
            l_tag = f"L{p['layer_idx']+1}" if "layer_idx" in p else "  "
            print(f"[SIM] {l_tag} {p['name']:18s} ({p['brush']:14s} d={p['diam']:2d} {args.color_space}): strokes={ns:4d} | PSNR={psnr_p:.2f} dB | dE={de_p:.2f}")

        if args.style == "ink-wash":
            primary, fine, hatches = extract_ink_wash_strokes(target)
            ink_col = np.array([38, 28, 26], np.float32)
            for poly in hatches:
                pts_a = np.array(poly, np.int32)
                m = np.zeros((h, w), np.uint8); cv2.polylines(m, [pts_a], False, 255, 1, cv2.LINE_AA)
                a = (m.astype(np.float32) / 255.0) * 0.48
                canvas_f = canvas_f * (1 - a[..., None]) + ink_col * a[..., None]
            for poly in fine:
                pts_a = np.array(poly, np.int32)
                m = np.zeros((h, w), np.uint8); cv2.polylines(m, [pts_a], False, 255, 1, cv2.LINE_AA)
                a = (m.astype(np.float32) / 255.0) * 0.72
                canvas_f = canvas_f * (1 - a[..., None]) + ink_col * a[..., None]
            for poly in primary:
                pts_a = np.array(poly, np.int32)
                m = np.zeros((h, w), np.uint8); cv2.polylines(m, [pts_a], False, 255, 2, cv2.LINE_AA)
                a = (m.astype(np.float32) / 255.0) * 0.85
                canvas_f = canvas_f * (1 - a[..., None]) + ink_col * a[..., None]
            tot_s += len(primary) + len(fine) + len(hatches)
            print(f"[SIM] L2 L2_InkLinework     (callig_pen+1px): primary={len(primary)}, fine={len(fine)}, hatch={len(hatches)}")

        pred = np.clip(np.round(canvas_f), 0, 255).astype(np.uint8)
        Image.fromarray(pred).save(out_path)
        Image.fromarray(np.hstack([target, pred]) if w <= h else np.vstack([target, pred])).save(
            out_path.with_name(out_path.stem + "_comparison.png")
        )
        if layer_bufs is not None and len(layer_bufs) == 4:
            tiles = []
            for lb in layer_bufs:
                a = np.clip(lb[:, :, 3:4], 0.0, 1.0)
                vis = np.clip(lb[:, :, :3] * a + 24.0 * (1.0 - a), 0, 255).astype(np.uint8)
                tiles.append(vis)
            grid = np.vstack([np.hstack([tiles[0], tiles[1]]), np.hstack([tiles[2], tiles[3]])])
            Image.fromarray(grid).save(out_path.with_name(out_path.stem + "_layers.png"))
        elapsed_sim = round(time.time() - t0, 2)
        psnr_sim = round(compute_psnr(target, pred), 2)
        de_sim = round(compute_mean_delta_e(target, pred), 2)
        n_layers_sim = len(semantic_layers) if semantic_layers else (2 if args.style == "ink-wash" else 1)
        write_run_stats(out_path, {
            "mode": "simulate",
            "style": "custom-pass-plan" if args.pass_plan else args.style,
            "world": args.world,
            "width": w,
            "height": h,
            "layers": n_layers_sim,
            "total_strokes": tot_s,
            "duration_sec": elapsed_sim,
            "psnr_db": psnr_sim,
            "mean_delta_e": de_sim,
            "color_space": args.color_space,
            "inverse_glaze": use_inverse_glaze,
            "passes": pass_stats,
        })
        print(f"[SIM DONE] {w}x{h} ({args.style}, {args.color_space}, ml={bool(semantic_layers)}): {tot_s} strokes in {elapsed_sim:.1f}s | PSNR={psnr_sim:.2f} dB | dE={de_sim:.2f} -> {out_path}")
        return

    # --- LIVE CLOSED-LOOP EXECUTION IN MS PAINT ---
    cal = cal_cached if cal_cached is not None else load_calibration(args.config, auto_calibrate=args.auto_calibrate, force_close=args.force_close)
    drv = MSPaintDriver(calibration=cal, use_pen=bool(args.pen_taper))
    ss_active = bool(args.supersample)
    launch_w = w * 2 if ss_active else w
    launch_h = h * 2 if ss_active else h
    drv.launch(str(out_path), width=launch_w, height=launch_h, fit_to_window=(args.fit_to_window or ss_active), force_close=args.force_close)
    use_native_cap = bool(args.native_capture) or ss_active or args.fit_to_window or (drv.sw < drv.canvas_w) or (drv.sh < drv.canvas_h)

    ffmpeg_proc = _start_recorder(args.record, fps=args.record_fps) if args.record else None
    t0 = time.time()
    tot_s = 0
    aborted = False
    live_pass_stats = []
    try:
        if use_bicubic:
            paint_bicubic_gradient_sky(drv, stops, blur_size=None)
        elif use_flood_base:
            drv.set_color(*base_col)
            drv.flood_fill(drv.canvas_w // 2, drv.canvas_h // 2)

        downscaled = False
        cur_layer_idx = 0
        for idx, p in enumerate(passes):
            tgt_layer_idx = p.get("layer_idx", 0)
            while cur_layer_idx < tgt_layer_idx:
                print(f"[LIVE] Adding MS Paint Layer {cur_layer_idx + 2} ({p.get('layer_name', '')})...", flush=True)
                drv.add_layer()
                cur_layer_idx += 1

            if ss_active and (not downscaled) and p["diam"] <= 3:
                print(f"[LIVE] Supersampling bicubic downscale {drv.canvas_w}x{drv.canvas_h} -> {w}x{h}...", flush=True)
                drv.supersample_downscale(w, h)
                downscaled = True

            pass_target = p.get("layer_target", target)
            ref = get_scale_target(pass_target, p["sigma"])
            live_rgb = drv.grab_canvas(native=use_native_cap)
            if live_rgb.shape[1] != w or live_rgb.shape[0] != h:
                live_rgb = cv2.resize(live_rgb, (w, h), interpolation=cv2.INTER_AREA)
            canvas_f = live_rgb.astype(np.float32)
            w_eff = W if p["mask"] is None else (W * p["mask"])

            if use_inverse_glaze and p.get("mode") != "stipple" and p["alpha"] <= 0.72 and idx >= 1:
                inv_ref = compute_gamut_safe_inverse_glaze_target(ref, live_rgb, p["alpha"], max_boost=0.82)
                n_inv = max(2, int(round(p["n_col"] * 0.60)))
                n_dir = max(2, p["n_col"] - n_inv)
                cols = (
                    extract_kmeans_colors(inv_ref, live_rgb, w_eff, n_inv, seed=100 + idx, color_space=args.color_space)
                    + extract_kmeans_colors(ref, live_rgb, w_eff, n_dir, seed=300 + idx, color_space=args.color_space)
                )
            else:
                cols = extract_kmeans_colors(ref, live_rgb, w_eff, p["n_col"], seed=100 + idx, color_space=args.color_space)

            pal = order_palette(deduplicate_colors(cols, color_space=args.color_space), ref, mode=p["order"])
            pal = reorder_lru_warm(pal, drv.read_hot_ribbon_colors(), tol=9, color_space=args.color_space)

            if p.get("mode") == "stipple":
                batches = plan_pointillism_pass(ref, canvas_f, W, pal, p["diam"], p["alpha"],
                                                n_sites=p["n_sites"], division_jitter=p.get("div_jit", 0.0),
                                                region_mask=p["mask"], brush_name=p["brush"],
                                                seed=args.seed + idx * 17, color_space=args.color_space)
            else:
                tx, ty = compute_hybrid_flow(ref, sigma=max(1.2, p["diam"] * 0.25), curl_weight=p["curl"], seed=args.seed + idx)
                batches = plan_pass_strokes(ref, canvas_f, W, tx, ty, pal,
                                            p["diam"], p["alpha"], p["max_pc"], p["max_tot"],
                                            p["min_g"], p["max_pts"], region_mask=p["mask"],
                                            brush_name=p["brush"], color_space=args.color_space)

            # Optional 15x faster Palette Scratchpad (zero Edit Colors modal popups!)
            use_scratch = bool(args.fast_palette) and len(batches) >= 4
            if use_scratch:
                drv.load_palette_scratchpad([c for c, _ in batches], swatch_size=max(14, min(20, drv.canvas_w // max(12, len(batches) + 2))))

            ns = 0
            try:
                scale_coord = (drv.canvas_w / w) if (ss_active and not downscaled) else 1.0
                if p["tool"] == "pencil":
                    drv.select_pencil(force=True)
                    drv.set_diameter(p["diam"], tool="pencil")
                    drv.set_opacity(p["alpha"])
                else:
                    drv.select_brush(p["brush"], force=True)
                    drv.set_effective_diameter(p["brush"], p["diam"] * scale_coord)
                    drv.set_effective_opacity(p["brush"], p["alpha"])

                # Use PT_PEN pressure tapering on expressive mid/accent passes (skip idx==0 broad coverage wash!)
                use_pen_pass = (
                    bool(args.pen_taper)
                    and idx >= 1
                    and p["tool"] == "brush"
                    and (p["brush"] in PRESSURE_SENSITIVE_BRUSHES)
                )
                for col_rgb, strokes in batches:
                    if not drv.set_color(*col_rgb):
                        continue
                    for poly in strokes:
                        if len(poly) == 1:
                            drv.draw_dot(poly[0][0] * scale_coord, poly[0][1] * scale_coord)
                        else:
                            s_poly = [(pt[0] * scale_coord, pt[1] * scale_coord) for pt in poly] if scale_coord != 1.0 else poly
                            if use_pen_pass and len(s_poly) >= 3:
                                drv.draw_pen_polyline(s_poly, pressure_profile="taper", min_p=340, max_p=1024, step_sleep=pen_sleep)
                            else:
                                drv.draw_polyline(s_poly, step_sleep=step_sleep)
                        ns += 1
                        tot_s += 1
            finally:
                if use_scratch:
                    drv.remove_palette_scratchpad()

            after = drv.grab_canvas(native=use_native_cap)
            if after.shape[1] != w or after.shape[0] != h:
                after = cv2.resize(after, (w, h), interpolation=cv2.INTER_AREA)
            psnr_l = compute_psnr(target, after)
            de_l = compute_mean_delta_e(target, after)
            live_pass_stats.append({
                "name": p["name"], "brush": p["brush"], "diam": p["diam"],
                "strokes": ns, "psnr_db": round(psnr_l, 2), "mean_delta_e": round(de_l, 2),
                "layer": cur_layer_idx + 1,
            })
            l_tag = f"L{cur_layer_idx+1}" if semantic_layers else "  "
            print(f"[LIVE] {l_tag} {p['name']:18s} ({drv.canvas_w}x{drv.canvas_h}): strokes={ns:4d} | PSNR={psnr_l:.2f} dB | dE={de_l:.2f} (cache={drv.cache_hits}, picker={drv.picker_hits}, dialogs={drv.dialog_picks})", flush=True)

        if ss_active and not downscaled:
            drv.supersample_downscale(w, h)

        if args.style == "ink-wash":
            print("[LIVE] Adding Layer 2 for crisp coherent Pen-and-Ink linework + crosshatching...", flush=True)
            drv.add_layer()
            primary, fine, hatches = extract_ink_wash_strokes(target)
            drv.select_pencil(force=True)
            drv.set_diameter(1, tool="pencil")
            drv.set_opacity(0.52)
            drv.set_color(44, 34, 32)
            for poly in hatches:
                drv.draw_polyline(poly, step_sleep=step_sleep)
                tot_s += 1
            drv.set_opacity(0.76)
            drv.set_color(38, 28, 26)
            for poly in fine:
                drv.draw_polyline(poly, step_sleep=step_sleep)
                tot_s += 1
            drv.select_brush("calligraphy_pen", force=True)
            drv.set_diameter(3, tool="brush")
            drv.set_opacity(0.86)
            drv.set_color(34, 24, 22)
            for poly in primary:
                drv.draw_polyline(poly, step_sleep=step_sleep)
                tot_s += 1
            after_ink = drv.grab_canvas(native=use_native_cap)
            print(f"[LIVE] L2 L2_InkLinework     (Layer 2): primary={len(primary)}, fine={len(fine)}, hatch={len(hatches)} | PSNR={compute_psnr(target, after_ink):.2f} dB", flush=True)

        if args.signature and not args.keep_open:
            drv.set_color(245, 242, 236)
            drv.draw_text(max(10, w - 165), max(10, h - 38), args.signature)

        drv.save()
        # Park cursor cleanly off-canvas for a spotless final reveal BEFORE stopping recorder!
        from mspaint_driver import mouse_move as _mm
        _mm(max(10, drv.sx - 60), drv.sy + drv.sh // 2)
        time.sleep(4.0 if not args.keep_open else 1.2)
        final = drv.grab_canvas(native=use_native_cap)
        if out_path.exists():
            disk_im = Image.open(out_path).convert("RGB")
            if disk_im.size != (w, h):
                print(f"[WARNING] Saved PNG size on disk is {disk_im.size}, expected {(w, h)}!", flush=True)
            else:
                final = np.array(disk_im)
        Image.fromarray(np.hstack([target, final]) if w <= h else np.vstack([target, final])).save(
            out_path.with_name(out_path.stem + "_comparison.png")
        )
        elapsed_live = round(time.time() - t0, 2)
        psnr_live = round(compute_psnr(target, final), 2)
        de_live = round(compute_mean_delta_e(target, final), 2)
        focus_psnr = round(compute_psnr(target, final, focus_mask), 2)
        write_run_stats(out_path, {
            "mode": "live",
            "style": "custom-pass-plan" if args.pass_plan else args.style,
            "world": args.world,
            "width": w,
            "height": h,
            "layers": cur_layer_idx + (2 if args.style == "ink-wash" else 1),
            "total_strokes": tot_s,
            "duration_sec": elapsed_live,
            "psnr_db": psnr_live,
            "mean_delta_e": de_live,
            "focus_psnr_db": focus_psnr,
            "color_space": args.color_space,
            "inverse_glaze": use_inverse_glaze,
            "pen_taper": bool(args.pen_taper),
            "fast_palette": bool(args.fast_palette),
            "cache_hits": drv.cache_hits,
            "picker_hits": drv.picker_hits,
            "dialog_picks": drv.dialog_picks,
            "passes": live_pass_stats,
        })
        print(f"[LIVE DONE] {w}x{h} ({args.style}, {args.color_space}, inv={use_inverse_glaze}, pen={args.pen_taper}, ml={bool(semantic_layers)}): {tot_s} strokes in {elapsed_live:.1f}s | PSNR={psnr_live:.2f} dB | dE={de_live:.2f} | Focus={focus_psnr:.2f} dB")
    except AbortRequestedError as e:
        aborted = True
        print(f"[ABORTED] {e}", flush=True)
    finally:
        _stop_recorder(ffmpeg_proc, args.record)
        # Save editable .paint project AFTER stopping recorder so F12 Save As dialog never appears in the video!
        if args.save_project and not args.keep_open and not aborted:
            try:
                ok_proj = drv.save_paint_project(args.save_project, overwrite=args.overwrite_project)
                print(f"[LIVE] Saved editable .paint project -> {args.save_project} (ok={ok_proj})", flush=True)
            except Exception as e:
                print(f"[LIVE] .paint save skipped: {e}", flush=True)
        drv.close()

    if args.record and args.timelapse and not args.keep_open and not aborted:
        export_timelapse(args.record, args.timelapse, speed=args.speed)


if __name__ == "__main__":
    main()

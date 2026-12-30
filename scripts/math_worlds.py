"""
Pure-Math 3D "Artist's Mental Vision" World Synthesizers (ZERO external reference images!).
Generates gallery-grade, cinematically lit original compositions from pure equations
(Rayleigh/Mie scattering, volumetric fBm clouds, 3D raymarched terrain with cast shadows,
1-point perspective rainy neon cityscapes, and curl-noise cosmic ringed-planet nebulae)
to guide live closed-loop stroke-by-stroke painting inside Windows 11 Microsoft Paint.

CLI usage:
  python math_worlds.py --world shinkai-alpine --output vision.png --width 960 --height 540
  python math_worlds.py --world cyberpunk-alley --output vision.png --width 960 --height 540
  python math_worlds.py --world cosmic-monolith --output vision.png --width 960 --height 540
"""

import argparse
import math
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image


# ---------- Vectorized 2D Value Noise, Multi-Octave fBm & Divergence-Free Curl Noise ----------
def _hash2(ix: np.ndarray, iy: np.ndarray, seed: int = 0) -> np.ndarray:
    n = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    n = ((n ^ (n >> 13)) * 1274126177) & 0xFFFFFFFF
    n = n ^ (n >> 16)
    return (n & 0xFFFFFF).astype(np.float32) / 16777216.0


def value_noise_2d(x: np.ndarray, y: np.ndarray, seed: int = 0) -> np.ndarray:
    ix = np.floor(x).astype(np.int32)
    iy = np.floor(y).astype(np.int32)
    fx = x - ix
    fy = y - iy
    ux = fx * fx * (3.0 - 2.0 * fx)
    uy = fy * fy * (3.0 - 2.0 * fy)
    a = _hash2(ix, iy, seed)
    b = _hash2(ix + 1, iy, seed)
    c = _hash2(ix, iy + 1, seed)
    d = _hash2(ix + 1, iy + 1, seed)
    return (a * (1.0 - ux) + b * ux) * (1.0 - uy) + (c * (1.0 - ux) + d * ux) * uy


def fbm2(x: np.ndarray, y: np.ndarray, octaves: int = 5, lacunarity: float = 2.02,
         gain: float = 0.5, seed: int = 0, ridged: bool = False) -> np.ndarray:
    val = np.zeros_like(x, dtype=np.float32)
    amp = 0.5
    freq = 1.0
    c_r, s_r = 0.80, 0.60
    px, py = x.astype(np.float32), y.astype(np.float32)
    for o in range(octaves):
        n = value_noise_2d(px * freq, py * freq, seed=seed + o * 31)
        if ridged:
            n = 1.0 - np.abs(2.0 * n - 1.0)
            n = n * n
        val += amp * n
        px, py = c_r * px - s_r * py, s_r * px + c_r * py
        freq *= lacunarity
        amp *= gain
    return val


def curl_flow_field(h: int, w: int, scale: float = 110.0, seed: int = 42):
    """Returns a smooth divergence-free curl-noise vector field (tx, ty) for Van Gogh / fluid impasto brushwork."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    psi = fbm2(xx / scale, yy / scale, octaves=4, seed=seed)
    gy, gx = np.gradient(psi)
    # Curl of scalar potential psi = (dpsi/dy, -dpsi/dx)
    tx, ty = gy, -gx
    nrm = np.sqrt(tx * tx + ty * ty) + 1e-6
    return (tx / nrm).astype(np.float32), (ty / nrm).astype(np.float32)


# ==============================================================================
# WORLD 1: Shinkai Alpine Twilight Lake (3D Raymarched fBm + Volumetric Clouds)
# ==============================================================================
def render_shinkai_alpine(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    t0 = time.time()
    H, W = height, width
    horizon_y = int(H * 0.63)
    aspect = W / H
    xs = (np.arange(W, dtype=np.float32) / (W - 1) - 0.5) * aspect
    ys = (horizon_y - np.arange(H, dtype=np.float32)) / H
    U, V = np.meshgrid(xs, ys)

    sun_u, sun_v = -0.22, 0.135
    sun_dir = np.array([sun_u, sun_v, 1.0], dtype=np.float32)
    sun_dir /= np.linalg.norm(sun_dir)

    def eval_sky(u_g, v_g):
        vg = np.maximum(v_g, 0.001)
        t_alt = np.clip(vg / 0.65, 0.0, 1.0)
        c_zen = np.array([0.07, 0.13, 0.34], np.float32)
        c_mid = np.array([0.24, 0.30, 0.58], np.float32)
        c_ros = np.array([0.74, 0.36, 0.48], np.float32)
        c_hor = np.array([1.00, 0.66, 0.38], np.float32)
        w1 = np.clip(t_alt / 0.22, 0.0, 1.0)
        w2 = np.clip((t_alt - 0.22) / 0.33, 0.0, 1.0)
        w3 = np.clip((t_alt - 0.55) / 0.45, 0.0, 1.0)
        sky = (1 - w1)[..., None] * c_hor + w1[..., None] * c_ros
        sky = (1 - w2)[..., None] * sky + w2[..., None] * c_mid
        sky = (1 - w3)[..., None] * sky + w3[..., None] * c_zen

        dist_s = np.sqrt((u_g - sun_u) ** 2 + (v_g - sun_v) ** 2)
        sky += np.exp(-dist_s * 2.4)[..., None] * np.array([0.45, 0.24, 0.10], np.float32)
        sky += np.exp(-dist_s * 11.0)[..., None] * np.array([0.65, 0.48, 0.22], np.float32)
        disc = np.clip(1.0 - (dist_s - 0.032) / 0.012, 0.0, 1.0)
        sky = sky * (1 - disc[..., None]) + disc[..., None] * np.array([1.0, 0.98, 0.88], np.float32)

        # Volumetric self-shadowed towering cumulus clouds
        cx, cy = u_g * 2.6 + 1.2, vg * 3.8 + 0.5
        wx = fbm2(cx * 1.1, cy * 1.1, octaves=3, seed=seed + 10) * 0.55
        wy = fbm2(cx * 1.1 + 4.3, cy * 1.1 + 1.7, octaves=3, seed=seed + 20) * 0.55
        cn = fbm2(cx + wx, cy + wy, octaves=5, seed=seed + 30)
        env = np.clip(
            1.25 * np.exp(-((u_g - 0.36) / 0.34) ** 2 - ((vg - 0.27) / 0.24) ** 2)
            + 0.95 * np.exp(-((u_g + 0.50) / 0.38) ** 2 - ((vg - 0.36) / 0.16) ** 2)
            + 0.55 * np.exp(-((vg - 0.48) / 0.16) ** 2), 0.0, 1.35
        )
        dens = np.clip((cn * env - 0.26) * 3.2, 0.0, 1.0)
        du, dv = sun_u - u_g, sun_v - vg
        dl = np.sqrt(du * du + dv * dv) + 1e-4
        su, sv = du / dl * 0.065, dv / dl * 0.065
        cn_s = fbm2((u_g + su) * 2.6 + 1.2 + wx, np.maximum(vg + sv, 0.01) * 3.8 + 0.5 + wy, octaves=4, seed=seed + 30)
        env_s = np.clip(
            1.25 * np.exp(-((u_g + su - 0.36) / 0.34) ** 2 - ((vg + sv - 0.27) / 0.24) ** 2)
            + 0.95 * np.exp(-((u_g + su + 0.50) / 0.38) ** 2 - ((vg + sv - 0.36) / 0.16) ** 2)
            + 0.55 * np.exp(-((vg - 0.48) / 0.16) ** 2), 0.0, 1.35
        )
        dens_s = np.clip((cn_s * env_s - 0.26) * 3.2, 0.0, 1.0)
        sun_lit = np.clip(1.0 - np.clip(dens_s * 1.15 - dens * 0.35, 0.0, 1.0) * 1.35 + (vg - 0.20) * 0.6, 0.0, 1.0)
        rim = np.exp(-dist_s * 2.2) * np.clip(1.0 - dens * 0.65, 0.0, 1.0)
        c_sh = np.array([0.23, 0.21, 0.38], np.float32)
        c_md = np.array([0.82, 0.56, 0.58], np.float32)
        c_lt = np.array([1.00, 0.90, 0.76], np.float32)
        wc, wh = np.clip(sun_lit * 1.6, 0.0, 1.0), np.clip((sun_lit - 0.45) / 0.55, 0.0, 1.0)
        cc = (1 - wc)[..., None] * c_sh + wc[..., None] * c_md
        cc = (1 - wh)[..., None] * cc + wh[..., None] * c_lt + rim[..., None] * np.array([0.42, 0.26, 0.12], np.float32)
        ca = np.clip(dens * 0.92 * np.clip((vg - 0.02) / 0.14, 0.0, 1.0), 0.0, 0.96)
        out = sky * (1 - ca[..., None]) + cc * ca[..., None]

        # Crepuscular god rays
        ang = np.arctan2(vg - sun_v, u_g - sun_u)
        ray = ((0.5 + 0.5 * np.sin(ang * 13.0 + 0.7)) ** 4) * (0.5 + 0.5 * np.cos(ang * 7.0 - 0.4))
        out += (ray * np.exp(-dist_s * 1.6) * 0.14 * np.clip(vg / 0.06, 0.0, 1.0))[..., None] * np.array([1.0, 0.80, 0.52], np.float32)
        return np.clip(out, 0.0, 1.0)

    def terrain_h(tx, tz):
        valley = 0.28 + 0.72 * np.clip(np.abs(tx + 0.15) / 1.45, 0.0, 1.0) ** 1.15
        hr = 0.62 * np.exp(-((tx - 1.35) / 0.85) ** 2 - ((tz - 3.6) / 1.1) ** 2)
        hl = 0.55 * np.exp(-((tx + 1.55) / 0.90) ** 2 - ((tz - 3.2) / 1.1) ** 2)
        fp = 0.72 * np.exp(-((tx - 0.45) / 1.25) ** 2 - ((tz - 5.8) / 1.3) ** 2)
        bf = fbm2(tx * 0.65 + 3.1, tz * 0.65 + 1.4, octaves=6, seed=seed + 100, ridged=True)
        dt = fbm2(tx * 2.4, tz * 2.4, octaves=3, seed=seed + 200) * 0.06
        return (bf * 0.95 * valley + hr + hl + fp + dt) * np.clip((tz - 1.65) / 1.3, 0.0, 1.0)

    # Render upper scene (sky + 3D mountains)
    img = np.zeros((H, W, 3), np.float32)
    img[:horizon_y] = eval_sky(U[:horizon_y], V[:horizon_y])
    m_mask = (V[:horizon_y] >= -0.002) & (V[:horizon_y] < 0.36)
    u_m, v_m = U[:horizon_y][m_mask], V[:horizon_y][m_mask]
    cam_y = 0.22
    t_hit = np.full_like(u_m, -1.0)
    hit = np.zeros_like(u_m, dtype=bool)
    z_steps = np.geomspace(1.70, 7.80, 84).astype(np.float32)
    pz_prev = z_steps[0]
    pdiff = cam_y + v_m * pz_prev - terrain_h(u_m * pz_prev, np.full_like(u_m, pz_prev))
    for z in z_steps[1:]:
        act = ~hit
        if not np.any(act):
            break
        diff = cam_y + v_m[act] * z - terrain_h(u_m[act] * z, np.full(int(act.sum()), z, np.float32))
        cr = diff <= 0.0
        if np.any(cr):
            c_idx = np.where(act)[0][cr]
            frac = np.clip(pdiff[c_idx] / (pdiff[c_idx] - diff[cr] + 1e-6), 0.0, 1.0)
            t_hit[c_idx] = pz_prev + frac * (z - pz_prev)
            hit[c_idx] = True
        pdiff[act] = diff
        pz_prev = z

    if np.any(hit):
        zh = t_hit[hit]
        px, pz = u_m[hit] * zh, zh
        py = terrain_h(px, pz)
        eps = 0.022
        hx = terrain_h(px + eps, pz) - terrain_h(px - eps, pz)
        hz = terrain_h(px, pz + eps) - terrain_h(px, pz - eps)
        nx, ny, nz = -hx / (2 * eps), np.ones_like(hx), -hz / (2 * eps)
        nl = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
        nx /= nl; ny /= nl; nz /= nl
        sh = np.ones_like(px)
        for sd in (0.18, 0.42, 0.80, 1.25):
            sh = np.minimum(sh, 1.0 - np.clip((terrain_h(px + sun_dir[0] * sd, pz + sun_dir[2] * sd) - (py + sun_dir[1] * sd)) * 8.0, 0.0, 1.0) * 0.85)
        direct = np.clip(nx * sun_dir[0] + ny * sun_dir[1] + nz * sun_dir[2], 0.0, 1.0) * sh
        rv = fbm2(px * 4.5, pz * 4.5, octaves=3, seed=seed + 300)
        sn = np.clip((py - 0.56 + ny * 0.30 + rv * 0.12) * 5.2, 0.0, 1.0)
        pn = np.clip((0.46 - py + ny * 0.12) * 4.8, 0.0, 1.0) * (1.0 - sn)
        alb = (np.array([0.24, 0.22, 0.27], np.float32) * (0.75 + 0.5 * rv[..., None])) * (1 - pn[..., None]) + (np.array([0.09, 0.18, 0.14], np.float32) * (0.7 + 0.6 * rv[..., None])) * pn[..., None]
        alb = alb * (1 - sn[..., None]) + np.array([0.92, 0.93, 0.97], np.float32) * sn[..., None]
        lit = alb * (direct[..., None] * np.array([1.85, 1.04, 0.50], np.float32) + (0.32 + 0.68 * ny[..., None]) * np.array([0.24, 0.32, 0.56], np.float32))
        lit += (sn * direct ** 2)[..., None] * np.array([0.35, 0.22, 0.10], np.float32)
        fog = np.clip(1.0 - np.exp(-((zh - 1.5) * 0.25) ** 1.35), 0.0, 0.86)
        ds = np.sqrt((u_m[hit] - sun_u) ** 2 + (v_m[hit] - sun_v) ** 2)
        fcol = np.array([0.46, 0.38, 0.56], np.float32) + np.exp(-ds * 1.9)[..., None] * np.array([0.48, 0.28, 0.16], np.float32)
        lit = lit * (1 - fog[..., None]) + fcol * fog[..., None]
        fidx = np.where(m_mask)
        img[fidx[0][hit], fidx[1][hit]] = np.clip(lit, 0.0, 1.0)

    # Fresnel mirror lake
    ul, vl = U[horizon_y:], -V[horizon_y:]
    wz = 0.22 / np.maximum(vl, 0.004)
    wx = ul * wz
    wnx = (fbm2(wx * 2.2, wz * 5.8, octaves=4, seed=seed + 400) - 0.5) * 0.055
    wny = (fbm2(wx * 1.8 + 7.1, wz * 7.5 + 2.3, octaves=4, seed=seed + 450) - 0.5) * 0.042
    rs = np.clip(vl / 0.10, 0.15, 1.0)
    mx = (((ul + wnx * rs) / aspect + 0.5) * (W - 1)).astype(np.float32)
    my = (horizon_y - np.clip(vl + wny * rs, 0.002, 0.55) * H).astype(np.float32)
    refl = cv2.remap(img[:horizon_y], np.clip(mx, 0, W - 1), np.clip(my, 0, horizon_y - 1), cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    fres = np.clip(0.32 + 0.68 * ((1.0 - np.clip(vl / 0.42, 0.0, 1.0)) ** 2.4), 0.28, 0.94)
    lake = refl * (0.88 * fres[..., None]) + np.array([0.05, 0.11, 0.19], np.float32) * (1 - fres[..., None])
    gl_env = np.exp(-((ul - sun_u) / (0.03 + 0.18 * (vl / 0.37))) ** 2)
    crest = np.clip(fbm2(wx * 3.2, wz * 11.0, octaves=3, seed=seed + 500) - 0.54, 0.0, 1.0) * 6.5
    lake += np.clip(gl_env * (0.35 + crest * 2.2), 0.0, 1.6)[..., None] * np.array([0.95, 0.64, 0.30], np.float32)
    img[horizon_y:] = np.clip(lake, 0.0, 1.0)

    mist = np.exp(-((np.arange(H, dtype=np.float32) - horizon_y) / 14.0) ** 2)[:, None]
    img = img * (1 - 0.28 * mist[..., None]) + np.array([0.78, 0.56, 0.54], np.float32) * (0.28 * mist[..., None])
    fg = np.clip(np.round(np.power(np.clip(img, 0.0, 1.0), 0.95) * 255.0), 0, 255).astype(np.uint8)

    # Foreground rocky shore, Torii gate, organic pines, glowing lantern & birds
    yy, xx = np.mgrid[0:H, 0:W]
    sc = H / 540.0
    sr = H - 14 - (118 * np.clip((xx - W * 0.60) / (W * 0.40), 0.0, 1.0) ** 1.32)
    sr -= 26 * (fbm2(xx / 38.0, np.zeros_like(xx, np.float32), octaves=4, seed=seed + 600) - 0.5)
    rn = fbm2(xx / 24.0, yy / 18.0, octaves=3, seed=seed + 610)
    fg_f = fg.astype(np.float32)
    sm = yy >= sr
    fg_f[sm] = np.stack([18 + 18 * rn, 15 + 14 * rn, 26 + 18 * rn], axis=2)[sm]
    fg_f += (np.exp(-((yy - sr) / 3.2) ** 2) * np.clip((xx - W * 0.60) / (W * 0.15), 0.0, 1.0))[..., None] * np.array([95, 52, 30], np.float32)
    fg = np.clip(fg_f, 0, 255).astype(np.uint8)

    gx, gy = int(W * 0.72), int(H * 0.75)
    tc, tr = (24, 14, 26), (225, 118, 68)
    cv2.line(fg, (gx - int(28 * sc), gy), (gx - int(24 * sc), gy - int(82 * sc)), tc, max(2, int(7 * sc)), cv2.LINE_AA)
    cv2.line(fg, (gx + int(28 * sc), gy), (gx + int(24 * sc), gy - int(82 * sc)), tc, max(2, int(7 * sc)), cv2.LINE_AA)
    cv2.line(fg, (gx - int(42 * sc), gy - int(62 * sc)), (gx + int(42 * sc), gy - int(62 * sc)), tc, max(2, int(5 * sc)), cv2.LINE_AA)
    kas = np.array([[gx - int(54 * sc), gy - int(90 * sc)], [gx - int(25 * sc), gy - int(84 * sc)],
                    [gx + int(25 * sc), gy - int(84 * sc)], [gx + int(54 * sc), gy - int(90 * sc)],
                    [gx + int(48 * sc), gy - int(79 * sc)], [gx - int(48 * sc), gy - int(79 * sc)]], np.int32)
    cv2.fillPoly(fg, [kas], tc, cv2.LINE_AA)
    cv2.line(fg, (gx - int(30 * sc), gy), (gx - int(26 * sc), gy - int(80 * sc)), tr, max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.line(fg, (gx - int(52 * sc), gy - int(89 * sc)), (gx - int(22 * sc), gy - int(84 * sc)), tr, max(1, int(2 * sc)), cv2.LINE_AA)

    pf, pr = np.zeros((H, W), np.float32), np.zeros((H, W), np.float32)
    nn = fbm2(xx / 11.0, yy / 9.0, octaves=4, seed=seed + 700)
    nb = fbm2(xx / 26.0, yy / 14.0, octaves=3, seed=seed + 720)
    for txf, tyf, thf, twf in [(0.84, 0.90, 0.32, 0.055), (0.91, 0.85, 0.44, 0.068), (0.97, 0.80, 0.48, 0.072), (0.78, 0.96, 0.22, 0.045)]:
        tx0, ty0, th, tw = W * txf, H * tyf, H * thf, W * twf
        ry = (ty0 - yy) / th
        iny = (ry >= 0.0) & (ry <= 1.0)
        ry_c = np.clip(ry, 0.0, 1.0)
        hw = tw * ((1.0 - ry_c) ** 0.78) * (0.72 + 0.38 * np.abs(np.sin(ry_c * 22.0 + txf * 10.0))) * (0.65 + 0.75 * nb)
        dx = np.abs(xx - (tx0 + 6.0 * (nb - 0.5) * sc))
        cone = iny & (dx < hw + 10.0 * (nn - 0.42) * sc)
        pf = np.maximum(pf, cone.astype(np.float32))
        pr = np.maximum(pr, (iny & (xx < tx0) & (np.abs(dx - hw) < 5.5 * sc) & (nn > 0.42)).astype(np.float32))
    fg_f = fg.astype(np.float32)
    fg_f = fg_f * (1 - pf[..., None]) + np.stack([14 + 10 * nn, 18 + 14 * nn, 24 + 12 * nn], axis=2) * pf[..., None]
    fg_f += (pr * pf)[..., None] * np.array([120, 68, 34], np.float32)
    lx, ly = int(W * 0.81), int(H * 0.87)
    rl = np.sqrt((xx - lx) ** 2 + (yy - ly) ** 2)
    fg_f += (np.exp(-rl / (36 * sc)) * 0.58 + np.exp(-rl / (8 * sc)) * 0.95)[..., None] * np.array([255, 178, 74], np.float32)
    fg = np.clip(fg_f, 0, 255).astype(np.uint8)

    for bx, by, bs in [(0.34, 0.33, 7), (0.37, 0.31, 6), (0.40, 0.34, 5.5), (0.43, 0.30, 5), (0.31, 0.35, 5)]:
        px, py = int(W * bx), int(H * by)
        pb = np.array([[px - int(bs * sc), py - int(2 * sc)], [px - int(bs * 0.3 * sc), py - int(4 * sc)],
                       [px, py], [px + int(bs * 0.3 * sc), py - int(4 * sc)], [px + int(bs * sc), py - int(2 * sc)]], np.int32)
        cv2.polylines(fg, [pb], False, (36, 24, 42), max(1, int(1.5 * sc)), cv2.LINE_AA)
    print(f"[MathWorlds] shinkai-alpine ({W}x{H}) in {time.time()-t0:.2f}s")
    return fg


# ==============================================================================
# WORLD 2: Cyberpunk Rainy Neon Alley (1-Point Perspective + Wet Reflections!)
# ==============================================================================
def render_cyberpunk_alley(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    t0 = time.time()
    H, W = height, width
    sc = H / 540.0
    rng = np.random.default_rng(seed)
    vp_x, vp_y = int(W * 0.50), int(H * 0.56)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # 1. Moody neon smog sky + glowing distant megatower silhouette
    t_y = np.clip(yy / vp_y, 0.0, 1.0)
    sky_top = np.array([8, 10, 26], np.float32)
    sky_mid = np.array([26, 18, 54], np.float32)
    sky_hor = np.array([75, 28, 72], np.float32)
    img = (1 - t_y)[..., None] * sky_top + t_y[..., None] * sky_mid
    img = img * (1 - (t_y ** 2.2)[..., None]) + sky_hor * ((t_y ** 2.2)[..., None])
    # Volumetric cyan-magenta fog cone down the alley center
    dist_vp = np.sqrt(((xx - vp_x) / (W * 0.22)) ** 2 + ((yy - vp_y) / (H * 0.32)) ** 2)
    smog = fbm2(xx / 65.0, yy / 55.0, octaves=4, seed=seed + 10)
    img += np.exp(-dist_vp * 1.4)[..., None] * (0.65 + 0.6 * smog[..., None]) * np.array([40, 115, 145], np.float32)
    img += np.exp(-dist_vp * 2.8)[..., None] * np.array([150, 45, 115], np.float32)

    # Distant megacity spire right at vanishing point
    cv2.rectangle(img, (vp_x - int(36 * sc), int(H * 0.14)), (vp_x + int(36 * sc), vp_y + 10), (14, 14, 30), -1)
    cv2.rectangle(img, (vp_x - int(18 * sc), int(H * 0.06)), (vp_x + int(18 * sc), int(H * 0.16)), (16, 16, 34), -1)
    cv2.line(img, (vp_x, int(H * 0.01)), (vp_x, int(H * 0.07)), (255, 65, 120), max(1, int(2 * sc)), cv2.LINE_AA)
    # Tiny glowing spire window grid
    for wy in range(int(H * 0.17), vp_y - 10, int(10 * sc)):
        for wx in range(vp_x - int(28 * sc), vp_x + int(28 * sc), int(9 * sc)):
            if rng.random() < 0.45:
                col_w = (45, 225, 255) if rng.random() < 0.6 else (255, 185, 85)
                cv2.rectangle(img, (wx, wy), (wx + int(4 * sc), wy + int(3 * sc)), col_w, -1)

    # 2. Towering 1-Point Perspective Left & Right Alley Walls + Glowing Neon Signs!
    neon_lights = []  # (x, y, radius, (r,g,b)) for additive atmospheric bloom!
    for side in (-1, 1):
        # Perspective building wall polygon converging to vanishing point
        x_edge = 0 if side == -1 else W - 1
        x_inner_top = vp_x + side * int(W * 0.09)
        x_inner_bot = vp_x + side * int(W * 0.07)
        x_outer_bot = vp_x + side * int(W * 0.44)
        wall_poly = np.array([
            [x_edge, 0], [x_inner_top, int(H * 0.04)],
            [x_inner_bot, vp_y + int(12 * sc)], [x_outer_bot, H - 1], [x_edge, H - 1]
        ], np.int32)
        base_b = (15, 14, 28) if side == -1 else (18, 13, 28)
        cv2.fillPoly(img, [wall_poly], base_b, cv2.LINE_AA)

        # Recessed building facade slices & glowing windows along perspective depth z in [0.15..0.92]
        for d in np.linspace(0.14, 0.90, 8):
            # Interpolate between vanishing point and foreground edge
            bx = int(vp_x + side * (W * 0.08 + d * W * 0.42))
            bx2 = int(vp_x + side * (W * 0.08 + min(1.0, d + 0.09) * W * 0.42))
            y_floor = int(vp_y + d * (H - vp_y) * 0.98)
            y_roof = int(H * (0.04 - d * 0.04))
            shade = (int(12 + 12 * (1 - d)), int(13 + 10 * (1 - d)), int(26 + 18 * (1 - d)))
            cv2.rectangle(img, (min(bx, bx2), max(0, y_roof)), (max(bx, bx2), min(H - 1, y_floor)), shade, -1)
            cv2.line(img, (bx, max(0, y_roof)), (bx, min(H - 1, y_floor)), (34, 30, 56), max(1, int(2 * sc)))

            # Lit apartment windows
            n_rows = int(4 + d * 6)
            for rw in range(n_rows):
                wy = int(y_roof + 25 + rw * ((y_floor - y_roof - 45) / max(1, n_rows)))
                if rng.random() < 0.42:
                    ww = max(4, int(18 * d * sc))
                    wh = max(3, int(10 * d * sc))
                    wx = (bx + bx2) // 2 - ww // 2
                    wc = (255, 195, 95) if rng.random() < 0.55 else (65, 220, 255)
                    cv2.rectangle(img, (wx, wy), (wx + ww, wy + wh), wc, -1)

            # Vertical & Horizontal Neon Signs jutting out into the alley!
            if rng.random() < 0.82:
                sx = int(vp_x + side * (W * 0.065 + d * W * 0.31))
                sy = int(vp_y - (40 + rng.uniform(10, 145) * d) * sc)
                sw_n = max(8, int(rng.uniform(14, 34) * (0.35 + d) * sc))
                sh_n = max(14, int(rng.uniform(28, 76) * (0.35 + d) * sc))
                palette_neon = [(255, 42, 148), (38, 238, 255), (255, 178, 42), (168, 65, 255), (45, 255, 168)]
                nc = palette_neon[int(rng.integers(0, len(palette_neon)))]
                cv2.rectangle(img, (sx - sw_n // 2, sy - sh_n // 2), (sx + sw_n // 2, sy + sh_n // 2), nc, -1)
                # Bright white-hot inner neon tube core!
                cv2.rectangle(img, (sx - sw_n // 4, sy - sh_n // 3), (sx + sw_n // 4, sy + sh_n // 3), (255, 250, 255), -1)
                neon_lights.append((sx, sy, (26 + 58 * d) * sc, nc))

    # 3. Additive Atmospheric Neon Bloom across all glowing signs!
    for nx, ny, nrad, ncol in neon_lights:
        r2 = np.sqrt((xx - nx) ** 2 + (yy - ny) ** 2)
        bloom = np.exp(-r2 / max(6.0, nrad)) * 0.42 + np.exp(-r2 / max(3.0, nrad * 0.28)) * 0.48
        img += bloom[..., None] * np.array(ncol, np.float32)

    # 4. Wet Rain-Slicked Asphalt Street with Shimmering Perspective Neon Reflections!
    street_y = vp_y + int(10 * sc)
    # Street trapezoid mask
    street_half_w = (W * 0.075) + ((yy - street_y) / max(1.0, H - street_y)) * (W * 0.41)
    on_street = (yy >= street_y) & (np.abs(xx - vp_x) <= street_half_w)

    # Mirror upper neon alley onto wet street with puddle roughness perturbation!
    sh_s = H - street_y
    src_up = np.clip(img[max(0, street_y - sh_s):street_y], 0, 255).astype(np.float32)[::-1]
    src_up = cv2.resize(src_up, (W, sh_s), interpolation=cv2.INTER_LINEAR)
    puddle_n = fbm2(xx[street_y:] / 16.0, yy[street_y:] / 4.5, octaves=4, seed=seed + 88)
    mx = np.clip(xx[street_y:] + (puddle_n - 0.5) * 18.0, 0, W - 1).astype(np.float32)
    my = np.clip(np.arange(sh_s, dtype=np.float32)[:, None] + (puddle_n - 0.5) * 14.0, 0, sh_s - 1).astype(np.float32)
    wet_refl = cv2.remap(src_up, mx, np.broadcast_to(my, (sh_s, W)).astype(np.float32), cv2.INTER_LINEAR)
    asphalt = np.array([12, 13, 22], np.float32) * (0.65 + 0.7 * puddle_n[..., None])
    wet_mix = np.clip(0.35 + 0.55 * puddle_n, 0.25, 0.88)[..., None]
    street_col = wet_refl * (0.85 * wet_mix) + asphalt * (1.0 - wet_mix)
    st_mask = on_street[street_y:]
    img[street_y:][st_mask] = street_col[st_mask]

    # 5. Lone Silhouetted Cyberpunk Traveler with Glowing Cyan-Rim Umbrella walking toward the neon haze!
    tx, ty = int(W * 0.50), int(H * 0.80)
    # Coat & legs silhouette
    cv2.ellipse(img, (tx, ty - int(34 * sc)), (int(12 * sc), int(30 * sc)), 0, 0, 360, (10, 10, 18), -1, cv2.LINE_AA)
    cv2.line(img, (tx - int(4 * sc), ty - int(10 * sc)), (tx - int(7 * sc), ty + int(16 * sc)), (10, 10, 18), max(2, int(5 * sc)), cv2.LINE_AA)
    cv2.line(img, (tx + int(4 * sc), ty - int(10 * sc)), (tx + int(7 * sc), ty + int(16 * sc)), (10, 10, 18), max(2, int(5 * sc)), cv2.LINE_AA)
    # Umbrella dome with magenta & cyan neon rim highlights!
    cv2.ellipse(img, (tx, ty - int(66 * sc)), (int(34 * sc), int(18 * sc)), 0, 180, 360, (18, 16, 32), -1, cv2.LINE_AA)
    cv2.ellipse(img, (tx, ty - int(66 * sc)), (int(34 * sc), int(18 * sc)), 0, 185, 270, (255, 70, 170), max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.ellipse(img, (tx, ty - int(66 * sc)), (int(34 * sc), int(18 * sc)), 0, 270, 355, (60, 238, 255), max(1, int(2 * sc)), cv2.LINE_AA)

    # Diagonal glistening rain streaks catching neon light!
    out_u8 = np.clip(img, 0, 255).astype(np.uint8)
    for _ in range(180):
        rx = int(rng.integers(0, W))
        ry = int(rng.integers(0, H - 20))
        rlen = int(rng.uniform(12, 32) * sc)
        rc = tuple(int(min(255, out_u8[ry, rx, c] * 0.5 + 115)) for c in range(3))
        cv2.line(out_u8, (rx, ry), (rx - int(rlen * 0.18), ry + rlen), rc, 1, cv2.LINE_AA)

    print(f"[MathWorlds] cyberpunk-alley ({W}x{H}) in {time.time()-t0:.2f}s")
    return out_u8


# ==============================================================================
# WORLD 3: Surreal Cosmic Nebula & Floating Monolith (Domain-Warped Curl Art!)
# ==============================================================================
def render_cosmic_monolith(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    t0 = time.time()
    H, W = height, width
    sc = H / 540.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u = (xx - W * 0.5) / H
    v = (H * 0.5 - yy) / H

    # 1. Domain-warped multi-layer cosmic nebula (deep space -> electric cyan -> solar gold -> cosmic magenta!)
    wx = fbm2(u * 2.4 + 1.1, v * 2.4 - 0.7, octaves=4, seed=seed + 5) * 1.1
    wy = fbm2(u * 2.4 - 2.3, v * 2.4 + 1.9, octaves=4, seed=seed + 15) * 1.1
    n1 = fbm2(u * 2.2 + wx, v * 2.2 + wy, octaves=5, seed=seed + 25)
    n2 = fbm2(u * 3.8 - wy * 0.8, v * 3.8 + wx * 0.8, octaves=5, seed=seed + 35, ridged=True)

    img = np.zeros((H, W, 3), np.float32)
    img += np.array([6, 8, 22], np.float32)
    img += (np.clip(n1 - 0.25, 0, 1) ** 1.4)[..., None] * np.array([35, 145, 205], np.float32)
    img += (np.clip(n2 - 0.18, 0, 1) ** 1.8)[..., None] * np.array([225, 65, 145], np.float32)
    img += (np.clip(n1 * n2 * 1.8 - 0.15, 0, 1) ** 1.6)[..., None] * np.array([255, 190, 95], np.float32)

    # 2. Giant Ringed Gas Planet with 3D Crescent Terminator Lighting!
    pcx, pcy, pr = W * 0.68, H * 0.34, H * 0.24
    dx, dy = (xx - pcx) / pr, (yy - pcy) / pr
    r2 = dx * dx + dy * dy
    in_p = r2 <= 1.0
    if np.any(in_p):
        pz = np.sqrt(np.maximum(0.0, 1.0 - r2))
        # Banded gas-giant storms
        band = fbm2(dx * 2.2, dy * 6.5 + fbm2(dx * 3, dy * 3, octaves=3, seed=seed + 50) * 0.6, octaves=4, seed=seed + 60)
        p_alb = (1 - band[..., None]) * np.array([68, 95, 175], np.float32) + band[..., None] * np.array([235, 175, 145], np.float32)
        # Crescent sun lighting from upper-left (-0.7, -0.5, 0.5)
        ndotl = np.clip(-0.72 * dx - 0.42 * dy + 0.55 * pz, 0.0, 1.0)
        rim = np.clip((1.0 - pz) ** 2.6 * (ndotl + 0.25), 0.0, 1.0)
        p_col = p_alb * (0.06 + 1.05 * ndotl[..., None]) + rim[..., None] * np.array([120, 225, 255], np.float32)
        img[in_p] = p_col[in_p]

    # Tilted planetary rings (behind & in front of planet!)
    ang = math.radians(-22)
    rx = (xx - pcx) * math.cos(ang) - (yy - pcy) * math.sin(ang)
    ry = ((xx - pcx) * math.sin(ang) + (yy - pcy) * math.cos(ang)) * 3.8
    rr = np.sqrt(rx * rx + ry * ry) / pr
    in_ring = (rr >= 1.25) & (rr <= 2.35) & ((~in_p) | (ry > 0))
    ring_pat = (0.55 + 0.45 * np.sin(rr * 38.0)) * np.exp(-((rr - 1.75) / 0.48) ** 2)
    ring_col = np.array([230, 195, 165], np.float32) * ring_pat[..., None]
    ra = np.clip(ring_pat * 0.72, 0.0, 0.80) * in_ring.astype(np.float32)
    img = img * (1 - ra[..., None]) + ring_col * ra[..., None]

    # 3. Luminous Sea of Clouds at Bottom + Floating Glowing Basalt Monolith!
    cloud_y = H * 0.74
    c_wave = fbm2(xx / 85.0, yy / 32.0, octaves=5, seed=seed + 90)
    in_cloud = np.clip((yy - (cloud_y - 45 * c_wave * sc)) / (35.0 * sc), 0.0, 1.0)
    cl_col = (1 - c_wave[..., None]) * np.array([26, 22, 62], np.float32) + c_wave[..., None] * np.array([185, 115, 165], np.float32)
    img = img * (1 - in_cloud[..., None]) + cl_col * in_cloud[..., None]

    # Floating obsidian monolith on left-center with golden glowing portal ring behind it!
    mx, my = int(W * 0.34), int(H * 0.52)
    # Glowing golden-cyan energy halo behind monolith
    rm = np.sqrt((xx - mx) ** 2 + (yy - my) ** 2)
    ring_g = np.exp(-((rm - 72 * sc) / (10 * sc)) ** 2)
    img += ring_g[..., None] * np.array([255, 200, 95], np.float32) * 1.15
    img += np.exp(-rm / (95 * sc))[..., None] * np.array([55, 145, 215], np.float32) * 0.55
    mono = np.array([[mx, my - int(115 * sc)], [mx + int(34 * sc), my - int(75 * sc)],
                     [mx + int(28 * sc), my + int(82 * sc)], [mx, my + int(118 * sc)],
                     [mx - int(32 * sc), my + int(76 * sc)], [mx - int(36 * sc), my - int(70 * sc)]], np.int32)
    out_u8 = np.clip(img, 0, 255).astype(np.uint8)
    cv2.fillPoly(out_u8, [mono], (16, 14, 28), cv2.LINE_AA)
    # Bright glowing cyan facet edge & golden rune vertical fissure!
    cv2.line(out_u8, (mx, my - int(112 * sc)), (mx + int(32 * sc), my - int(74 * sc)), (140, 235, 255), max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.line(out_u8, (mx, my - int(75 * sc)), (mx, my + int(75 * sc)), (255, 230, 140), max(2, int(3 * sc)), cv2.LINE_AA)

    # Crisp background stars (masked cleanly outside both planet and monolith!)
    mono_mask = np.zeros((H, W), dtype=np.uint8)
    cv2.fillPoly(mono_mask, [mono], 255)
    rng = np.random.default_rng(seed + 111)
    for _ in range(180):
        sx, sy = int(rng.integers(5, W - 5)), int(rng.integers(5, int(H * 0.72)))
        if (sx - pcx) ** 2 + (sy - pcy) ** 2 > (pr * 1.05) ** 2 and mono_mask[sy, sx] == 0:
            out_u8[sy, sx] = (245, 248, 255)

    print(f"[MathWorlds] cosmic-monolith ({W}x{H}) in {time.time()-t0:.2f}s")
    return out_u8


# ==============================================================================
# WORLD 4: Stormy Coastal Lighthouse at Twilight (Volumetric Beam + Ocean Foam!)
# ==============================================================================
def render_stormy_lighthouse(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    t0 = time.time()
    H, W = height, width
    sc = H / 540.0
    horizon_y = int(H * 0.56)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    # 1. Brooding twilight storm sky with dramatic golden-amber horizon break
    ty = np.clip(yy / max(1, horizon_y), 0.0, 1.0)
    sky = (1 - ty)[..., None] * np.array([14, 24, 44], np.float32) + ty[..., None] * np.array([48, 66, 94], np.float32)
    break_d = np.sqrt(((xx - W * 0.28) / (W * 0.36)) ** 2 + ((yy - horizon_y * 0.94) / (H * 0.16)) ** 2)
    sky += np.exp(-break_d * 1.45)[..., None] * np.array([185, 118, 62], np.float32)
    wx = fbm2(xx / 95.0, yy / 55.0, octaves=4, seed=seed + 11)
    wy = fbm2(xx / 95.0 + 3.4, yy / 55.0 + 1.9, octaves=4, seed=seed + 23)
    cd = fbm2(xx / 72.0 + 0.9 * wx, yy / 42.0 + 0.7 * wy, octaves=5, seed=seed + 37)
    cd_lo = fbm2(xx / 72.0 + 0.9 * wx, (yy + 10.0 * sc) / 42.0 + 0.7 * wy, octaves=4, seed=seed + 37)
    c_mask = np.clip((cd - 0.36) * 2.4, 0.0, 1.0) * np.clip((horizon_y - yy) / (H * 0.08), 0.0, 1.0)
    rim_under = np.clip((cd - cd_lo) * 4.5, 0.0, 1.0) * np.exp(-break_d * 1.2)
    c_col = np.array([22, 30, 48], np.float32) + cd[..., None] * np.array([42, 52, 72], np.float32)
    c_col += rim_under[..., None] * np.array([225, 165, 105], np.float32)
    img = sky * (1 - c_mask[..., None] * 0.85) + c_col * (c_mask[..., None] * 0.85)

    # 2. Perspective Stormy Ocean with emerald subsurface wave crests & swirling white foam!
    vl = np.maximum(0.006, (yy - horizon_y) / (H - horizon_y))
    oz = 0.25 / vl
    ox = ((xx - W * 0.5) / W) * oz * 2.2
    wave_h = fbm2(ox * 1.8, oz * 4.2, octaves=5, seed=seed + 61, ridged=True)
    wave_d = fbm2(ox * 4.5 + 2.1, oz * 9.5 + 1.3, octaves=4, seed=seed + 73)
    deep_sea = np.array([12, 28, 46], np.float32)
    mid_sea = np.array([22, 62, 82], np.float32)
    emerald_crest = np.array([58, 138, 135], np.float32)
    sea = deep_sea * (1 - wave_h[..., None]) + mid_sea * wave_h[..., None]
    crest_m = np.clip((wave_h - 0.55) * 3.8, 0.0, 1.0)
    sea = sea * (1 - crest_m[..., None] * 0.65) + emerald_crest * (crest_m[..., None] * 0.65)
    glint = np.exp(-((xx - W * 0.28) / (W * (0.08 + 0.22 * vl))) ** 2) * np.clip((wave_h - 0.42) * 3.2, 0.0, 1.0)
    sea += glint[..., None] * np.array([195, 132, 72], np.float32) * 0.72
    foam = np.clip((wave_h * 0.65 + wave_d * 0.45 - 0.70) * 5.2, 0.0, 1.0) * np.clip(vl * 2.2, 0.15, 1.0)
    sea = sea * (1 - foam[..., None] * 0.88) + np.array([228, 236, 242], np.float32) * (foam[..., None] * 0.88)
    in_sea = yy >= horizon_y
    img[in_sea] = sea[in_sea]

    # 3. Craggy Basalt Sea Cliff on right promontory (natural fractal slope into sea — no vertical cut!)
    t_slope = np.clip((xx - W * 0.44) / (W * 0.34), 0.0, 1.0)
    cliff_top = H * 1.05 - 295 * sc * (t_slope ** 1.35)
    cliff_top += 42 * sc * np.clip((xx - W * 0.80) / (W * 0.20), 0.0, 1.0)
    cliff_top -= 30 * sc * (fbm2(xx / 32.0, np.zeros_like(xx), octaves=4, seed=seed + 91) - 0.46)
    in_cliff = yy >= cliff_top
    rock_n = fbm2(xx / 18.0, yy / 14.0, octaves=4, seed=seed + 101, ridged=True)
    rock_col = np.stack([20 + 36 * rock_n, 22 + 34 * rock_n, 30 + 38 * rock_n], axis=2)
    cliff_rim = np.exp(-((yy - cliff_top) / (6.5 * sc)) ** 2) * np.clip((xx - W * 0.48) / (W * 0.22), 0.0, 1.0)
    img[in_cliff] = rock_col[in_cliff]
    img += cliff_rim[..., None] * np.array([155, 102, 58], np.float32) * 0.72

    spx, spy = W * 0.56, H * 0.74
    spray_d = np.sqrt(((xx - spx) / (92 * sc)) ** 2 + ((yy - spy) / (64 * sc)) ** 2)
    spray_n = fbm2(xx / 15.0, yy / 15.0, octaves=4, seed=seed + 113)
    spray_a = np.clip(np.exp(-spray_d * 1.55) * (0.48 + 1.20 * spray_n) - 0.16, 0.0, 0.94)
    img = img * (1 - spray_a[..., None]) + np.array([234, 242, 248], np.float32) * spray_a[..., None]

    # 4. Classic Crimson-and-White Striped Lighthouse + Diagonal Volumetric Searchlight Beam!
    lx, ly_base = int(W * 0.77), int(H * 0.56)
    lh_h = int(175 * sc)
    ly_top = ly_base - lh_h
    lan_y = ly_top - int(18 * sc)

    bx, by = xx - lx, yy - lan_y
    ang_b = np.arctan2(by, bx)
    dist_b = np.sqrt(bx * bx + by * by) + 1e-4
    d_ang1 = np.abs(np.arctan2(np.sin(ang_b - math.radians(-163)), np.cos(ang_b - math.radians(-163))))
    beam1 = np.exp(-(d_ang1 / 0.115) ** 2) * np.exp(-dist_b / (W * 0.62)) * (0.80 + 0.30 * wx)
    d_ang2 = np.abs(np.arctan2(np.sin(ang_b - math.radians(17)), np.cos(ang_b - math.radians(17))))
    beam2 = np.exp(-(d_ang2 / 0.10) ** 2) * np.exp(-dist_b / (W * 0.28)) * 0.45
    img += (beam1 + beam2)[..., None] * np.array([255, 224, 140], np.float32) * 0.85

    out = np.clip(img, 0, 255).astype(np.uint8)
    bw_bot, bw_top = 24 * sc, 13 * sc
    for row in range(ly_top, ly_base + 1):
        t = (row - ly_top) / max(1, lh_h)
        hw = bw_top + (bw_bot - bw_top) * t
        x1, x2 = max(0, int(lx - hw)), min(W - 1, int(lx + hw))
        stripe = int(t * 5.0) % 2 == 1
        base_c = np.array([188, 36, 42], np.float32) if stripe else np.array([234, 232, 226], np.float32)
        xs_r = np.arange(x1, x2 + 1, dtype=np.float32)
        nx = np.clip((xs_r - lx) / max(1.0, hw), -1.0, 1.0)
        nz = np.sqrt(np.maximum(0.05, 1.0 - nx * nx))
        shade = 0.34 + 0.72 * np.clip(-0.55 * nx + 0.75 * nz, 0.0, 1.0)
        out[row, x1:x2 + 1] = np.clip(base_c[None, :] * shade[:, None], 0, 255).astype(np.uint8)

    cv2.rectangle(out, (lx - int(19 * sc), ly_top - int(5 * sc)), (lx + int(19 * sc), ly_top + int(3 * sc)), (24, 26, 36), -1)
    cv2.rectangle(out, (lx - int(12 * sc), ly_top - int(26 * sc)), (lx + int(12 * sc), ly_top - int(5 * sc)), (255, 238, 165), -1)
    cv2.rectangle(out, (lx - int(12 * sc), ly_top - int(26 * sc)), (lx + int(12 * sc), ly_top - int(5 * sc)), (26, 28, 38), max(1, int(2 * sc)))
    cv2.ellipse(out, (lx, ly_top - int(26 * sc)), (int(14 * sc), int(12 * sc)), 0, 180, 360, (28, 30, 42), -1, cv2.LINE_AA)
    cv2.line(out, (lx, ly_top - int(38 * sc)), (lx, ly_top - int(48 * sc)), (28, 30, 42), max(1, int(2 * sc)), cv2.LINE_AA)
    cx1, cy1 = lx + int(22 * sc), ly_base - int(34 * sc)
    cx2, cy2 = lx + int(76 * sc), ly_base + int(6 * sc)
    cv2.rectangle(out, (cx1, cy1), (cx2, cy2), (168, 164, 158), -1)
    roof = np.array([[cx1 - int(6 * sc), cy1], [(cx1 + cx2) // 2, cy1 - int(22 * sc)], [cx2 + int(6 * sc), cy1]], np.int32)
    cv2.fillPoly(out, [roof], (46, 32, 38), cv2.LINE_AA)
    cv2.rectangle(out, (cx1 + int(14 * sc), cy1 + int(12 * sc)), (cx1 + int(28 * sc), cy1 + int(24 * sc)), (255, 205, 95), -1)

    out_f = out.astype(np.float32)
    rl = np.sqrt((xx - lx) ** 2 + (yy - lan_y) ** 2)
    out_f += (np.exp(-rl / (48 * sc)) * 0.55 + np.exp(-rl / (13 * sc)) * 0.95)[..., None] * np.array([255, 226, 130], np.float32)
    out = np.clip(out_f, 0, 255).astype(np.uint8)

    for bx_f, by_f, bs in [(0.22, 0.34, 8), (0.27, 0.30, 6.5), (0.31, 0.36, 6), (0.18, 0.39, 5.5)]:
        px, py = int(W * bx_f), int(H * by_f)
        pb = np.array([[px - int(bs * sc), py - int(1 * sc)], [px - int(bs * 0.35 * sc), py - int(5 * sc)],
                       [px, py], [px + int(bs * 0.35 * sc), py - int(5 * sc)], [px + int(bs * sc), py - int(2 * sc)]], np.int32)
        cv2.polylines(out, [pb], False, (24, 28, 40), max(1, int(1.6 * sc)), cv2.LINE_AA)

    print(f"[MathWorlds] stormy-lighthouse ({W}x{H}) in {time.time()-t0:.2f}s")
    return out


# ==============================================================================
# WORLD 5: Golden-Hour Grand Dome Palace & Canal (Ideal for 2-Layer Ink & Wash!)
# ==============================================================================
def render_grand_palace_canal(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    t0 = time.time()
    H, W = height, width
    sc = H / 540.0
    hy = int(H * 0.62)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)

    ty = np.clip(yy / max(1, hy), 0.0, 1.0)
    sky = (1 - ty)[..., None] * np.array([104, 152, 198], np.float32) + ty[..., None] * np.array([248, 214, 168], np.float32)
    cloud_n = fbm2(xx / 115.0, yy / 34.0, octaves=4, seed=seed + 15)
    c_a = np.clip((cloud_n - 0.50) * 2.2, 0.0, 0.72) * np.clip((hy - yy) / (H * 0.18), 0.0, 1.0)
    sky = sky * (1 - c_a[..., None]) + np.array([255, 242, 224], np.float32) * c_a[..., None]
    out = np.clip(sky, 0, 255).astype(np.uint8)

    cx = W // 2
    marble_lit = (244, 232, 212)
    marble_mid = (218, 198, 174)
    marble_shd = (162, 146, 142)
    ink_edge = (68, 54, 52)
    dome_gold = (222, 176, 108)

    cv2.rectangle(out, (int(W * 0.16), hy - int(22 * sc)), (int(W * 0.84), hy), marble_mid, -1)
    cv2.line(out, (int(W * 0.16), hy - int(22 * sc)), (int(W * 0.84), hy - int(22 * sc)), ink_edge, max(1, int(2 * sc)))

    cv2.rectangle(out, (cx - int(155 * sc), hy - int(128 * sc)), (cx + int(155 * sc), hy - int(22 * sc)), marble_lit, -1)
    cv2.rectangle(out, (cx + int(20 * sc), hy - int(128 * sc)), (cx + int(155 * sc), hy - int(22 * sc)), marble_mid, -1)
    cv2.rectangle(out, (cx - int(155 * sc), hy - int(128 * sc)), (cx + int(155 * sc), hy - int(22 * sc)), ink_edge, max(1, int(2 * sc)))
    cv2.rectangle(out, (cx - int(58 * sc), hy - int(152 * sc)), (cx + int(58 * sc), hy - int(22 * sc)), marble_lit, -1)
    cv2.rectangle(out, (cx - int(58 * sc), hy - int(152 * sc)), (cx + int(58 * sc), hy - int(22 * sc)), ink_edge, max(1, int(2 * sc)))
    arch_pts = []
    for k in range(25):
        ang = math.pi * k / 24.0
        ax = cx - int(36 * sc * math.cos(ang))
        ay = hy - int(74 * sc) - int(54 * sc * (math.sin(ang) ** 1.35))
        arch_pts.append([ax, ay])
    arch_pts += [[cx + int(36 * sc), hy - int(22 * sc)], [cx - int(36 * sc), hy - int(22 * sc)]]
    cv2.fillPoly(out, [np.array(arch_pts, np.int32)], (102, 86, 98), cv2.LINE_AA)
    cv2.polylines(out, [np.array(arch_pts, np.int32)], True, ink_edge, max(1, int(2 * sc)), cv2.LINE_AA)

    for side in (-1, 1):
        for col_i in (1, 2):
            ax_c = cx + side * int((64 + col_i * 38) * sc)
            for row_y in (hy - int(84 * sc), hy - int(40 * sc)):
                cv2.ellipse(out, (ax_c, row_y), (int(12 * sc), int(16 * sc)), 0, 180, 360, (118, 102, 112), -1, cv2.LINE_AA)
                cv2.rectangle(out, (ax_c - int(12 * sc), row_y), (ax_c + int(12 * sc), row_y + int(16 * sc)), (118, 102, 112), -1)
                cv2.ellipse(out, (ax_c, row_y), (int(12 * sc), int(16 * sc)), 0, 180, 360, ink_edge, max(1, int(1.5 * sc)), cv2.LINE_AA)

    d_cx, d_by = cx, hy - int(152 * sc)
    # Perfectly symmetrical Taj-style bulbous onion dome!
    dome_pts = []
    for k in range(37):
        t = k / 36.0
        ang = math.pi * t
        s_a = math.sin(ang)
        # Symmetric onion silhouette: slight inward pinch at base, wide belly at mid-low, graceful point at apex
        rx_scale = 0.86 + 0.22 * math.sin(s_a * math.pi * 0.85)
        dx_d = -int(68 * sc * math.cos(ang) * rx_scale)
        dy_d = -int(92 * sc * (s_a ** 0.78))
        dome_pts.append([d_cx + dx_d, d_by + dy_d])
    dome_poly = np.array(dome_pts, np.int32)
    cv2.fillPoly(out, [dome_poly], marble_lit, cv2.LINE_AA)
    sh_pts = [pt for pt in dome_pts if pt[0] >= d_cx + int(10 * sc)] + [[d_cx + int(18 * sc), d_by]]
    if len(sh_pts) >= 3:
        cv2.fillPoly(out, [np.array(sh_pts, np.int32)], marble_mid, cv2.LINE_AA)
    cv2.polylines(out, [dome_poly], True, ink_edge, max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.line(out, (d_cx, d_by - int(90 * sc)), (d_cx, d_by - int(124 * sc)), dome_gold, max(2, int(3 * sc)), cv2.LINE_AA)
    cv2.circle(out, (d_cx, d_by - int(106 * sc)), max(2, int(4 * sc)), dome_gold, -1, cv2.LINE_AA)

    for side in (-1, 1):
        scx = cx + side * int(106 * sc)
        cv2.ellipse(out, (scx, hy - int(134 * sc)), (int(26 * sc), int(28 * sc)), 0, 180, 360, marble_lit if side < 0 else marble_mid, -1, cv2.LINE_AA)
        cv2.ellipse(out, (scx, hy - int(134 * sc)), (int(26 * sc), int(28 * sc)), 0, 180, 360, ink_edge, max(1, int(1.8 * sc)), cv2.LINE_AA)
        cv2.line(out, (scx, hy - int(162 * sc)), (scx, hy - int(176 * sc)), dome_gold, max(1, int(2 * sc)))

        mx_t = cx + side * int(258 * sc)
        mw_b, mw_t = int(14 * sc), int(9 * sc)
        m_top = hy - int(195 * sc)
        m_poly = np.array([[mx_t - mw_b, hy - int(22 * sc)], [mx_t - mw_t, m_top], [mx_t + mw_t, m_top], [mx_t + mw_b, hy - int(22 * sc)]], np.int32)
        cv2.fillPoly(out, [m_poly], marble_lit if side < 0 else marble_mid, cv2.LINE_AA)
        cv2.polylines(out, [m_poly], True, ink_edge, max(1, int(1.6 * sc)), cv2.LINE_AA)
        for by_r in (hy - int(80 * sc), hy - int(138 * sc), m_top):
            cv2.rectangle(out, (mx_t - int(14 * sc), by_r - int(3 * sc)), (mx_t + int(14 * sc), by_r + int(3 * sc)), marble_shd, -1)
        cv2.ellipse(out, (mx_t, m_top - int(10 * sc)), (int(11 * sc), int(12 * sc)), 0, 180, 360, marble_lit, -1, cv2.LINE_AA)
        cv2.ellipse(out, (mx_t, m_top - int(10 * sc)), (int(11 * sc), int(12 * sc)), 0, 180, 360, ink_edge, max(1, int(1.5 * sc)), cv2.LINE_AA)

    # Organic fBm cypress foliage & sunlit foliage highlights (no flat geometric ovals!)
    cn_f = fbm2(xx / 10.0, yy / 10.0, octaves=4, seed=seed + 188)
    out_f = out.astype(np.float32)
    for tx_f, th_f, col_t in [
        (0.05, 0.36, (30, 62, 46)), (0.10, 0.30, (44, 80, 54)), (0.15, 0.24, (36, 68, 50)),
        (0.85, 0.24, (34, 66, 48)), (0.90, 0.31, (42, 76, 52)), (0.95, 0.37, (28, 58, 44)),
    ]:
        tx0, th0 = W * tx_f, H * th_f
        ry = (hy - yy) / max(1.0, th0)
        iny = (ry >= 0.0) & (ry <= 1.0)
        ry_c = np.clip(ry, 0.0, 1.0)
        hw = 22.0 * sc * (np.maximum(0.0, np.sin(ry_c * math.pi)) ** 0.72) * (0.72 + 0.55 * cn_f)
        in_c = iny & (np.abs(xx - tx0) < hw)
        lit_side = (xx < tx0) & in_c
        tc = np.array(col_t, np.float32) * (0.72 + 0.52 * cn_f[..., None])
        tc = np.where(lit_side[..., None], tc + np.array([24, 34, 16], np.float32), tc)
        out_f = np.where(in_c[..., None], tc, out_f)
    out = np.clip(out_f, 0, 255).astype(np.uint8)

    refl_src = cv2.flip(out[:hy], 0)
    rh = H - hy
    refl_crop = refl_src[:rh].astype(np.float32)
    ry_g, rx_g = np.mgrid[0:rh, 0:W].astype(np.float32)
    rip = (fbm2(rx_g / 28.0, ry_g / 6.0, octaves=3, seed=seed + 205) - 0.5) * (6.5 + 14.0 * (ry_g / rh))
    map_x = np.clip(rx_g + rip, 0, W - 1).astype(np.float32)
    map_y = np.clip(ry_g + rip * 0.25, 0, rh - 1).astype(np.float32)
    water = cv2.remap(refl_crop, map_x, map_y, cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)
    water = water * 0.78 + np.array([34, 72, 92], np.float32) * 0.22
    out[hy:] = np.clip(water, 0, 255).astype(np.uint8)

    wl = np.array([[0, hy], [int(W * 0.28), hy], [int(W * 0.14), H], [0, H]], np.int32)
    wr = np.array([[W, hy], [int(W * 0.72), hy], [int(W * 0.86), H], [W, H]], np.int32)
    cv2.fillPoly(out, [wl], (196, 174, 152), cv2.LINE_AA)
    cv2.fillPoly(out, [wr], (178, 156, 138), cv2.LINE_AA)
    cv2.polylines(out, [wl], True, ink_edge, max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.polylines(out, [wr], True, ink_edge, max(1, int(2 * sc)), cv2.LINE_AA)
    cv2.line(out, (int(W * 0.28), hy), (int(W * 0.14), H), (78, 108, 72), max(2, int(4 * sc)), cv2.LINE_AA)
    cv2.line(out, (int(W * 0.72), hy), (int(W * 0.86), H), (64, 92, 62), max(2, int(4 * sc)), cv2.LINE_AA)

    print(f"[MathWorlds] grand-palace-canal ({W}x{H}) in {time.time()-t0:.2f}s")
    return out


# ==============================================================================
# WORLD 6: Floating Sky Citadel at Golden Hour (Native 4-Layer Semantic Vision!)
# ==============================================================================
def _render_floating_rock_mass(H: int, W: int, cx: float, top_y: float,
                               half_w: float, depth_h: float, sc: float, seed: int,
                               asym: float = 0.18, sun_dir_x: float = -0.80,
                               haze_rgb=None, haze_amt: float = 0.0):
    """Fast ROI-cropped organic 3D craggy floating basalt island with asymmetric spires, strata & bounce light."""
    pad = int(max(32, 40 * sc))
    x0 = max(0, int(cx - half_w * 1.35) - pad)
    x1 = min(W, int(cx + half_w * 1.35) + pad)
    y0 = max(0, int(top_y - 28 * sc) - pad)
    y1 = min(H, int(top_y + depth_h * 1.28) + pad)

    full_rgb = np.zeros((H, W, 3), dtype=np.float32)
    full_mask = np.zeros((H, W), dtype=bool)
    top_edge_full = np.full((W,), top_y, dtype=np.float32)
    if x1 <= x0 or y1 <= y0:
        return full_rgb, full_mask, top_edge_full

    yy_l, xx_l = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx = (xx_l - cx) / max(1.0, half_w)

    # Organic uneven mesa top + deeply asymmetric craggy rock silhouette (never a V-cone!)
    xs_1d = np.arange(x0, x1, dtype=np.float32)
    n_top_1d = fbm2(xs_1d[None, :] / (36.0 * sc) + 1.3, np.full((1, x1 - x0), seed * 0.17, np.float32), octaves=4, seed=seed + 1)[0]
    n_spire_1d = fbm2(xs_1d[None, :] / (22.0 * sc) + 4.7, np.full((1, x1 - x0), seed * 0.31, np.float32), octaves=4, seed=seed + 19)[0]
    dx_1d = (xs_1d - cx) / max(1.0, half_w)
    top_1d = top_y + (n_top_1d - 0.48) * 14.0 * sc + 12.0 * sc * (dx_1d * dx_1d)
    top_edge_full[x0:x1] = top_1d
    top_edge = top_1d[None, :]

    n_side = fbm2(xx_l / (28.0 * sc) + 2.1, yy_l / (26.0 * sc) + 0.8, octaves=5, seed=seed + 7, ridged=True)
    n_strata = fbm2(xx_l / (46.0 * sc), yy_l / (10.5 * sc), octaves=4, seed=seed + 13)

    # Asymmetric multi-root keel: shift deepest spire off-center + add secondary hanging rock tooth
    t_down = np.clip((yy_l - top_edge) / max(1.0, depth_h), 0.0, 1.5)
    shifted_dx = dx - asym * t_down
    max_half = np.clip(1.0 - (t_down ** 0.78) * 0.90, 0.0, 1.0) * (0.78 + 0.44 * n_side)
    # Multi-pronged rocky underside profile (main spire + secondary crag + jagged ribs)
    main_keel = np.exp(-((dx_1d - asym * 0.65) / 0.52) ** 2)
    sub_keel = 0.62 * np.exp(-((dx_1d + asym * 1.45 + 0.35) / 0.28) ** 2)
    rim_shelf = 0.30 * np.clip(1.0 - np.abs(dx_1d) ** 1.6, 0.0, 1.0)
    bot_1d = top_1d + depth_h * (
        rim_shelf + 0.78 * np.maximum(main_keel, sub_keel) + 0.26 * (n_spire_1d - 0.42) * np.clip(1.0 - np.abs(dx_1d) * 0.75, 0.0, 1.0)
    )
    in_rock = (yy_l >= top_edge) & (yy_l <= bot_1d[None, :]) & (np.abs(shifted_dx) <= max_half + 0.05)
    # Keep only solid main rock mass (closes any Swiss-cheese noise pinholes and removes tiny floating specks!)
    rk_u8 = cv2.morphologyEx(in_rock.astype(np.uint8) * 255, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    num_cc, labels_cc, stats_cc, _ = cv2.connectedComponentsWithStats(rk_u8)
    if num_cc > 1:
        main_cc = 1 + int(np.argmax(stats_cc[1:, cv2.CC_STAT_AREA]))
        in_rock = (labels_cc == main_cc)
    # Fill any remaining interior holes via flood-fill from exterior
    inv_rk = (~in_rock).astype(np.uint8)
    h_l, w_l = inv_rk.shape
    ff_m = np.zeros((h_l + 2, w_l + 2), np.uint8)
    cv2.floodFill(inv_rk, ff_m, (0, 0), 2)
    in_rock = (inv_rk != 2)

    rad_x = np.clip(shifted_dx / np.maximum(0.18, max_half), -1.0, 1.0)
    relief = (
        0.54 * np.sqrt(np.maximum(0.02, 1.0 - rad_x * rad_x))
        + 0.40 * n_side
        + 0.18 * n_strata
        - 0.22 * np.clip(t_down, 0.0, 1.0)
    )
    gy, gx = np.gradient(relief)
    nx = -gx * 15.0 * sc + rad_x * 0.70
    ny = -gy * 13.0 * sc - 0.18 + 0.46 * np.clip(t_down, 0.0, 1.0)
    nz = np.full_like(nx, 0.74)
    nl = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-6
    nx /= nl; ny /= nl; nz /= nl

    sx, sy, sz = sun_dir_x, -0.22, 0.56
    sn = math.sqrt(sx * sx + sy * sy + sz * sz)
    sx /= sn; sy /= sn; sz /= sn
    ndotl = np.clip(nx * sx + ny * sy + nz * sz, 0.0, 1.0)
    ao = np.clip(0.46 + 0.66 * n_side - 0.24 * t_down, 0.20, 1.0)
    bounce = np.clip(ny * 0.78 + 0.22, 0.0, 1.0) * np.clip(t_down * 1.15, 0.0, 1.0)

    # Rich cool-slate & warm-ochre stratified cliff stone (harmonious with golden-hour sky!)
    base_alb = (
        np.array([0.21, 0.20, 0.28], np.float32) * (0.68 + 0.56 * n_strata[..., None])
        + np.array([0.11, 0.08, 0.06], np.float32) * (n_side[..., None] ** 1.4)
    )
    lit = base_alb * (
        ndotl[..., None] * np.array([2.25, 1.28, 0.68], np.float32) * ao[..., None]
        + (0.34 + 0.50 * np.clip(-ny, 0.0, 1.0))[..., None] * np.array([0.38, 0.44, 0.78], np.float32) * ao[..., None]
        + bounce[..., None] * np.array([0.96, 0.54, 0.36], np.float32) * 0.68
    )
    rim = np.exp(-((rad_x + 0.86) / 0.20) ** 2) * np.clip(1.0 - t_down * 0.72, 0.18, 1.0)
    lit += rim[..., None] * np.array([0.82, 0.46, 0.18], np.float32) * 0.42

    rgb = np.clip(lit * 255.0, 0.0, 255.0)
    if haze_rgb is not None and haze_amt > 0.0:
        rgb = rgb * (1.0 - haze_amt) + np.array(haze_rgb, np.float32) * haze_amt
    full_rgb[y0:y1, x0:x1] = rgb
    full_mask[y0:y1, x0:x1] = in_rock
    return full_rgb, full_mask, top_edge_full


def render_sky_citadel_layers(width: int = 960, height: int = 540, seed: int = 42) -> dict:
    """
    Pure-Math 3D 'Floating Sky Citadel at Golden Hour' with native 4-layer semantic decomposition:
      - L1_SkyAtmosphere: Rayleigh/Mie sunset sky, crepuscular god rays, blazing sun, Makoto Shinkai cumulus towers & billowing cloud sea
      - L2_MidgroundArchipelago: Distant hazy floating basalt islets with ruined arches, cascades & drifting cloud veil
      - L3_HeroCitadel: Colossal 3D floating basalt island, curved viaduct bridge, organic hanging terraces, twin waterfalls & stepped Byzantine-ivory/turquoise Sky Citadel
      - L4_LightingParticles: Crisp golden rim-light, recessed warm windows, waterfall mist plumes, silhouetted wind-sail skyship & soaring birds
    """
    t0 = time.time()
    H, W = height, width
    sc = H / 540.0
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    aspect = W / H
    horizon_y = H * 0.62
    U = (xx / max(1.0, W - 1.0) - 0.5) * aspect
    V = (horizon_y - yy) / H

    sun_u, sun_v = -0.52, 0.095

    # ==========================================================================
    # LAYER 1: Clean Full-Bleed Golden-Hour Sky, Volumetric Cumulus & Cloud Sea
    # ==========================================================================
    t_alt = np.clip((horizon_y - yy) / max(1.0, horizon_y), 0.0, 1.0)
    c_zen = np.array([14, 28, 66], np.float32)
    c_mid = np.array([54, 66, 126], np.float32)
    c_ros = np.array([196, 98, 112], np.float32)
    c_hor = np.array([255, 184, 102], np.float32)

    w1 = np.clip(t_alt / 0.24, 0.0, 1.0)
    w2 = np.clip((t_alt - 0.24) / 0.34, 0.0, 1.0)
    w3 = np.clip((t_alt - 0.58) / 0.42, 0.0, 1.0)
    sky = (1 - w1)[..., None] * c_hor + w1[..., None] * c_ros
    sky = (1 - w2)[..., None] * sky + w2[..., None] * c_mid
    sky = (1 - w3)[..., None] * sky + w3[..., None] * c_zen

    t_low = np.clip((yy - horizon_y) / max(1.0, H - horizon_y), 0.0, 1.0)
    low_sky = (1 - t_low)[..., None] * np.array([250, 178, 112], np.float32) + t_low[..., None] * np.array([46, 42, 82], np.float32)
    sky = np.where((yy > horizon_y)[..., None], low_sky, sky)

    # Mie atmospheric glow & god rays (faded cleanly outside sun disc — zero center artifacts!)
    dist_s = np.sqrt((U - sun_u) ** 2 + (V - sun_v) ** 2)
    sky += np.exp(-dist_s * 2.0)[..., None] * np.array([112, 60, 22], np.float32)
    sky += np.exp(-dist_s * 7.5)[..., None] * np.array([142, 98, 40], np.float32)
    ang_s = np.arctan2(V - sun_v, U - sun_u)
    ray_fade = np.clip((dist_s - 0.045) / 0.08, 0.0, 1.0) * np.exp(-dist_s * 1.35)
    god_ray = ((0.5 + 0.5 * np.sin(ang_s * 11.0 + 0.4)) ** 4) * (0.55 + 0.45 * np.cos(ang_s * 5.0 - 0.6))
    sky += (god_ray * ray_fade * 0.22 * np.clip((horizon_y + 35 * sc - yy) / (70 * sc), 0.0, 1.0))[..., None] * np.array([255, 212, 136], np.float32)
    # Pure blazing sun disc composited AFTER god rays!
    sun_disc = np.clip(1.0 - (dist_s - 0.032) / 0.016, 0.0, 1.0)
    sky = sky * (1 - sun_disc[..., None]) + sun_disc[..., None] * np.array([255, 250, 232], np.float32)

    # Cauliflower-billowing Shinkai cumulus towers (proper directional sun-march, zero donut holes!)
    cx_g, cy_g = U * 2.5 + 1.1, np.maximum(V, -0.02) * 3.8 + 0.4
    wx = fbm2(cx_g * 1.15, cy_g * 1.15, octaves=3, seed=seed + 10) * 0.52
    wy = fbm2(cx_g * 1.15 + 3.7, cy_g * 1.15 + 1.9, octaves=3, seed=seed + 20) * 0.52
    cn = fbm2(cx_g + wx, cy_g + wy, octaves=5, seed=seed + 30)
    cn_hi = fbm2(cx_g * 2.2 + wx, cy_g * 2.2 + wy, octaves=4, seed=seed + 35)
    # Layered cumulus shelf envelopes (soft organic ridges, never saturating flat blobs)
    c_env = (
        0.92 * np.exp(-((U + 0.68) / 0.36) ** 2 - ((V - 0.22) / 0.19) ** 2)
        + 0.88 * np.exp(-((U - 0.66) / 0.38) ** 2 - ((V - 0.24) / 0.22) ** 2)
        + 0.68 * np.exp(-((U - 0.44) / 0.28) ** 2 - ((V - 0.38) / 0.16) ** 2)
        + 0.55 * np.exp(-((U + 0.18) / 0.36) ** 2 - ((V - 0.44) / 0.13) ** 2)
    )
    c_raw = (0.72 * cn + 0.28 * cn_hi) * np.clip(c_env, 0.0, 1.15)
    c_dens = np.clip((c_raw - 0.20) * 3.0, 0.0, 1.0) * np.clip((horizon_y + 10 * sc - yy) / (40 * sc), 0.0, 1.0)
    # March slightly toward the sun + slightly up to compute true cauliflower billow illumination!
    du_s, dv_s = sun_u - U, sun_v - V
    dl_s = np.sqrt(du_s * du_s + dv_s * dv_s) + 1e-4
    su_s, sv_s = du_s / dl_s * 0.045, dv_s / dl_s * 0.045
    cn_s = fbm2((U + su_s) * 2.5 + 1.1 + wx, np.maximum(V + sv_s, -0.02) * 3.8 + 0.4 + wy, octaves=4, seed=seed + 30)
    c_lit = np.clip(0.56 + (cn - cn_s) * 2.8 + (cn_hi - 0.48) * 0.85 + np.exp(-dist_s * 1.8) * 0.35 + (V - 0.16) * 0.55, 0.0, 1.0)
    c_rim = np.exp(-dist_s * 2.2) * np.clip(1.0 - c_dens * 0.55, 0.0, 1.0)
    cc_sh = np.array([72, 64, 108], np.float32)
    cc_md = np.array([218, 138, 134], np.float32)
    cc_lt = np.array([255, 234, 194], np.float32)
    wc = np.clip(c_lit * 1.45, 0.0, 1.0)
    wh = np.clip((c_lit - 0.48) / 0.52, 0.0, 1.0)
    c_col = (1 - wc)[..., None] * cc_sh + wc[..., None] * cc_md
    c_col = (1 - wh)[..., None] * c_col + wh[..., None] * cc_lt + c_rim[..., None] * np.array([92, 54, 24], np.float32)
    ca = np.clip(c_dens * 0.88, 0.0, 0.92)
    sky = sky * (1 - ca[..., None]) + c_col * ca[..., None]

    # Vast billowing perspective Sea of Clouds filling the lower third (crisp sculpted cloud tops!)
    sea_top = horizon_y + 12 * sc
    vl_c = np.maximum(0.022, (yy - (horizon_y - 14 * sc)) / max(1.0, H - horizon_y))
    cz_p = 0.40 / vl_c
    cx_p = ((xx - W * 0.5) / W) * cz_p * 2.1
    billow = fbm2(cx_p * 1.25, cz_p * 1.55, octaves=5, seed=seed + 55)
    billow_hi = fbm2(cx_p * 2.6 + 1.3, cz_p * 3.1 + 2.1, octaves=4, seed=seed + 65)
    billow_sun = fbm2(cx_p * 1.25 - 0.12, cz_p * 1.55 + 0.05, octaves=4, seed=seed + 55)
    b_val = 0.72 * billow + 0.28 * billow_hi
    b_lit = np.clip(0.48 + (billow - billow_sun) * 4.4 + (billow_hi - 0.48) * 0.9 + np.exp(-np.abs(U - sun_u) * 1.7) * 0.46 - t_low * 0.42, 0.0, 1.0)
    sea_edge = sea_top - 36 * sc * (b_val - 0.44) * np.clip(1.0 - t_low * 0.45, 0.3, 1.0)
    in_sea = np.clip((yy - sea_edge) / (20.0 * sc), 0.0, 1.0)
    sc_sh = np.array([58, 52, 96], np.float32)
    sc_md = np.array([204, 128, 132], np.float32)
    sc_hi = np.array([255, 228, 178], np.float32)
    sw1 = np.clip(b_lit * 1.5, 0.0, 1.0)
    sw2 = np.clip((b_lit - 0.46) / 0.54, 0.0, 1.0)
    sea_col = (1 - sw1)[..., None] * sc_sh + sw1[..., None] * sc_md
    sea_col = (1 - sw2)[..., None] * sea_col + sw2[..., None] * sc_hi
    L1_rgb = np.clip(sky * (1 - in_sea[..., None]) + sea_col * in_sea[..., None], 0, 255).astype(np.uint8)

    # ==========================================================================
    # LAYER 2: Midground Floating Archipelago, Ruined Arches & Distant Cascades
    # ==========================================================================
    L2_canvas = L1_rgb.astype(np.float32).copy()
    L2_mask = np.zeros((H, W), dtype=np.float32)

    distant_islets = [
        # (cx_frac, top_y_frac, hw_px, dh_px, asym, haze_amt, haze_col, has_wf, has_arch, seed_off)
        (0.10, 0.52, 58 * sc, 94 * sc, -0.22, 0.44, (206, 142, 134), True,  True,  201),
        (0.26, 0.62, 42 * sc, 58 * sc,  0.18, 0.56, (232, 166, 132), False, False, 221),
        (0.89, 0.49, 64 * sc, 108 * sc, 0.24, 0.40, (148, 118, 148), True,  True,  241),
        (0.95, 0.65, 42 * sc, 60 * sc, -0.15, 0.52, (164, 124, 144), False, False, 261),
    ]
    for cxf, tyf, hw, dh, asym, hz, hz_c, has_wf, has_arch, s_off in distant_islets:
        icx, ity = W * cxf, H * tyf
        r_rgb, r_mask, r_top = _render_floating_rock_mass(H, W, icx, ity, hw, dh, sc, seed + s_off, asym=asym, haze_rgb=hz_c, haze_amt=hz)
        # Organic hazy cypress/moss ridge on distant islet
        r_top_2d = r_top[None, :]
        moss_n = fbm2(xx / (11 * sc), yy / (9 * sc), octaves=3, seed=seed + s_off + 5)
        moss_m = (yy >= r_top_2d - 9 * sc * moss_n) & (yy <= r_top_2d + 8 * sc) & (np.abs(xx - icx) < hw * 0.88) & (moss_n > 0.34)
        moss_col = np.array([56, 86, 68], np.float32) * (1 - hz) + np.array(hz_c, np.float32) * hz
        L2_canvas = np.where(r_mask[..., None], r_rgb, L2_canvas)
        L2_canvas = np.where(moss_m[..., None], moss_col, L2_canvas)
        L2_mask = np.maximum(L2_mask, r_mask.astype(np.float32))
        L2_mask = np.maximum(L2_mask, moss_m.astype(np.float32))

        if has_arch:
            # Poetic distant ruined temple dome + broken spire & silhouetted cypresses (no flat table shapes!)
            acol = tuple(int(v) for v in (np.array([138, 118, 134], np.float32) * (1 - hz * 0.55) + np.array(hz_c, np.float32) * (hz * 0.55)))
            acol_hi = tuple(int(v) for v in (np.array([218, 174, 152], np.float32) * (1 - hz * 0.45) + np.array(hz_c, np.float32) * (hz * 0.45)))
            rx_c, ry_b = int(icx - 4 * sc), int(ity + 2 * sc)
            # Slender domed shrine pavilion
            cv2.rectangle(L2_canvas, (rx_c - int(10 * sc), ry_b - int(18 * sc)), (rx_c + int(10 * sc), ry_b), acol, -1)
            cv2.rectangle(L2_canvas, (rx_c - int(10 * sc), ry_b - int(18 * sc)), (rx_c - int(2 * sc), ry_b), acol_hi, -1)
            cv2.ellipse(L2_canvas, (rx_c, ry_b - int(18 * sc)), (int(11 * sc), int(12 * sc)), 0, 180, 360, acol, -1, cv2.LINE_AA)
            cv2.ellipse(L2_canvas, (rx_c - int(2 * sc), ry_b - int(18 * sc)), (int(7 * sc), int(10 * sc)), 0, 180, 270, acol_hi, -1, cv2.LINE_AA)
            cv2.line(L2_canvas, (rx_c, ry_b - int(30 * sc)), (rx_c, ry_b - int(38 * sc)), acol_hi, max(1, int(1.5 * sc)), cv2.LINE_AA)
            cv2.rectangle(L2_mask, (rx_c - int(12 * sc), ry_b - int(38 * sc)), (rx_c + int(12 * sc), ry_b), 1.0, -1)
            # Asymmetric flanking watch-pillar + wispy cypress silhouettes
            px_p = int(icx + 15 * sc)
            cv2.rectangle(L2_canvas, (px_p - int(4 * sc), ry_b - int(24 * sc)), (px_p + int(4 * sc), ry_b), acol, -1)
            cv2.rectangle(L2_mask, (px_p - int(5 * sc), ry_b - int(25 * sc)), (px_p + int(5 * sc), ry_b), 1.0, -1)

        if has_wf:
            wfx = icx + (14 * sc if cxf < 0.5 else -16 * sc)
            w_rib = np.exp(-((xx - wfx) / (3.0 * sc)) ** 2) * (yy >= ity + 6 * sc) * (yy <= H * 0.79)
            w_fade = np.clip(1.0 - (yy - ity) / (H * 0.30), 0.0, 1.0)
            w_a = np.clip(w_rib * w_fade * 0.75, 0.0, 0.80)
            w_col = np.array([236, 228, 224], np.float32) * (1 - hz * 0.25) + np.array(hz_c, np.float32) * (hz * 0.25)
            L2_canvas = L2_canvas * (1 - w_a[..., None]) + w_col * w_a[..., None]
            L2_mask = np.maximum(L2_mask, (w_a > 0.14).astype(np.float32))

    # Drifting atmospheric cloud-mist veil wrapping around lower islands
    mist_n = fbm2(xx / (86 * sc), yy / (22 * sc), octaves=4, seed=seed + 299)
    mist_band = np.exp(-((yy - H * 0.77) / (40 * sc)) ** 2) * np.clip((mist_n - 0.36) * 2.2, 0.0, 1.0) * 0.45
    mist_col = np.array([250, 210, 178], np.float32) * np.clip(1.08 - xx / W * 0.42, 0.58, 1.0)[..., None] + np.array([76, 62, 110], np.float32) * np.clip(xx / W * 0.42, 0.0, 0.42)[..., None]
    L2_canvas = L2_canvas * (1 - mist_band[..., None]) + mist_col * mist_band[..., None]
    L2_mask = np.maximum(L2_mask, np.clip(mist_band * 1.6, 0.0, 1.0))
    L2_rgb = np.clip(L2_canvas, 0, 255).astype(np.uint8)

    # ==========================================================================
    # LAYER 3: HERO FLOATING SKY CITADEL (Isolated Palette — Zero Bleed!)
    # ==========================================================================
    L3_canvas = L2_rgb.astype(np.float32).copy()
    L3_mask = np.zeros((H, W), dtype=np.float32)

    hcx, hty = W * 0.585, H * 0.52
    hero_rock, hero_rmask, hero_rtop = _render_floating_rock_mass(
        H, W, hcx, hty, half_w=186 * sc, depth_h=214 * sc, sc=sc, seed=seed + 401, asym=0.14
    )
    L3_canvas = np.where(hero_rmask[..., None], hero_rock, L3_canvas)
    L3_mask = np.maximum(L3_mask, hero_rmask.astype(np.float32))

    sat_cx, sat_ty = W * 0.365, H * 0.605
    sat_rock, sat_rmask, sat_rtop = _render_floating_rock_mass(
        H, W, sat_cx, sat_ty, half_w=54 * sc, depth_h=92 * sc, sc=sc, seed=seed + 433, asym=-0.20
    )
    L3_canvas = np.where(sat_rmask[..., None], sat_rock, L3_canvas)
    L3_mask = np.maximum(L3_mask, sat_rmask.astype(np.float32))

    # 3B. Rich Textured Limestone-Ivory & Copper-Turquoise Byzantine Sky Citadel!
    arch_buf = np.clip(L3_canvas, 0, 255).astype(np.uint8)
    arch_m = np.zeros((H, W), dtype=np.uint8)
    stone_tex = fbm2(xx / (12.0 * sc), yy / (9.0 * sc), octaves=3, seed=seed + 477)

    stone_lit = np.array([248, 224, 186], np.float32)
    stone_mid = np.array([204, 174, 148], np.float32)
    stone_shd = np.array([108, 96, 128], np.float32)
    stone_dp  = (56, 48, 74)
    roof_lit  = (208, 104, 68)
    roof_shd  = (118, 56, 56)
    dome_lit  = np.array([122, 220, 206], np.float32)
    dome_mid  = np.array([46, 146, 144], np.float32)
    dome_shd  = np.array([24, 74, 92], np.float32)
    gold_trim = (248, 206, 112)
    edge_ink  = (54, 42, 60)

    def fill_shaded_stone_rect(x1, y1, x2, y2, split_ratio=0.46):
        x1, y1, x2, y2 = max(0, int(x1)), max(0, int(y1)), min(W, int(x2)), min(H, int(y2))
        if x2 <= x1 or y2 <= y1:
            return
        xm = int(x1 + (x2 - x1) * split_ratio)
        w_loc, h_loc = x2 - x1, y2 - y1
        # Vertical warm-to-cool ambient gradient + subtle masonry texture!
        ty_r = np.linspace(0.0, 1.0, h_loc, dtype=np.float32)[:, None]
        tx_r = np.linspace(0.0, 1.0, w_loc, dtype=np.float32)[None, :]
        tex = stone_tex[y1:y2, x1:x2]
        # Smooth sunlit-left -> mid-corner -> cool-shadowed-right cylindrical masonry feel!
        split_t = np.clip((tx_r - (split_ratio - 0.08)) / 0.16, 0.0, 1.0)
        left_c = stone_lit * (1.02 - 0.14 * ty_r[..., None]) * (0.92 + 0.14 * tex[..., None])
        right_c = stone_shd * (1.06 - 0.18 * ty_r[..., None]) * (0.90 + 0.18 * tex[..., None])
        col = left_c * (1 - split_t[..., None]) + right_c * split_t[..., None]
        # Subtle warm bounce light along lower third
        col += (ty_r ** 2 * 0.10)[..., None] * np.array([245, 175, 110], np.float32)
        arch_buf[y1:y2, x1:x2] = np.clip(col, 0, 255).astype(np.uint8)
        arch_m[y1:y2, x1:x2] = 255

    def draw_3d_tower(cx_t, bot_y, w_tot, h_tot, split_ratio=0.46, roof_type="cone", has_arches=True):
        x1, x2 = int(cx_t - w_tot * 0.5), int(cx_t + w_tot * 0.5)
        xm = int(x1 + w_tot * split_ratio)
        y1, y2 = int(bot_y - h_tot), int(bot_y)
        fill_shaded_stone_rect(x1, y1, x2, y2, split_ratio=split_ratio)
        # Stepped cornice & sculpted horizontal masonry bands
        fill_shaded_stone_rect(x1 - int(3 * sc), y1, x2 + int(3 * sc), y1 + int(5 * sc), split_ratio=split_ratio)
        cv2.line(arch_buf, (x1 - int(3 * sc), y1 + int(5 * sc)), (x2 + int(3 * sc), y1 + int(5 * sc)), edge_ink, max(1, int(1.2 * sc)))
        mid_b = int(y1 + h_tot * 0.48)
        cv2.line(arch_buf, (x1, mid_b), (x2, mid_b), (145, 128, 134), max(1, int(1.2 * sc)))
        # Crisp sunlit left arris & shadowed right edge
        cv2.line(arch_buf, (x1, y1), (x1, y2), (255, 240, 210), max(1, int(1.6 * sc)))
        cv2.line(arch_buf, (x2, y1), (x2, y2), edge_ink, max(1, int(1.2 * sc)))

        if has_arches and w_tot >= 20 * sc:
            n_ar = max(1, int(w_tot // (18 * sc)))
            for row_f in (0.24, 0.62):
                for ai in range(n_ar):
                    ax = int(x1 + (ai + 0.5) * (w_tot / n_ar))
                    ay = int(y1 + h_tot * row_f)
                    arw = max(2, int(3.2 * sc))
                    arh = max(4, int(8.5 * sc))
                    cv2.ellipse(arch_buf, (ax, ay), (arw, arw), 0, 180, 360, stone_dp, -1, cv2.LINE_AA)
                    cv2.rectangle(arch_buf, (ax - arw, ay), (ax + arw, ay + arh), stone_dp, -1)

        if roof_type == "cone":
            rh = int(w_tot * 0.78 + 14 * sc)
            left_tri = np.array([[x1 - int(4 * sc), y1], [int(cx_t), y1 - rh], [xm, y1]], np.int32)
            right_tri = np.array([[xm, y1], [int(cx_t), y1 - rh], [x2 + int(4 * sc), y1]], np.int32)
            cv2.fillPoly(arch_buf, [left_tri], roof_lit, cv2.LINE_AA)
            cv2.fillPoly(arch_buf, [right_tri], roof_shd, cv2.LINE_AA)
            cv2.fillPoly(arch_m, [np.array([[x1 - int(4 * sc), y1], [int(cx_t), y1 - rh], [x2 + int(4 * sc), y1]], np.int32)], 255, cv2.LINE_AA)
            cv2.line(arch_buf, (int(cx_t), y1 - rh), (int(cx_t), y1 - rh - int(12 * sc)), gold_trim, max(1, int(1.8 * sc)), cv2.LINE_AA)
        elif roof_type == "dome":
            # Drum collar under the grand turquoise dome
            drum_h = int(16 * sc)
            fill_shaded_stone_rect(x1 + int(5 * sc), y1 - drum_h, x2 - int(5 * sc), y1, split_ratio=split_ratio)
            y_d = y1 - drum_h
            drx, dry = int(w_tot * 0.50), int(w_tot * 0.64)
            dome_pts = []
            for k in range(37):
                ang = math.pi * k / 36.0
                s_a = math.sin(ang)
                rxs = 0.88 + 0.18 * math.sin(s_a * math.pi * 0.85)
                dome_pts.append([int(cx_t - drx * math.cos(ang) * rxs), int(y_d - dry * (s_a ** 0.78))])
            dp = np.array(dome_pts, np.int32)
            d_mask_loc = np.zeros((H, W), dtype=np.uint8)
            cv2.fillPoly(d_mask_loc, [dp], 255, cv2.LINE_AA)
            cv2.fillPoly(arch_m, [dp], 255, cv2.LINE_AA)
            ys_d, xs_d = np.where(d_mask_loc > 0)
            if len(xs_d) > 0:
                nx_d = np.clip((xs_d - cx_t) / max(1.0, drx), -1.0, 1.0)
                ny_d = np.clip((ys_d - y_d) / max(1.0, dry), -1.0, 0.0)
                nz_d = np.sqrt(np.maximum(0.05, 1.0 - nx_d * nx_d))
                dlit = np.clip(-0.70 * nx_d - 0.32 * ny_d + 0.62 * nz_d, 0.0, 1.0)
                rib = 0.5 + 0.5 * np.cos(nx_d * math.pi * 6.0)
                t_lo = np.clip(dlit / 0.46, 0.0, 1.0)
                t_hi = np.clip((dlit - 0.46) / 0.54, 0.0, 1.0)
                dc = (1 - t_lo)[:, None] * dome_shd + t_lo[:, None] * dome_mid
                dc = (1 - t_hi)[:, None] * dc + t_hi[:, None] * dome_lit
                dc += (rib ** 8 * dlit * 0.42)[:, None] * np.array([255, 222, 128], np.float32)
                arch_buf[ys_d, xs_d] = np.clip(dc, 0, 255).astype(np.uint8)
            cv2.polylines(arch_buf, [dp], True, edge_ink, max(1, int(1.4 * sc)), cv2.LINE_AA)
            # Slender ornate golden spire finial (crisp needle + small orb, never a candle blob!)
            sp_top = y_d - dry - int(34 * sc)
            cv2.line(arch_buf, (int(cx_t), y_d - dry + int(2 * sc)), (int(cx_t), sp_top), gold_trim, max(1, int(2.2 * sc)), cv2.LINE_AA)
            cv2.circle(arch_buf, (int(cx_t), y_d - dry - int(11 * sc)), max(2, int(3.8 * sc)), gold_trim, -1, cv2.LINE_AA)
            cv2.line(arch_m, (int(cx_t), y_d - dry + int(2 * sc)), (int(cx_t), sp_top), 255, max(3, int(4 * sc)))

    # Sweeping Grand Multi-Arch Sky-Viaduct cleanly bridging Satellite Crag to Main Citadel!
    b_x1, b_y1 = int(sat_cx + 12 * sc), int(sat_ty - 14 * sc)
    b_x2, b_y2 = int(hcx - 128 * sc), int(hty - 18 * sc)
    # Build arched bridge deck + tall piers cleanly visible against the warm glowing sky
    deck_poly = np.array([
        [b_x1, b_y1 - int(7 * sc)], [b_x2, b_y2 - int(9 * sc)],
        [b_x2, b_y2 + int(28 * sc)], [b_x1, b_y1 + int(24 * sc)],
    ], np.int32)
    cv2.fillPoly(arch_buf, [deck_poly], tuple(int(v) for v in stone_mid), cv2.LINE_AA)
    cv2.fillPoly(arch_m, [deck_poly], 255, cv2.LINE_AA)
    cv2.line(arch_buf, (b_x1, b_y1 - int(7 * sc)), (b_x2, b_y2 - int(9 * sc)), tuple(int(v) for v in stone_lit), max(2, int(3 * sc)), cv2.LINE_AA)
    for ki in range(3):
        frac = (ki + 0.5) / 3.0
        ax_b = int(b_x1 + (b_x2 - b_x1) * frac)
        ay_b = int(b_y1 + (b_y2 - b_y1) * frac + 22 * sc)
        arx_b, ary_b = int(11 * sc), int(21 * sc)
        # Carve open sky right through each viaduct arch!
        arch_cut = np.zeros((H, W), dtype=np.uint8)
        cv2.ellipse(arch_cut, (ax_b, ay_b), (arx_b, ary_b), 0, 180, 360, 255, -1, cv2.LINE_AA)
        arch_buf[arch_cut > 0] = L2_rgb[arch_cut > 0]
        arch_m[arch_cut > 0] = 0

    # Gatehouse spire on satellite crag
    draw_3d_tower(sat_cx - 6 * sc, sat_ty + 3 * sc, w_tot=26 * sc, h_tot=52 * sc, roof_type="cone", has_arches=True)

    # Grand Lower Rampart & Colonnade Wall spanning the main mesa
    wall_x1, wall_x2 = int(hcx - 146 * sc), int(hcx + 148 * sc)
    wall_y1, wall_y2 = int(hty - 42 * sc), int(hty + 14 * sc)
    fill_shaded_stone_rect(wall_x1, wall_y1, wall_x2, wall_y2, split_ratio=0.52)
    fill_shaded_stone_rect(wall_x1 - int(4 * sc), wall_y1, wall_x2 + int(4 * sc), wall_y1 + int(5 * sc), split_ratio=0.52)
    for ax_w in range(wall_x1 + int(15 * sc), wall_x2 - int(12 * sc), int(21 * sc)):
        cv2.ellipse(arch_buf, (ax_w, wall_y1 + int(18 * sc)), (int(5.5 * sc), int(7.5 * sc)), 0, 180, 360, stone_dp, -1, cv2.LINE_AA)
        cv2.rectangle(arch_buf, (ax_w - int(5.5 * sc), wall_y1 + int(18 * sc)), (ax_w + int(5.5 * sc), wall_y1 + int(34 * sc)), stone_dp, -1)

    # Asymmetric Tiered Skyline Silhouette (organic medieval-fantasy massing, not rigid mirror symmetry!)
    draw_3d_tower(hcx - 118 * sc, hty - 30 * sc, w_tot=32 * sc, h_tot=78 * sc, roof_type="cone")
    draw_3d_tower(hcx + 122 * sc, hty - 26 * sc, w_tot=36 * sc, h_tot=64 * sc, roof_type="cone")
    draw_3d_tower(hcx - 68 * sc,  hty - 36 * sc, w_tot=52 * sc, h_tot=102 * sc, roof_type="cone")
    draw_3d_tower(hcx + 74 * sc,  hty - 36 * sc, w_tot=50 * sc, h_tot=86 * sc, roof_type="cone")
    # Grand Central Sanctuary Keep with Iconic Copper-Turquoise Ribbed Dome!
    draw_3d_tower(hcx - 2 * sc, hty - 38 * sc, w_tot=88 * sc, h_tot=120 * sc, split_ratio=0.46, roof_type="dome")
    # Tall slender flanking belfries framing the central dome
    draw_3d_tower(hcx - 48 * sc, hty - 96 * sc, w_tot=17 * sc, h_tot=66 * sc, roof_type="cone", has_arches=False)
    draw_3d_tower(hcx + 46 * sc, hty - 92 * sc, w_tot=17 * sc, h_tot=58 * sc, roof_type="cone", has_arches=False)

    L3_canvas = np.where((arch_m > 0)[..., None], arch_buf.astype(np.float32), L3_canvas)
    L3_mask = np.maximum(L3_mask, (arch_m > 0).astype(np.float32))

    # 3C. Organic Hanging Emerald Terraces, Cypress Trees & Cascading Ivy Vines!
    fol_n = fbm2(xx / (10.0 * sc), yy / (9.0 * sc), octaves=4, seed=seed + 505)
    vine_n = fbm2(xx / (6.5 * sc), yy / (22.0 * sc), octaves=3, seed=seed + 515)
    fol_mask = np.zeros((H, W), dtype=np.float32)
    fol_patches = [
        (hcx - 138 * sc, hty + 8 * sc,  36 * sc, 20 * sc),
        (hcx - 80 * sc,  hty + 14 * sc, 46 * sc, 24 * sc),
        (hcx + 6 * sc,   hty + 13 * sc, 54 * sc, 22 * sc),
        (hcx + 96 * sc,  hty + 14 * sc, 48 * sc, 26 * sc),
        (hcx + 150 * sc, hty + 6 * sc,  34 * sc, 20 * sc),
        (sat_cx - 4 * sc, sat_ty + 4 * sc, 34 * sc, 15 * sc),
    ]
    for fx, fy, frx, fry in fol_patches:
        fd = ((xx - fx) / frx) ** 2 + ((yy - fy) / fry) ** 2
        patch = (fd < (0.54 + 0.72 * fol_n)) & (fol_n > 0.32)
        fol_mask = np.maximum(fol_mask, patch.astype(np.float32))
    # Trailing hanging vines draping naturally down the cliff face
    vine_zone = (yy >= hty + 12 * sc) & (yy <= hty + 68 * sc) & hero_rmask & (vine_n > 0.64) & (fol_n > 0.36)
    fol_mask = np.maximum(fol_mask, vine_zone.astype(np.float32))
    # Small organic cypress silhouettes nestled along citadel courtyard terraces
    for ctx_f, cty_off, cth in [(-144, -2, 34), (-92, -6, 38), (98, -4, 36), (146, 0, 30)]:
        cx_t0, cy_t0 = hcx + ctx_f * sc, hty + cty_off * sc
        ry_c = (cy_t0 - yy) / (cth * sc)
        iny_c = (ry_c >= 0.0) & (ry_c <= 1.0)
        hw_c = 7.5 * sc * (np.maximum(0.0, np.sin(np.clip(ry_c, 0, 1) * math.pi)) ** 0.7) * (0.7 + 0.6 * fol_n)
        fol_mask = np.maximum(fol_mask, (iny_c & (np.abs(xx - cx_t0) < hw_c)).astype(np.float32))

    fol_lit = np.clip((hcx + 35 * sc - xx) / (250 * sc) + 0.38 * fol_n, 0.0, 1.0)
    fol_col = (
        (1 - fol_lit)[..., None] * np.array([22, 48, 44], np.float32)
        + fol_lit[..., None] * np.array([104, 134, 64], np.float32)
    ) * (0.72 + 0.54 * fol_n[..., None])
    L3_canvas = np.where((fol_mask > 0.5)[..., None], fol_col, L3_canvas)
    L3_mask = np.maximum(L3_mask, fol_mask)

    # 3D. Twin Cascading Silver-Turquoise Waterfalls plunging off the cliff edge into the clouds!
    wf_n = fbm2(xx / (6.0 * sc), yy / (24.0 * sc), octaves=4, seed=seed + 555)
    for wfx, wfy0, wfw in [(hcx - 34 * sc, hty + 15 * sc, 9.0 * sc), (hcx + 56 * sc, hty + 17 * sc, 6.8 * sc)]:
        in_y = (yy >= wfy0) & (yy <= H * 0.90)
        fall_t = np.clip((yy - wfy0) / (H * 0.36), 0.0, 1.0)
        drift_x = wfx + (fall_t ** 1.5) * 14.0 * sc + (wf_n - 0.5) * 4.2 * sc
        rib = np.exp(-((xx - drift_x) / (wfw * (0.72 + 0.62 * fall_t))) ** 2)
        wf_a = np.clip(rib * (0.64 + 0.52 * wf_n) * np.clip(1.0 - (fall_t ** 2.1) * 0.78, 0.0, 1.0), 0.0, 0.95) * in_y
        wf_col = (1 - fall_t)[..., None] * np.array([234, 246, 252], np.float32) + fall_t[..., None] * np.array([252, 224, 186], np.float32)
        L3_canvas = L3_canvas * (1 - wf_a[..., None]) + wf_col * wf_a[..., None]
        L3_mask = np.maximum(L3_mask, (wf_a > 0.16).astype(np.float32))

    L3_rgb = np.clip(L3_canvas, 0, 255).astype(np.uint8)

    # ==========================================================================
    # LAYER 4: Subtle Golden Rim-Light, Crisp Warm Windows, Mist, Airship & Birds!
    # ==========================================================================
    L4_canvas = L3_rgb.astype(np.float32).copy()
    L4_mask = np.zeros((H, W), dtype=np.float32)

    # 4A. Crisp warm golden sun-rim hugging the left silhouette of the hero citadel & cliff
    hero_u8 = (L3_mask > 0.5).astype(np.uint8) * 255
    grad_x = cv2.Sobel(hero_u8.astype(np.float32) / 255.0, cv2.CV_32F, 1, 0, ksize=3)
    left_rim = cv2.GaussianBlur(np.clip(grad_x, 0.0, 1.0), (5, 5), 1.2)
    rim_str = np.clip(left_rim * 1.15, 0.0, 1.0) * np.clip((H * 0.75 - yy) / (H * 0.25), 0.15, 1.0)
    L4_canvas += rim_str[..., None] * np.array([255, 206, 122], np.float32) * 0.45
    L4_mask = np.maximum(L4_mask, (rim_str > 0.22).astype(np.float32))

    # 4B. Sunlit waterfall mist plumes dissolving into the lower cloud sea
    for mx_p, my_p, mrad in [(hcx - 24 * sc, H * 0.85, 50 * sc), (hcx + 64 * sc, H * 0.86, 40 * sc)]:
        md = np.sqrt(((xx - mx_p) / (mrad * 1.35)) ** 2 + ((yy - my_p) / (mrad * 0.72)) ** 2)
        mn = fbm2(xx / (16 * sc), yy / (14 * sc), octaves=3, seed=seed + 610)
        ma = np.clip(np.exp(-md * 1.65) * (0.42 + 0.82 * mn), 0.0, 0.78)
        L4_canvas = L4_canvas * (1 - ma[..., None]) + np.array([255, 236, 204], np.float32) * ma[..., None]
        L4_mask = np.maximum(L4_mask, (ma > 0.18).astype(np.float32))

    # 4C. Delicate glowing warm amber lancet windows inside shaded citadel arches (crisp & architectural!)
    win_coords = [
        (hcx + 12 * sc, hty - 122 * sc), (hcx + 26 * sc, hty - 122 * sc),
        (hcx + 18 * sc, hty - 82 * sc),  (hcx + 74 * sc, hty - 96 * sc),
        (hcx + 74 * sc, hty - 64 * sc),  (hcx + 122 * sc, hty - 66 * sc),
        (hcx + 88 * sc, hty - 20 * sc),  (hcx + 46 * sc, hty - 20 * sc),
        (sat_cx - 6 * sc, sat_ty - 26 * sc),
    ]
    out_u8 = np.clip(L4_canvas, 0, 255).astype(np.uint8)
    detail_m = np.zeros((H, W), dtype=np.uint8)
    for wx_p, wy_p in win_coords:
        ix_w, iy_w = int(wx_p), int(wy_p)
        cv2.rectangle(out_u8, (ix_w - max(1, int(2 * sc)), iy_w - max(2, int(4 * sc))),
                      (ix_w + max(1, int(2 * sc)), iy_w + max(2, int(4 * sc))), (255, 218, 118), -1)
        cv2.circle(detail_m, (ix_w, iy_w), max(4, int(7 * sc)), 255, -1)
    # Subtle localized warm glow strictly around lit windows
    L4_f = out_u8.astype(np.float32)
    for wx_p, wy_p in win_coords:
        rw = np.sqrt((xx - wx_p) ** 2 + (yy - wy_p) ** 2)
        L4_f += (np.exp(-rw / (7.0 * sc)) * 0.34)[..., None] * np.array([255, 184, 72], np.float32)
    # Crisp delicate starburst glint on the central golden dome spire tip
    sp_x, sp_y = hcx - 2 * sc, hty - 38 * sc - 120 * sc - int(16 * sc) - int(88 * sc * 0.64) - int(22 * sc)
    rsp = np.sqrt((xx - sp_x) ** 2 + (yy - sp_y) ** 2)
    L4_f += (np.exp(-rsp / (16 * sc)) * 0.36 + np.exp(-rsp / (4.5 * sc)) * 0.65)[..., None] * np.array([255, 226, 146], np.float32)
    cv2.circle(detail_m, (int(sp_x), int(sp_y)), int(16 * sc), 255, -1)
    out_u8 = np.clip(L4_f, 0, 255).astype(np.uint8)

    # 4D. Graceful Wind-Sail Skyship sailing through the golden sunbeams toward the citadel!
    acx, acy = int(W * 0.245), int(H * 0.335)
    cv2.ellipse(out_u8, (acx, acy), (int(34 * sc), int(11 * sc)), -6, 0, 360, (44, 34, 58), -1, cv2.LINE_AA)
    cv2.ellipse(out_u8, (acx - int(2 * sc), acy - int(3 * sc)), (int(30 * sc), int(5 * sc)), -6, 190, 350, (244, 174, 112), max(1, int(2.2 * sc)), cv2.LINE_AA)
    cv2.ellipse(detail_m, (acx, acy), (int(38 * sc), int(14 * sc)), -6, 0, 360, 255, -1, cv2.LINE_AA)
    fin = np.array([[acx - int(30 * sc), acy + int(3 * sc)], [acx - int(42 * sc), acy - int(7 * sc)], [acx - int(39 * sc), acy + int(10 * sc)]], np.int32)
    cv2.fillPoly(out_u8, [fin], (38, 28, 50), cv2.LINE_AA)
    cv2.fillPoly(detail_m, [fin], 255, cv2.LINE_AA)
    hull = np.array([[acx - int(14 * sc), acy + int(17 * sc)], [acx + int(18 * sc), acy + int(15 * sc)],
                     [acx + int(11 * sc), acy + int(22 * sc)], [acx - int(10 * sc), acy + int(22 * sc)]], np.int32)
    cv2.fillPoly(out_u8, [hull], (34, 24, 46), cv2.LINE_AA)
    cv2.fillPoly(detail_m, [hull], 255, cv2.LINE_AA)
    cv2.line(out_u8, (acx - int(9 * sc), acy + int(10 * sc)), (acx - int(9 * sc), acy + int(17 * sc)), (48, 36, 58), max(1, int(1.2 * sc)))
    cv2.line(out_u8, (acx + int(9 * sc), acy + int(10 * sc)), (acx + int(9 * sc), acy + int(17 * sc)), (48, 36, 58), max(1, int(1.2 * sc)))
    cv2.circle(out_u8, (acx + int(17 * sc), acy + int(17 * sc)), max(2, int(3.0 * sc)), (255, 224, 122), -1, cv2.LINE_AA)
    cv2.circle(detail_m, (acx + int(17 * sc), acy + int(17 * sc)), max(4, int(7 * sc)), 255, -1)

    # 4E. Graceful soaring birds curving across the golden sky!
    for bx_f, by_f, bs in [(0.34, 0.25, 7.2), (0.365, 0.225, 6.4), (0.39, 0.245, 5.8), (0.415, 0.215, 5.2), (0.315, 0.275, 5.8), (0.78, 0.25, 6.2), (0.815, 0.23, 5.4)]:
        px, py = int(W * bx_f), int(H * by_f)
        pb = np.array([[px - int(bs * sc), py - int(1 * sc)], [px - int(bs * 0.35 * sc), py - int(4.4 * sc)],
                       [px, py], [px + int(bs * 0.35 * sc), py - int(4.4 * sc)], [px + int(bs * sc), py - int(1.5 * sc)]], np.int32)
        cv2.polylines(out_u8, [pb], False, (36, 24, 48), max(1, int(1.8 * sc)), cv2.LINE_AA)
        cv2.polylines(detail_m, [pb], False, 255, max(2, int(2.4 * sc)), cv2.LINE_AA)

    L4_mask = np.maximum(L4_mask, (detail_m > 0).astype(np.float32))
    # Keep semantic masks TIGHT (zero dilation into sky background -> zero halo beads along silhouettes!)
    L2_mask_c = np.clip(L2_mask, 0.0, 1.0)
    L3_mask_c = np.clip(L3_mask, 0.0, 1.0)
    L4_mask_c = np.clip(L4_mask, 0.0, 1.0)

    print(f"[MathWorlds] sky-citadel ({W}x{H}, 4 semantic layers) in {time.time()-t0:.2f}s")
    return {
        "target": out_u8,
        "layers": [
            {"name": "L1_SkyAtmosphere",        "target": L1_rgb, "mask": np.ones((H, W), np.float32)},
            {"name": "L2_MidgroundArchipelago", "target": L2_rgb, "mask": L2_mask_c},
            {"name": "L3_HeroCitadel",          "target": L3_rgb, "mask": L3_mask_c},
            {"name": "L4_LightingParticles",    "target": out_u8, "mask": L4_mask_c},
        ],
    }


def render_sky_citadel(width: int = 960, height: int = 540, seed: int = 42) -> np.ndarray:
    return render_sky_citadel_layers(width, height, seed=seed)["target"]


WORLDS = {
    "shinkai-alpine": render_shinkai_alpine,
    "cyberpunk-alley": render_cyberpunk_alley,
    "cosmic-monolith": render_cosmic_monolith,
    "stormy-lighthouse": render_stormy_lighthouse,
    "grand-palace-canal": render_grand_palace_canal,
    "sky-citadel": render_sky_citadel,
}

WORLD_LAYER_RENDERERS = {
    "sky-citadel": render_sky_citadel_layers,
}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Synthesize pure-math 3D zero-reference mental visions.")
    ap.add_argument("--world", choices=list(WORLDS.keys()), required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=540)
    ap.add_argument("--seed", type=int, default=42)
    args = ap.parse_args()
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    img = WORLDS[args.world](args.width, args.height, args.seed)
    Image.fromarray(img).save(args.output)

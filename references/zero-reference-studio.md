# Zero-Reference Creative Studio Guide

How to invent and paint completely original artworks from pure code and imagination directly inside Windows 11 MS Paint—with **zero external reference images** and complete artistic freedom across genres and styles.

## Choosing the Right Zero-Reference Paradigm

| Paradigm | Best For | Why It Wins |
| :--- | :--- | :--- |
| **1. Pure-Math 3D / Procedural Vision → Closed-Loop Painter (`math_worlds.py` + `paint_artwork.py`)** | Atmospheric landscapes, seascapes, cosmos, surreal optics, botanicals, still life, Escher/architectural worlds, vintage historical scenes, abstract flow fields | Eliminates flat "clip-art" shapes: pure NumPy/OpenCV math renders physically lit atmosphere, glass Fresnel optics, clouds, reflections, and perspective geometry in seconds, then MS Paint's real Oil/Watercolor/Calligraphy/Pencil brushes paint it live with Inverse Glazing & `PT_PEN` taper. |
| **2. Direct Multi-Layer Procedural & Freehand Studio (`procedural_studio.py` + `mspaint_driver.py`)** | Stylized posters, transparent RGBA stickers/emblems, geometric/abstract art, typography compositions, vector-painterly hybrids | Builds directly on native MS Paint layers using bicubic skies, live mirror reflections, `PT_PEN` tapered brushwork, `Shift+Drag` impasto smears, `Ctrl+W` skew, and native RGBA transparency. |

---

## Paradigm 1: Pure-Math Vision + Closed-Loop Painting

### Built-In Example Worlds (`scripts/math_worlds.py`)

These 6 worlds are ready-to-run **examples**, not a limit on what you can paint:

| `--world` Name | Pure-Math Elements Synthesized | Example `--style` & Flags |
| :--- | :--- | :--- |
| `sky-citadel` | **Native 4-layer semantic world:** Rayleigh/Mie golden-hour sky + volumetric cumulus + god rays + cloud sea (`L1`); floating basalt islets with shrines (`L2`); craggy floating island + multi-arch viaduct + twin waterfalls + stepped Sky Citadel (`L3`); rim-light + glowing windows + skyship + soaring birds (`L4`) | `--style oil-watercolor --multilayer --supersample --bicubic-base` |
| `shinkai-alpine` | Rayleigh/Mie golden-hour sky, self-shadowed cumulus clouds, crepuscular god rays, 3D raymarched fBm mountains with cast shadows, Fresnel mirror lake, Torii gate, pines, glowing lantern | `--style oil-watercolor --bicubic-base` or `--style pointillism` |
| `stormy-lighthouse` | Brooding twilight storm clouds with sunset break, 3D perspective ocean waves with subsurface crests & foam, fractal basalt cliff, striped lighthouse + volumetric searchlight beam | `--style oil-watercolor --supersample --bicubic-base --pen-taper` |
| `grand-palace-canal` | Golden-hour sky, symmetrical domed palace with minarets & arched arcade, organic fBm cypress gardens, rippled reflecting canal & perspective stone walkways | `--style ink-wash --pen-taper` |
| `cosmic-monolith` | Domain-warped cosmic nebula, 3D crescent ringed gas giant with tilted rings, luminous cloud sea, floating obsidian monolith with golden halo | `--style curl-impasto --pen-taper` |
| `cyberpunk-alley` | 1-point perspective neon rain alley, glowing spire, holographic signs, wet asphalt reflections, silhouetted umbrella traveler, rain streaks | `--style oil-watercolor --supersample` or `--style ink-wash` |

### Inventing ANY Brand-New Original Artwork

When the user asks for an original subject not in the 6 built-in examples (e.g., *abstract Bauhaus composition*, *botanical koi pond*, *surreal glass hourglass in a desert*, *still life of glowing lanterns*, *moonlit Venice canal*, *retro synthwave poster*):

1. **Author a focused ~70–120 line pure-NumPy/OpenCV scene generator** reusing primitives from `scripts/math_worlds.py`:
   - `fbm2(x, y, octaves=5, ridged=False)` — multi-octave value noise for clouds, stone, water, bark, foliage, mist, and abstract textures.
   - `curl_flow_field(h, w, scale=95.0)` — divergence-free fluid swirl vectors for organic impasto energy.
   - Physically motivated lighting: Rayleigh/Mie atmosphere gradients, directional `ndotl` shading, exponential distance fog (`1 - exp(-z * k)`), Fresnel rim lighting, and `cv2.remap` water reflections.
2. **Render intricate scenes at 2× supersampling (`2W × 2H` → `cv2.INTER_AREA` downscale to `W × H`)** so fine architectural details, wires, botanicals, and silhouettes stay crisp and anti-aliased.
3. **Preview offline first (`--simulate`, ~15–25 s)** to inspect composition, silhouettes, focal contrast, and color harmony before committing live strokes.
4. **Paint `--live`** using either one of the 10 built-in `--style` presets OR a tailor-made `--pass-plan custom.json` designed specifically for that artwork's mood!

---

## Paradigm 2: Direct Multi-Layer Procedural & Freehand Studio (`scripts/procedural_studio.py` / `MSPaintDriver`)

Build original art **back-to-front across native MS Paint layers** by driving `MSPaintDriver` directly:

1. **Atmosphere / Ground Layer:** `paint_bicubic_gradient_sky()` (`Ctrl+W` zero-banding gradient + 2D bloom), `paint_starfield()`, `paint_volumetric_clouds()`, `paint_glowing_orb()`, `paint_god_rays()`, or bold geometric/color-field shapes + `smear_selection()` (`Shift+Drag` impasto blends).
2. **Midground & Reflections (`drv.add_layer()`):** Fractal terrain, architecture, abstract forms, `paint_mist_band()`, or `drv.copy_visible_mirror_reflection(horizon_y)` for instant multi-layer water reflections.
3. **Hero Focal Layer (`drv.add_layer()`):** Expressive `drv.draw_pen_polyline()` tapered `Watercolor` / `Oil` / `Airbrush` strokes, recursive trees, focal silhouettes, `drv.clone_stamp_selection()`, `drv.color_swap_eraser()`, and `wet_smudge_seam()`.

### Transparent RGBA Stickers, Logos & Game Sprites

Launch with `drv.launch(out_png, w, h, transparent=True)` (optionally zooming in with `drv.set_zoom_percent(200)` for compact sprites), paint across layers, optionally carve crisp transparent cutouts with `drv.chroma_key_erase()`, and `drv.save()` writes a genuine 32-bit RGBA PNG with `[0, 0, 0, 0]` transparency.

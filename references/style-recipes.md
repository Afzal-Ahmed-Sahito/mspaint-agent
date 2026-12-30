# Style-to-Subject Playbook (All 10 Built-In Styles + Custom Pass Plans)

Empirically validated recipes for choosing the optimal style, brush physics, and flags for any subject—both for **original zero-reference compositions** and **user-provided reference images**.

> **Remember:** These 10 presets are proven starting points, not creative limits. Use `--pass-plan custom.json` (see `examples/custom_sumie_pass_plan.json`) to invent completely new brush combinations, paper grounds, and multi-stage painting styles!

## Quick Decision Matrix: Subject → Recommended Style & Flags

| Subject / Goal | Optimal `--style` | Recommended Flags | Why It Wins |
| :--- | :--- | :--- | :--- |
| **Chiaroscuro / Studio / Outdoor Portrait** | `portrait` | `--native-capture --fast-palette` (auto-fits your display's 1:1 non-scrolling workspace + auto Inverse Glazing + Imprimatura) | 11-pass silk oil pyramid (`44 → 1 px`) + zero-popup single-row scratchpad (`0` dialogs across 350+ picks) |
| **Cinematic Landscape / Seascape / Fantasy** | `oil-watercolor` | `--bicubic-base --pen-taper --native-capture --fast-palette` (+ `--multilayer --supersample` for hero scenes) | `1.45×` Watercolor area-coverage wash + `PT_PEN` pressure-tapered Oil impasto |
| **Architecture / Travel / Street Scene** | `ink-wash` | `--pen-taper --native-capture --fast-palette --save-project out.paint` | Layer 1 wet Watercolor/Oil washes + Layer 2 non-destructive `Calligraphy pen` & `1 px Pencil` ink/crosshatching |
| **Dramatic B&W Landscape / Portrait Sketch** | `charcoal` | `--native-capture --fast-palette` | Authentic paper-tooth `Natural pencil` + `Crayon` white chalk + `Calligraphy pen` on warm toned paper |
| **Retro Sprite / 16-Bit Scene / Woodblock** | `pixel-art` | `--width 160 --height 108 --pixel-colors 14` | **Bayer 4×4 ordered dithering** + **Hue Shifting** + **`Sel-Out`** darkened colored outlines painted live at up to **`400%` zoom** |
| **Anime / Comic / Travel Poster** | `cel-shading` | `--pixel-colors 10 --fast-palette --native-capture --save-project out.paint` | Bilateral flatting + `Fill Tolerance (22%)` + opaque cel planes on Layer 1 + crisp cel-boundary ink on Layer 2 |
| **Swirling Sky / Sci-Fi / Nebula / Abstract** | `curl-impasto` | `--pen-taper --fast-palette --native-capture` | Divergence-free curl-noise swirl vectors preserve silhouettes while swirling atmospheric flow |
| **Luminous Impressionist / Water / Botanical** | `pointillism` | `--fast-palette --native-capture` | Weighted Centroidal Voronoi Lloyd stippling + Seurat CIELAB optical divisionism on archival linen |
| **Aged Historical Photo (1900s–1920s)** | `vintage-photo` | `--native-capture --fast-palette` | Archival sepia paper ground `(224, 208, 182)` + Inverse Glazing + `1 px` emulsion micro-detail & scratches |
| **Transparent Sticker / Logo / Game Sprite** | `procedural_studio.py` | `--demo v3-emblem` / `launch(..., transparent=True)` | True `[0, 0, 0, 0]` RGBA PNG + `PT_PEN` tapered accents + `chroma_key_erase()` (`Opacity=0%`) + `Ctrl+W` Skew |
| **Experimental / Custom Medium** | `--pass-plan` | `--pass-plan examples/custom_sumie_pass_plan.json --pen-taper --fast-palette` | Define any ground color, brush sequence (`airbrush`, `marker`, `crayon`, `calligraphy_brush`, `oil`, `watercolor`, `pencil`), curl weight, and layer split |

---

## Detailed Recipes

### 1. High-Likeness Chiaroscuro & Oil Portrait (`--style portrait`)
- **Resolution:** Leave `--width`/`--height` unset to automatically fit your calibrated display's maximum 1:1 non-scrolling workspace, or pass explicit dimensions (`--fit-to-window` auto-engages if taller than your viewport).
- **Key Techniques:**
  1. **Automatic Dark-Ground Imprimatura:** When border median luminance `< 88`, automatically flood-fills the dark ground tone before `P1_Underpainting`, preventing white canvas bleed.
  2. **Gamut-Safe Inverse Alpha-Over Glazing (Default ON):** Uses ray-clamped sRGB inverse `C_fg = C_tgt + t * ((1-α)/α)(C_tgt - C_bg)` for translucent passes (`α <= 0.72`), converging faster with zero hue shift.
  3. **11-Pass Hertzmann Silk Pyramid:** `44 → 24 → 18 (34% glaze) → 12 → 7 → 7 (26% skin glaze) → 5 (full bridge) → 3 → 2 (face ultra-sculpt) → 1 px Pencil (70%) → 1 px Catchlights (94%)`.
  4. **Zero-Popup Speed:** `--fast-palette` with `n_col <= 24` fits all swatches cleanly in one strip for `0` `Edit colors` popups across all passes and `--touchup-json` polish.

### 2. Gallery Oil & Watercolor (`--style oil-watercolor`)
- `P1_WatercolorWash` uses broad `Mouse` strokes + `1.45×` Watercolor area-coverage compensation for gap-free wet skies.
- `P2–P4` (`Oil` & `Watercolor`) use `--pen-taper` (`PT_PEN`, `min_p=340, max_p=1024`) for genuine live sable-brush tapering.
- Optional `--multilayer --supersample --bicubic-base` upgrades to full 4-layer semantic separation + `2×` bicubic anti-aliasing.

### 3. True 2-Layer Pen-and-Ink + Watercolor Wash (`--style ink-wash`)
- **Layer 1 (Warm Cold-Press Paper `(246, 240, 228)`):** 5 Hertzmann `Watercolor` + `Oil` + `Brush` washes (`44 → 23 → 13 → 7 → 3 px`).
- **Layer 2 (`Ctrl+Shift+N` on top — Non-Destructive Ink):**
  - Bilateral-denoised structural extraction prevents noisy speckles and skips crosshatching in smooth skies.
  - `1 px Pencil` (`52%` sepia) `45°` shadow crosshatching → `1 px Pencil` (`76%`) fine XDoG detail → `Calligraphy pen` (`3 px`, `86%`) bold structural contours.
  - Export editable 2-layer `.paint` with `--save-project`.

### 4. Trois Crayons Charcoal & White Chalk (`--style charcoal`)
- 6-pass pyramid (`26 → 13 → 8 Crayon chalk → 4 fine Natural pencil → 3 Calligraphy pen → 1 px Pencil`) on warm toned cotton paper driven through PureUIA exact `Natural pencil` (`0..90`) & `Crayon` (`0..112`) LUTs.

### 5. True Pixel Art (`--style pixel-art`)
1. CIELAB K-means cohesive palette + **Hue Shifting** (pulls shadow hues cool toward indigo/violet, highlights warm toward gold).
2. **Bayer 4×4 ordered dithering** (crisp retro checkerboard gradients, zero muddy Floyd-Steinberg speckles).
3. **`Sel-Out` (Selective Colored Outlines):** Outlines high-contrast silhouettes with darkened local hues instead of harsh flat black.
4. **Pixel-Exact Live Painting:** Picks the largest non-clipping integer zoom (`100–400%`), waits for MS Paint's smooth zoom animation to settle (`settle_canvas=True`), flood-fills the dominant background, and paints horizontal run-length `1 px Pencil` scanlines using pixel-center mapping `(x + 0.5) * sw / w`.

### 6. Anime / Comic Cel-Shading (`--style cel-shading`)
- 3× bilateral edge-preserving smoothing → CIELAB K-means flat cel bands (`8–12` tones) + median cleanup → Layer 1 painted via `Fill Tolerance (22%)` ground + closed-loop 100%-opaque `Brush` cel flatting → Layer 2 clean ink contours extracted directly from `cel_flat` boundaries (`1 px Pencil` + `3 px Calligraphy pen`).

### 7. Custom Creative Pass Plans (`--pass-plan`)
Create any JSON file with an optional `ground_rgb` and a list of `passes`:

```json
{
  "ground_rgb": [244, 238, 224],
  "passes": [
    {"name": "InkWashBroad", "tool": "brush", "brush": "watercolor", "diam": 40, "alpha": 0.45, "sigma": 6.0, "n_col": 10, "max_tot": 320, "order": "bg_to_fg"},
    {"name": "CalligraphyFlow", "tool": "brush", "brush": "calligraphy_brush", "diam": 14, "alpha": 0.72, "sigma": 1.2, "n_col": 12, "max_tot": 680, "order": "dark_to_light"},
    {"name": "DryCrayonGrain", "tool": "brush", "brush": "crayon", "diam": 6, "alpha": 0.65, "sigma": 0.0, "n_col": 14, "max_tot": 900, "mask": "detail", "order": "dark_to_light"},
    {"name": "FinePenAccent", "tool": "pencil", "brush": "brush", "diam": 1, "alpha": 0.88, "sigma": 0.0, "n_col": 8, "max_tot": 850, "mask": "micro", "order": "dark_to_light"}
  ]
}
```

Valid `brush` values: `brush`, `calligraphy_brush`, `calligraphy_pen`, `airbrush`, `oil`, `crayon`, `marker`, `natural_pencil`, `watercolor`. Valid `mask` values: `null`, `"focus"`, `"detail"`, `"micro"`.

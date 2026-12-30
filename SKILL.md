---
name: mspaint-agent
description: >-
  Paint original zero-reference artworks, custom-styled illustrations, or
  reference-guided paintings live inside Windows 11 Microsoft Paint using
  pure-ctypes IUIAutomation exact brush physics, Synthetic PT_PEN pressure
  tapering, bit-exact CopyMergedCanvas feedback, 15x faster Palette Scratchpad
  color picking, Gamut-Safe Inverse Alpha-Over Glazing, CIELAB perceptual
  scoring, true multi-layer separation, Bayer 4x4 Pixel Art, Fill-Tolerance
  Cel-Shading, custom JSON pass plans, transparent RGBA export, chroma-key
  alpha cutout, and ffmpeg timelapse recording. Use whenever the user asks to
  draw, paint, sketch, recreate an image, invent original art, create pixel art
  or transparent stickers/sprites, or record a speedpaint live in Microsoft
  Paint (mspaint) on Windows 11.
---

# MS Paint Agent (Windows 11)

Paint original zero-reference artworks, experimental custom-styled illustrations, **and** reference-guided paintings directly inside Windows 11 Microsoft Paint (`mspaint.exe` `11.2611+`), powered by:

- **Zero-dependency pure-`ctypes` `IUIAutomation`** exact brush-size LUTs, opacity, and fill tolerance (`~10–13 ms/call`, no extra COM/UIA pip packages)
- **Synthetic `PT_PEN` pressure-tapered brushwork** (`CreateSyntheticPointerDevice`) with dynamic width/alpha tapering on `Watercolor`, `Oil`, and `Airbrush` plus tool-less pen-back erasing
- **Bit-exact `CopyMergedCanvas` (`Ctrl+Shift+C`)** lossless closed-loop canvas feedback (`MAE = 0.00000` up to 4K)
- **15× faster zero-popup Palette Scratchpad** color picking via `I` (`Color Picker`)
- **Gamut-Safe Inverse Alpha-Over Glazing** & **CIELAB perceptual chroma-overshoot protection**
- **10 built-in artistic styles + open-ended custom `--pass-plan` JSON pipelines + direct `MSPaintDriver` freehand API**
- **Native multi-layer `.paint` project export** (with overwrite protection), **32-bit transparent RGBA export**, **chroma-key alpha cutout**, **verifiable `<stem>.stats.json` run reports**, **zero-dependency MCP server (`scripts/mcp_server.py`)**, and **30 fps live capture → 60 fps timelapse recording**

> [!IMPORTANT]
> **Creative Integrity & Reference Policy:**
> - **Original art means genuinely original:** When the user asks for an original painting without giving a reference image, create it strictly via **pure-math procedural synthesis** (custom NumPy/OpenCV scenes or `math_worlds.py`), **direct multi-layer Paint brushwork (`MSPaintDriver` / `procedural_studio.py`)**, or **custom brush pipelines (`--pass-plan`)**. Never secretly fetch web photos or generate hidden reference images unless the user explicitly provides a reference or asks you to use one.
> - **Don't treat built-in styles or worlds as limits:** The 10 built-in `--style` presets and 6 `--world` scenes are starting examples, not creative boundaries. Invent brand-new pure-math scenes for any prompt (abstracts, still life, botanicals, typography, surreal geometry, architecture, portraits), compose custom brush mixes with `--pass-plan`, or drive `MSPaintDriver` directly for expressive freehand art.

## Prerequisites & Safety

- **OS:** Windows 11 (English UI recommended for UIA element names) with modern Microsoft Paint (`mspaint.exe` `11.2611+`).
- **Python 3.10+:** `pip install -r requirements.txt` (`pillow`, `numpy`, `opencv-python`).
- **Recording (optional):** `ffmpeg` on `PATH`.
- **Emergency Abort:** Hold **`Esc`** during live painting to safely stop execution (checked between actions and inside stroke loops) and finalize any active recording.
- **Unsaved Work, Overwrite Guard, & Clipboard Notice:** Save and close any open MS Paint window first (`--force-close` kills *all* running `mspaint.exe` windows). Saving `.paint` projects refuses to overwrite existing files unless `--overwrite-project` is passed. Live painting overwrites the Windows clipboard (`CopyMergedCanvas` / `--fast-palette`), calibration runs a one-time PowerShell UIA query on idle Paint, and `--record` captures the full primary display at 30 fps (configurable via `--record-fps`).

## Step 1 — Calibrate Once Per Display / Theme / DPI / PC

On any new machine—or whenever you change screen resolution, DPI scaling, or Windows Light/Dark mode—run the auto-calibrator once:

```bash
python ./scripts/calibrate_mspaint.py
```

Or pass `--auto-calibrate` to `paint_artwork.py` / `procedural_studio.py` to calibrate automatically whenever no matching profile exists.

`calibrate_mspaint.py` automatically:
- Moves MS Paint to the primary monitor and detects physical resolution, DPI scale, and Windows Light/Dark theme
- Discovers every tool, flyout menu (`Brushes`, `Shape outline/fill`, `Flip`, `Transparent selection`), modal (`Edit colors`, `Ctrl+W Resize & Skew`), `Layers` sidebar (`card_step_y`), and fallback slider curves using theme-independent contrast detection
- Benchmarks your PC's live stroke-recall speed knee and modal latency to tune `step_sleep`, `pen_step_sleep`, and `timing_scale` automatically
- Computes your display's optimal 1:1 non-scrolling canvas ceiling (`recommended_max_canvas`)
- Saves the profile to `%LOCALAPPDATA%\MSPaintAgent\calibration.json`

> [!IMPORTANT]
> Never invoke Windows UI Automation (`PureUIA`) while `Edit colors` is open—it hangs `mspaint.exe`. `MSPaintDriver` enforces an `_edit_colors_open` guard so UIA runs strictly on idle Paint, while `Edit colors` uses pure Win32 `SendInput` + `GetPixel` polling.

## Step 2 — Choose Your Creative Workflow

### Mode A: Original Zero-Reference Art (Pure-Math Vision, Direct Freehand, or Custom Styles)

Invent any brand-new original composition using pure NumPy/OpenCV math (see [zero-reference-studio.md](./references/zero-reference-studio.md)), preview offline (`--simulate`), and paint `--live` in MS Paint with `PT_PEN` pressure tapering, bit-exact capture, and zero-popup palette picking:

```bash
# 1) Paint an original world with PT_PEN taper + zero-popup palette + editable .paint project
python ./scripts/paint_artwork.py --world stormy-lighthouse --style oil-watercolor \
  --bicubic-base --pen-taper --native-capture --fast-palette --auto-calibrate \
  --save-project lighthouse.paint --live --output lighthouse.png \
  --record live.mp4 --timelapse timelapse_6x.mp4 --speed 6

# 2) 4-Layer Semantic Separation + 2x Supersampled CIELAB Painting
python ./scripts/paint_artwork.py --world sky-citadel --style oil-watercolor \
  --multilayer --supersample --bicubic-base --native-capture --keep-open --live \
  --output sky_citadel.png --record live_p1.mp4

# 2b) Optional visual critique + surgical touch-up pass on the still-open canvas
python ./scripts/paint_artwork.py --world sky-citadel --touchup-json touchup.json \
  --output sky_citadel.png --record live_p2.mp4

# 3) Custom Creative Style via --pass-plan JSON (invent ANY brush/ground/pass combo!)
python ./scripts/paint_artwork.py --world grand-palace-canal \
  --pass-plan ./examples/custom_sumie_pass_plan.json \
  --pen-taper --native-capture --fast-palette --live --output sumie_palace.png
```

Built-in example `--world` scenes: `sky-citadel` (native 4-layer semantic world), `shinkai-alpine`, `cyberpunk-alley`, `cosmic-monolith`, `stormy-lighthouse`, `grand-palace-canal`. For any original prompt not covered by these examples, write a focused pure-NumPy scene generator or drive `MSPaintDriver` directly for freehand/procedural art.

### Mode B: Paint From a User-Provided Reference Image

1. **Offline preview (~5–30 s, no MS Paint window touched):**
   ```bash
   python ./scripts/paint_artwork.py --input source.jpg --output preview.png --style portrait --simulate
   ```
   **10 Built-In Styles (plus unlimited `--pass-plan` JSON styles):**
   - `portrait`: 11-pass silk-glazed oil (`44 → 24 → 18 → 12 → 7 → 7 glaze → 5 → 3 → 2 → 1 px Pencil → 1 px catchlights`) + automatic dark-ground imprimatura + Gamut-Safe Inverse Glazing.
   - `vintage-photo`: 9-pass archival silver-gelatin sepia pyramid on aged paper ground with Inverse Glazing & `1 px` emulsion micro-detail.
   - `oil-watercolor`: Hertzmann pyramid with `Watercolor` (`1.45×` coverage boost) & `Oil` impasto (`--pen-taper` recommended).
   - `ink-wash`: True 2-layer Watercolor/Oil washes on Layer 1 + non-destructive `Calligraphy pen` & `1 px Pencil` ink/crosshatching on Layer 2.
   - `charcoal`: Trois Crayons (`Natural pencil` + `Crayon` white chalk + `Calligraphy pen` + `1 px Pencil`) on warm toned paper.
   - `pixel-art`: **Bayer 4×4 ordered dithering** + **Hue Shifting** + **`Sel-Out`** darkened colored outlines painted pixel-exact at **`200–400%` zoom** with `1 px Pencil`.
   - `cel-shading`: Bilateral flatting + `Fill Tolerance (22%)` ground + crisp opaque cel color planes on Layer 1 + clean cel-boundary ink on Layer 2.
   - `pointillism`: Weighted Centroidal Voronoi stippling + Seurat CIELAB optical divisionism.
   - `curl-impasto`: Divergence-free curl-noise swirl brushwork.
   - `painterly`: Classic 6-pass gouache.

2. **Live closed-loop painting + 60 fps timelapse:**
   ```bash
   # Auto-fits your display's calibrated 1:1 non-scrolling workspace when --width/--height are omitted
   python ./scripts/paint_artwork.py --input portrait.jpg --output final.png --style portrait \
     --native-capture --fast-palette --auto-calibrate --live \
     --record live.mp4 --timelapse speedpaint_12x.mp4 --speed 12

   # Pixel art sprite/scene painted live at up to 400% zoom
   python ./scripts/paint_artwork.py --input artwork.jpg --output artwork_pixel.png --style pixel-art \
     --width 160 --height 108 --pixel-colors 14 --live --record live.mp4
   ```

### Mode C: Direct Multi-Layer Procedural Studio & Transparent RGBA Assets

Use [procedural_studio.py](./scripts/procedural_studio.py) or script [mspaint_driver.py](./scripts/mspaint_driver.py) directly for freehand/procedural multi-layer art or **native 32-bit transparent PNG stickers, emblems, and game sprites** (`drv.launch(..., transparent=True)` + `chroma_key_erase()`):

```bash
python ./scripts/procedural_studio.py --demo aurora-pagoda --output masterpiece.png --record live.mp4
python ./scripts/procedural_studio.py --demo v3-emblem --output emblem_rgba.png --width 512 --height 512
```

## Core Technical Capabilities & Guardrails

- **Pure-`ctypes` `IUIAutomation` Exact Sliders:** Exact piecewise LUTs for Group A (`0..90`: `1–248 px` for `Brush`, `Pencil`, `Eraser`, `Natural pencil`, `Calligraphy`) and Group B (`0..112`: `4–496 px` for `Oil`, `Watercolor`, `Crayon`, `Marker`, `Airbrush`), plus exact `Opacity (0–100%)`, `Fill Tolerance (0–100%)`, and deterministic `Transparent selection` toggle.
- **Bit-Exact `CopyMergedCanvas` (`Ctrl+Shift+C` → `"PNG"` clipboard):** `MAE = 0.00000` from standard canvases up to 4K (`3840×2160`), eliminating `ImageGrab` scaling aliasing. Auto-enabled when zoomed out or supersampling.
- **15× Faster Palette Scratchpad (`--fast-palette`):** Pastes a temporary RGBA swatch strip onto a top layer and samples colors via `I` (`Color Picker`) at `~123 ms/color` vs `~1,867 ms/color` for `Edit colors`, eliminating modal popups and cleanly deleting the scratchpad layer afterward.
- **Display-Independent Non-Scrolling Guard & Touch-Up Sidecar:** Automatically reserves Paint's vertical chrome margin (triggering `Ctrl+1` Fit-to-Window if a canvas exceeds your display's unscaled workspace), snaps `1:1` canvas bounds within `±3 px`, and saves `<stem>.canvas_rect.json` so `--touchup-json` reattaches with `0.00 px` drift.
- **Clean Studio Recordings:** Parks the cursor off-canvas for a final reveal *before* stopping `ffmpeg`, and saves `.paint` projects (`F12`) *after* stopping `ffmpeg` so Save As dialogs never appear in the video.
- **Gamut-Safe Inverse Alpha-Over Glazing:** Because Win11 Paint composites in gamma-encoded sRGB, ray-clamped inverse glazing converges faster with zero hue shift.
- **Synthetic `PT_PEN` Pressure Tapering (`--pen-taper`):** Live pressure tapering on `Watercolor` (`1.72×`), `Oil` (`1.22×`), and `Airbrush`, plus tool-less pen-back erasing (`PEN_FLAG_ERASER | PEN_FLAG_INVERTED`).
- **Chroma-Key Alpha Cutout (`chroma_key_erase()`):** Right-click `Eraser` at UIA `Opacity = 0%` erases ONLY `Color 1` pixels straight to `[0, 0, 0, 0]` transparency.

## Verification Checklist

1. Visually inspect `--output` PNG (edges, lighting, color fidelity, proportions, zero stray strokes/dialogs).
2. If saving `.paint`, confirm the file header starts with ISO BMFF `ftyp` (`raw[4:8] == b"ftyp"`, not `\x89PNG`); if transparent RGBA, verify `[0, 0, 0, 0]` corners.
3. If recording, verify duration/codec with `ffprobe` and inspect start, middle, and final frames.

## Detailed References

- **Win11 Paint Internals, Exact LUTs, `PT_PEN`, & Hardware Scaling:** [win11-paint-internals.md](./references/win11-paint-internals.md)
- **Style-to-Subject Playbook (All 10 Styles + Custom Pass Plans):** [style-recipes.md](./references/style-recipes.md)
- **Zero-Reference Studio & Pure-Math Scene Authoring:** [zero-reference-studio.md](./references/zero-reference-studio.md)

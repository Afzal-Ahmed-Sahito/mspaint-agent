# MS Paint Agent (Windows 11)

> **Turn Windows 11 Microsoft Paint into a real-time, closed-loop, multi-layer AI & procedural art studio — with zero external UIA dependencies.**

A portable Python toolkit and **AI Agent Skill (`SKILL.md`)** that drives native Windows 11 Microsoft Paint (`mspaint.exe`) with pixel-accurate brush physics, synthetic stylus pressure tapering, lossless merged-layer canvas feedback, CIELAB perceptual glazing, and 60 fps speedpaint timelapse recording.

---

## Live Gallery (100% Painted Live Inside Windows 11 MS Paint)

Every artwork below was painted stroke-by-stroke directly inside native `mspaint.exe` using real MS Paint brushes, layers, and sliders.

### 5-Stage Live Morphing Showcase (Zero External Reference Images)
<p align="center">
  <img src="./assets/01_metamorphic_5stage.png" alt="5-Stage Live Morphing Masterpiece in Windows 11 MS Paint" width="880" />
</p>

### Original Zero-Reference Artworks (Pure-Math 3D Vision → Live MS Paint)
| 4-Layer Semantic + 2× Supersampled (`sky-citadel`) | Oil & Watercolor + `PT_PEN` Taper (`stormy-lighthouse`) |
| :---: | :---: |
| ![Sky Citadel](./assets/02_sky_citadel_multilayer.png) | ![Stormy Lighthouse](./assets/03_stormy_lighthouse_oil_watercolor.png) |
| **Surreal Fresnel Optics & Impasto (Pure Math)** | **Aged 1912 Silver-Gelatin Sepia (`vintage-photo`)** |
| ![Astral Hourglass](./assets/04_astral_hourglass_impasto.png) | ![1912 City Square](./assets/05_1912_city_square_vintage.png) |
| **Curl-Noise Fluid Impasto (`cosmic-monolith`)** | **Twilight Alpine Lake (`shinkai-alpine`, Bicubic Sky)** |
| ![Cosmic Monolith](./assets/10_cosmic_monolith_curl_impasto.png) | ![Shinkai Alpine Lake](./assets/11_shinkai_alpine_lake.png) |

### Multi-Style Mastery (Oil Portrait, 2-Layer Ink & Wash, Charcoal & 400%-Zoom Pixel Art)
| Chiaroscuro Oil (`portrait`, Inverse Glazing) | True 2-Layer Ink & Watercolor (`ink-wash`) |
| :---: | :---: |
| ![Violin Luthier Oil Portrait](./assets/06_violin_luthier_portrait.png) | ![Kyoto Canal Ink & Wash](./assets/07_kyoto_canal_inkwash.png) |
| **Trois Crayons (`charcoal`)** | **Bayer 4×4 + `Sel-Out` (`pixel-art`, 400% Zoom)** |
| ![Tetons Charcoal & Chalk](./assets/08_tetons_charcoal.png) | ![Great Wave Pixel Art](./assets/09_great_wave_pixelart.png) |

---

## Highlights

- **Pure-`ctypes` `IUIAutomation` Engine (~10–13 ms/call, zero extra COM/UIA pip deps)**
  - Exact piecewise non-linear `Size` slider LUTs (`1–248 px` Group A including full-range `Pencil`; `4–496 px` Group B for `Oil`, `Watercolor`, `Crayon`, `Marker`, `Airbrush`)
  - Exact `Opacity (0–100%)`, `Fill Tolerance (0–100%)`, deterministic `Transparent selection` toggle, and local ONNX `Remove background` invoke
- **Synthetic `PT_PEN` Pressure-Tapered Brushwork**
  - Uses Windows `CreateSyntheticPointerDevice(PT_PEN)` for genuine live width/alpha tapering on `Watercolor` (`1.72×`), `Oil` (`1.22×`), and `Airbrush`, plus tool-less pen-back erasing
- **Bit-Exact Closed-Loop Canvas Feedback (`CopyMergedCanvas`)**
  - Captures merged layers via `Ctrl+Shift+C` native PNG clipboard (`MAE = 0.00000` up to 4K `3840×2160`) — zero screen-scaling blur
- **15× Faster Zero-Popup Color Picking (`--fast-palette`)**
  - Pastes a temporary RGBA palette scratchpad onto a top layer and samples colors via `I` (`Color Picker`) at `~123 ms/color` instead of `~1.8 s/color` modal popups
- **Gamut-Safe Inverse Alpha-Over Glazing & CIELAB Chroma Guard**
  - Compensates for Win11 Paint's sRGB alpha-over compositing without hue distortion and prevents saturated accent colors from bleeding onto muted shadows
- **10 Built-In Styles + Custom `--pass-plan` JSON + Direct Freehand API**
  - `portrait`, `oil-watercolor`, `ink-wash` (true 2-layer), `charcoal`, `pixel-art` (Bayer 4×4 + Hue Shift + `Sel-Out` at up to `400%` zoom), `cel-shading` (2-layer + Fill Tolerance), `pointillism` (Voronoi Seurat divisionism), `curl-impasto`, `vintage-photo`, `painterly`, **plus** custom JSON pass plans (`examples/custom_sumie_pass_plan.json`) and direct `MSPaintDriver` scripting
- **True Multi-Layer `.paint` Export & 32-Bit Transparent RGBA Assets**
  - Exports genuine editable multi-layer `.paint` (HEIF `ftypmif1`) project files, native transparent RGBA PNG stickers/sprites, and `chroma_key_erase()` alpha cutouts
- **Universal Auto-Calibration for Any Windows 11 PC**
  - Theme-independent (**Light Mode & Dark Mode**), **DPI-aware (`100%–200%`)**, **ultrawide & multi-monitor safe**, and **PC-speed calibrated** (auto-benchmarks stroke recall and modal latency)
- **Built-In Safety**
  - Hold **`Esc`** at any moment to cleanly abort live painting and finalize recordings; refuses to overwrite/kill an open MS Paint window unless `--force-close` is passed

---

## Requirements

- **OS:** Windows 11 (English UI recommended for UIA element names) with modern Microsoft Paint (`mspaint.exe` `11.2611+`)
- **Python:** 3.10+
- **Dependencies:** `pillow`, `numpy`, `opencv-python`
- **Optional:** `ffmpeg` on `PATH` for live MP4 capture & 60 fps speedpaint timelapses

```bash
pip install -r requirements.txt
```

---

## Quick Start

### 1. Calibrate Once for Your Display, Theme, DPI & PC Speed

Close any open MS Paint windows (or pass `--force-close`), then run:

```bash
python scripts/calibrate_mspaint.py
```

This detects your resolution, DPI scale, Windows Light/Dark theme, UI coordinates, flyouts, dialogs, `Layers` card spacing, and PC stroke-recall timing, saving them to `%LOCALAPPDATA%\MSPaintAgent\calibration.json`.

> Re-run calibration (or pass `--auto-calibrate`) whenever you switch monitors, change DPI scaling, or toggle Windows Light/Dark mode.

### 2. Preview Offline (Zero Desktop Interruption)

```bash
# Zero-reference pure-math 3D scene preview
python scripts/paint_artwork.py --world stormy-lighthouse --style oil-watercolor --simulate --output preview.png

# Reference image preview
python scripts/paint_artwork.py --input photo.jpg --style portrait --simulate --output preview.png
```

### 3. Paint Live in Microsoft Paint (+ Optional 60 fps Timelapse)

```bash
# Zero-reference Oil & Watercolor with PT_PEN taper, zero-popup palette, and editable .paint project
python scripts/paint_artwork.py --world stormy-lighthouse --style oil-watercolor \
  --bicubic-base --pen-taper --native-capture --fast-palette --auto-calibrate \
  --save-project lighthouse.paint --live --output lighthouse.png \
  --record live.mp4 --timelapse timelapse_6x.mp4 --speed 6

# Portrait from a photo (auto-sizes cleanly to your display's calibrated 1:1 workspace)
python scripts/paint_artwork.py --input portrait.jpg --style portrait \
  --native-capture --fast-palette --live --output portrait_painted.png \
  --record live.mp4 --timelapse speedpaint_12x.mp4 --speed 12

# True Pixel Art painted live at up to 400% zoom (Bayer 4x4 + Hue Shifting + Sel-Out)
python scripts/paint_artwork.py --input scene.jpg --style pixel-art \
  --width 160 --height 108 --pixel-colors 14 --live --output scene_pixel.png

# Custom artistic style via JSON pass plan (no code edits required!)
python scripts/paint_artwork.py --world grand-palace-canal \
  --pass-plan examples/custom_sumie_pass_plan.json \
  --pen-taper --native-capture --fast-palette --live --output sumie.png

# Transparent 32-bit RGBA emblem with PT_PEN taper, Ctrl+W skew & Chroma-Key Alpha Cutout
python scripts/procedural_studio.py --demo v3-emblem --output emblem_rgba.png --width 512 --height 512
```

---

## Using as an AI Agent Skill

This repository follows the standard `SKILL.md` format and works with **Google Antigravity**, **Claude Code**, **Cursor**, **Codex**, and any agent supporting `SKILL.md` folders:

```bash
# Example: clone directly into your agent's skills directory
git clone https://github.com/Afzal-Ahmed-Sahito/mspaint-agent.git
```

Place the `mspaint-agent` folder in your agent's skill root (for example `~/.gemini/config/skills/mspaint-agent` or `~/.claude/skills/mspaint-agent`).

---

## Repository Structure

```text
mspaint-agent/
├── SKILL.md                           # Agent Skill entrypoint & workflow instructions
├── README.md                          # Project overview, gallery & quickstart
├── requirements.txt                   # pillow, numpy, opencv-python
├── LICENSE                            # MIT License
├── assets/                            # Curated live MS Paint showcase gallery PNGs
├── examples/
│   └── custom_sumie_pass_plan.json    # Example custom JSON style for --pass-plan
├── references/
│   ├── win11-paint-internals.md       # UIA COM IIDs, exact brush LUTs, PT_PEN & scaling notes
│   ├── style-recipes.md               # Playbook for all 10 built-in styles + custom plans
│   └── zero-reference-studio.md       # Guide for authoring original pure-math & procedural art
└── scripts/
    ├── calibrate_mspaint.py           # Display/theme/DPI/PC-speed auto-calibrator
    ├── mspaint_driver.py              # Pure-ctypes UIA + PT_PEN + Win32 SendInput driver
    ├── paint_artwork.py               # Closed-loop CIELAB multi-style painting engine
    ├── math_worlds.py                 # Pure-math 3D scene synthesizers (6 built-in examples)
    └── procedural_studio.py           # Direct multi-layer procedural & transparent RGBA studio
```

---

## Safety & Good-to-Know Notes

- **Emergency Stop:** Hold **`Esc`** at any time during live painting to abort cleanly.
- **Don't Move the Mouse While Painting Live:** Because the engine drives real Win32 pointer/stylus events (`SendInput` / `InjectSyntheticPointerInput`), avoid interacting with the desktop while a live pass is running.
- **Open Paint Windows:** By default, scripts will refuse to kill an already-running `mspaint.exe` window so you never lose unsaved drawings. Close Paint manually or pass `--force-close`.
- **Clipboard Usage:** `CopyMergedCanvas` and `--fast-palette` use the Windows clipboard during painting; save anything important from your clipboard first.
- **Microsoft Paint Updates:** Microsoft updates `mspaint.exe` via the Microsoft Store; if a future UI update shifts buttons or flyouts, simply re-run `python scripts/calibrate_mspaint.py`.

---

## License

[MIT](./LICENSE)

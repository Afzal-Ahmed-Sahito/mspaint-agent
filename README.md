# MS Paint Agent (Windows 11)

[![CI](https://github.com/Afzal-Ahmed-Sahito/mspaint-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/Afzal-Ahmed-Sahito/mspaint-agent/actions/workflows/ci.yml)

> **Turn Windows 11 Microsoft Paint into a real-time, closed-loop, multi-layer AI & procedural art studio — with zero external UIA dependencies.**

A portable Python toolkit, **MCP server (`scripts/mcp_server.py`)**, and **AI Agent Skill (`SKILL.md`)** that drives native Windows 11 Microsoft Paint (`mspaint.exe`) with pixel-accurate brush physics, synthetic stylus pressure tapering, lossless merged-layer canvas feedback, CIELAB perceptual glazing, verifiable run stats (`.stats.json`), and 30 fps live capture exported to 60 fps speedpaint timelapses.

---

## Live Gallery (100% Painted Live Inside Windows 11 MS Paint)

Every artwork below was painted stroke-by-stroke directly inside native `mspaint.exe` using real MS Paint brushes, layers, and sliders.

### 5-Stage Live Morphing Showcase (Reproducible Pure-Math Code in `examples/metamorphic_5stage/`)
<p align="center">
  <img src="./assets/01_metamorphic_5stage.png" alt="5-Stage Live Morphing Masterpiece in Windows 11 MS Paint" width="880" />
</p>

> Reproduce all 5 aligned stages across 5 native MS Paint layers (`Sunset Over Ocean → Bioluminescent Jellyfish → Enchanted Spirit Tree → Floating Crystal Planet → The Eye of the World`) with zero external images:
> ```bash
> python examples/metamorphic_5stage/generate_stages.py --out-dir ./metamorphic_out
> python examples/metamorphic_5stage/paint_metamorphic.py --dir ./metamorphic_out --simulate  # or --live
> ```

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
- **Verifiable Run Stats (`<output>.stats.json`) & Safe Exports**
  - Every `--simulate` and `--live` run automatically writes a JSON report with exact stroke counts, layer count, duration, PSNR, and CIELAB ΔE; `.paint` project saving refuses to overwrite existing files unless `--overwrite-project` is passed
- **Zero-Dependency MCP Server (`scripts/mcp_server.py`)**
  - Pure-stdlib JSON-RPC 2.0 stdio MCP server exposing `list_capabilities`, `calibrate`, `simulate`, `paint_world`, `paint_image`, and `paint_procedural`
- **Built-In Safety**
  - Hold **`Esc`** to abort live painting and finalize recordings; refuses to touch an already-open MS Paint window unless `--force-close` is passed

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

## Using as an MCP Server

Add `scripts/mcp_server.py` (pure Python stdlib, zero extra MCP packages needed) to any MCP-compatible client (Claude Desktop, Claude Code, Cursor, Antigravity, etc.):

```json
{
  "mcpServers": {
    "mspaint-agent": {
      "command": "python",
      "args": ["/absolute/path/to/mspaint-agent/scripts/mcp_server.py"]
    }
  }
}
```

Tools exposed: `list_capabilities`, `calibrate`, `simulate`, `paint_world`, `paint_image`, `paint_procedural`.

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
├── SKILL.md                                    # Agent Skill entrypoint & workflow instructions
├── README.md                                   # Project overview, gallery & quickstart
├── requirements.txt                            # pillow, numpy, opencv-python
├── LICENSE                                     # MIT License
├── .github/workflows/ci.yml                    # Offline CI tests (Windows + Ubuntu)
├── assets/                                     # Curated live MS Paint showcase gallery PNGs
├── examples/
│   ├── custom_sumie_pass_plan.json             # Example custom JSON style for --pass-plan
│   └── metamorphic_5stage/                     # Complete 5-stage / 5-layer morphing showcase
│       ├── generate_stages.py                  # Pure-math 2x-supersampled 5-stage synthesizer
│       └── paint_metamorphic.py                # 5-layer live & offline metamorphic painter
├── references/
│   ├── win11-paint-internals.md                # UIA COM IIDs, exact brush LUTs, PT_PEN & scaling notes
│   ├── style-recipes.md                        # Playbook for all 10 built-in styles + custom plans
│   └── zero-reference-studio.md                # Guide for authoring original pure-math & procedural art
├── scripts/
│   ├── calibrate_mspaint.py                    # Display/theme/DPI/PC-speed auto-calibrator
│   ├── mcp_server.py                           # Zero-dependency stdio MCP server wrapper
│   ├── mspaint_driver.py                       # Pure-ctypes UIA + PT_PEN + Win32 SendInput driver
│   ├── paint_artwork.py                        # Closed-loop CIELAB multi-style painting engine
│   ├── math_worlds.py                          # Pure-math 3D scene synthesizers (6 built-in examples)
│   └── procedural_studio.py                    # Direct multi-layer procedural & transparent RGBA studio
└── tests/
    └── test_offline.py                         # Offline unit, math, stats & MCP integration tests
```

---

## Safety & Local Behavior (Read Before Running Live)

- **Real Mouse & Keyboard Control:** Live mode drives Win32 pointer/stylus events (`SendInput` / `InjectSyntheticPointerInput`), so avoid using the desktop while a live run is active. Hold **`Esc`** to abort — abort checks run between tool actions and inside polyline/stylus stroke loops.
- **Open MS Paint Windows (`--force-close`):** By default, scripts refuse to start if `mspaint.exe` is already running so unsaved drawings are never lost. Passing `--force-close` runs `taskkill /F /IM mspaint.exe`, which terminates **all** running Paint windows (save any open work first).
- **Project File Overwrite Guard:** Saving a `.paint` project refuses to overwrite an existing file unless `--overwrite-project` is explicitly passed.
- **Clipboard & Calibration Internals:** `CopyMergedCanvas` and `--fast-palette` use and overwrite the Windows clipboard during painting; `calibrate_mspaint.py` runs a one-time PowerShell `UIAutomationClient` inspection on the idle Paint window.
- **Full-Screen Video Capture:** `--record` captures your entire primary monitor via `ffmpeg gdigrab` at 30 fps by default (configurable up to 60 fps via `--record-fps`). Timelapses export at 60 fps (at 2×+ speed, every exported frame is drawn from real captured frames; end-hold frames clone the final reveal).
- **Microsoft Paint Updates:** Microsoft updates `mspaint.exe` via the Microsoft Store; if a future UI update shifts controls, re-run `python scripts/calibrate_mspaint.py`.

---

## License

[MIT](./LICENSE)

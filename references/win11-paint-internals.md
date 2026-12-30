# Windows 11 MS Paint Internals, Exact Physics & Scaling Notes

Empirically verified live on Windows 11 Microsoft Paint (`11.2611+`) via pure-`ctypes` probes, A/B experiments, and full live paintings.

## 1. Pure-`ctypes` `IUIAutomation` Engine (`~10–13 ms/call`, Zero Extra Pip Deps)

- **Client COM IIDs & Vtable Slots (64-bit Windows):**
  - `CLSID_CUIAutomation = {ff48dba4-60ef-4201-aa87-54103eef594e}`
  - `IID_IUIAutomation   = {30cbe57d-d9d0-452a-ab13-7ac5ac4825ee}`
  - `IID_IUIAutomationRangeValuePattern = {59213f4f-7346-49e5-b120-80555987a148}` (Client IID, not Provider) via **`GetCurrentPatternAs` (vtable slot 14)**
  - `IID_IUIAutomationTogglePattern = {94cf8058-9b8d-4ab9-8bfd-4cd0a33c8c70}` (deterministic `Transparent selection` check & toggle)
  - `IID_IUIAutomationInvokePattern = {fb377fbe-8ea6-46d5-9c73-6499642d3059}` (triggers local ONNX `Remove background`)
  - **Slider Disambiguation Rule:** Two controls share `Name="Size"` (`ControlType=50000` Button AND `ControlType=50015` Slider). Always filter with `CreateAndCondition(Name="Size", ControlType=50015)`.
  - **Latency:** Cached `SetValue` averages **`8.6–13.3 ms/call`**.
  - **Permanent Freeze Guardrail:** NEVER invoke UIA while `Edit colors` is open—it hangs `mspaint.exe`. `MSPaintDriver` enforces `_edit_colors_open = True` around every `Edit colors` call.

## 2. Exact Non-Linear Size LUTs & Empirical Brush Physics

Win11 Paint's `Size` slider maps integer indices through two exact piecewise-linear step tables (`+1, +2, +4, +8, +15 px/step`):

### Group A (`0..90` → `1..248 px`): `Brush`, `Pencil`, `Eraser`, `Natural pencil`, `Calligraphy brush/pen`
| UIA Index | `0` | `5` | `10` | `20` | `23` | `30` | `45` | `60` | `62` | `70` | `80` | `85` | `90` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rendered Width (px)** | **1** | **6** | **11** | **21** | **24** | **38** | **68** | **98** | **100** | **132** | **172** | **212** | **248** |

- `Pencil` is **not** limited to `1 px` — UIA unlocks the entire `1..248 px` range.
- `Calligraphy pen/brush` uses the same `0..90` slider; its `45°` slanted nib projects `~0.71×` vertically (`2..176 px`).

### Group B (`0..112` → `4..496 px`): `Oil`, `Watercolor`, `Crayon`, `Marker`, `Airbrush`
| UIA Index | `0` | `6` | `12` | `20` | `30` | `40` | `48` | `58` | `64` | `72` | `80` | `88` | `96` | `104` | `112` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Rendered Width (px)** | **4** | **10** | **16** | **24** | **44** | **64** | **80** | **100** | **120** | **152** | **184** | **248** | **312** | **376** | **496** |

- **Oil vs. Watercolor Bounding Width:** At identical UIA indices, `Oil` and `Watercolor` share the exact same bounding width (`4..496 px`).
- **Watercolor Pointed-Spindle Area Coverage:** Because `Watercolor` tapers to fine points at both stroke ends, its effective area-filling belly width on medium strokes is `~0.68×` its peak width. `set_effective_diameter("watercolor", d)` applies a `1.45×` boost so washes stay lush and gap-free while keeping tapered tips.
- **Intrinsic Pigment Alpha at UIA `Opacity = 100%`:** `Brush/Calligraphy/Pencil = 1.00`, `Oil = 0.84`, `Crayon = 0.78`, `Marker = 0.753`, `Watercolor = 0.58`, `Airbrush = 0.55`, `Natural pencil = 0.36`.
- **Opacity Slider (`0..100%`):** Strictly linear to `±0.2%`.
- **Compositing Color Space:** Empirically proven **gamma-encoded sRGB** (`50%` white over black = `(128, 128, 128)`), enabling exact closed-form sRGB inverse alpha-over glazing.

## 3. Lossless Capture (`CopyMergedCanvas`) vs. `ImageGrab` Benchmark

`Ctrl+Shift+C` exports a native **`"PNG"`** clipboard stream (no `Ctrl+A` needed up to `2560×1440`; automatic `Ctrl+A + Escape` fallback at 4K):

| Canvas Resolution | `ImageGrab` Time | `ImageGrab` MAE vs. Disk PNG | `CopyMergedCanvas` Time | `CopyMergedCanvas` MAE | Format |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `960×540` | `~90 ms` | `0.000` | `~189 ms` | **`0.00000`** | `PNG` |
| `1920×1080` (2× SS) | `~82 ms` | `1.449` (aliased) | `~588 ms` | **`0.00000`** | `PNG` |
| `2560×1440` (QHD) | `~104 ms` | `11.312` (severe blur) | `~958 ms` | **`0.00000`** | `PNG` |
| `3840×2160` (4K) | `~105 ms` | `11.434` (severe blur) | `~983 ms` | **`0.00000`** | `PNG` |

- **Native 32-Bit RGBA Clipboard Paste (`SetClipboardData(CF_PNG)` → `Ctrl+V`):** Preserves lossless `[0, 0, 0, 0]` transparent corners and semi-transparent interior alpha.

## 4. Synthetic `PT_PEN` Pressure-Tapered Brushwork & Pen-Back Erasing

Using pure-`ctypes` `CreateSyntheticPointerDevice(PT_PEN)` + `InjectSyntheticPointerInput` (`POINTER_INFO=96B`, `POINTER_PEN_INFO=120B`, `POINTER_TYPE_INFO=152B`):

- **100% Reliability Flags:** Start hover with `POINTER_FLAG_NEW | POINTER_FLAG_PRIMARY | POINTER_FLAG_INRANGE | POINTER_FLAG_UPDATE`, keep `POINTER_FLAG_PRIMARY` on every packet, and settle `10 ms` after leave-range.
- **Empirical Pressure Sensitivity by Brush (pressure `40 → 1024 → 40`):**
  - **`Watercolor`:** **`1.72×` width taper** + `1.12×` alpha taper
  - **`Oil`:** **`1.22×` width taper** + `1.07×` alpha taper
  - **`Airbrush`:** **`42×` spray density modulation**
  - **`Brush`, `Calligraphy`, `Crayon`, `Marker`, `Natural pencil`, `Pencil`:** Pressure-insensitive (`1.00×` width); use `INPUT_MOUSE` for fastest drawing.
- **Tool-Less Pen-Back Eraser:** Setting `penFlags = PEN_FLAG_ERASER | PEN_FLAG_INVERTED` erases live while `Brush` stays selected.
- **Broad-Wash Rule:** Skip `PT_PEN` on coarse `idx == 0` base coverage washes (where pointed tips leave gaps); enable `PT_PEN` (`min_p=340, max_p=1024`) on expressive mid/accent `Watercolor` & `Oil` passes.

## 5. Speed & Workflow Primitives

| Feature | Mechanism / Method | Empirical Benchmark |
| :--- | :--- | :--- |
| **15× Faster Color Picking** | `load_palette_scratchpad()` + `I` (`Color Picker`) | **`~123 ms/col`** (merged-layer sampling, auto-returns to Brush) vs. **`~1,867 ms/col`** for `Edit colors` — zero modal flashes |
| **Chroma-Key Alpha Cutout** | `chroma_key_erase()` (`Right-Click Eraser @ UIA Opacity=0%`) | Erases ONLY `Color 1` pixels straight to `[0, 0, 0, 0]` transparency; neighboring pixels remain untouched |
| **Anti-Aliased Cel Flatting** | `flood_fill(x, y, tolerance=22)` (`Fill Tolerance 0..100%`) | Linear fill radius; `18–25%` eliminates white AA fringes |
| **Impasto Smear** | `smear_selection(box, dest)` (`Shift+Drag` selection) | Leaves a continuous multi-color painter smear trail across the canvas |
| **Editable `.paint` Project** | `save_paint_project(path)` (`F12` Save As `#32770` → switch type to `*.paint`) | Locale-independent `EnumChildWindows` + `CB_GETLBTEXT` switches format to `*.paint` and verifies `ftyp` HEIF header; run AFTER stopping `ffmpeg` |
| **Local ONNX Cutout** | `invoke_remove_background()` (UIA `InvokePattern`) | Cuts out foreground subject locally on CPU (`~6 s`, `~180 MB` RAM) |
| **Bicubic Blur / Gradient** | `bicubic_blur_canvas(sw, sh)` (`Ctrl+W` unlinked Pixels) | Zero-banding gradients & Gaussian blur |
| **Mirror Reflection** | `copy_visible_mirror_reflection(horizon_y)` | `Ctrl+Shift+C` → `Ctrl+Shift+N` → `Ctrl+V` → Flip vertical → position below horizon |
| **200–400% Zoom Pixel Art** | `set_zoom_percent(z, settle_canvas=True)` + pixel-center `(x+0.5)*sw/w` | Waits for smooth zoom animation to settle & maps dead-center inside every zoomed pixel |

## 6. Verified Hotkeys & Permanent Guardrails

- **Verified Working Shortcuts:**
  - `Ctrl+Shift+N` (Add Layer, `~280 ms`), `Ctrl+Shift+Delete` (Delete Layer), `Ctrl+H` (Hide active layer), `Ctrl+Shift+PageUp/Down` (Move layer)
  - `Ctrl+1` (Fit to Window — resolution-independent & immune to taskbar occlusion), `Ctrl+0` (`100%` Zoom), `F12` (Save As `.paint`/PNG), `Ctrl+S` (Save), `Ctrl+W` (Resize & Skew), `Ctrl+Shift+C` (Copy Merged Canvas), `Ctrl+V` (Paste), `Ctrl+Z` / `Ctrl+Y` (Undo/Redo)
  - Single-key tools: **`P`** (`Pencil`), **`E`** (`Eraser`), **`B`** (**`Fill` Bucket — NOT Brushes**), **`I`** (`Color Picker`). Always click `select_btn` for Rectangle Select and `brushes_drop` for Brushes.
- **Display-Independent Non-Scrolling Guard & Touch-Up Sidecar:** `launch()` reserves `48 px` vertical canvas chrome margin inside your calibrated `workspace_roi` (auto-enabling `Ctrl+1` Fit-to-Window if the requested canvas is taller), snaps `1:1` dimensions within `±3 px`, and writes `<stem>.canvas_rect.json` so `attach_running()` reuses the exact `0.00 px`-error white-canvas origin during `1 px` Pencil touch-ups.
- **`1:1` Interior-Clamped `to_screen()`:** Maps linearly `sx + u*(sw-1)` and clamps strictly to `[sx+pad, sx+sw-pad-1]` without inward coordinate compression.
- **Textured Brush Stationary-Click Rule:** 7 of 9 brushes render `0 px` on a stationary click; `draw_dot()` automatically performs a centered micro-dab.
- **No `Ctrl+A` in Modals:** Clear text in `Edit colors` and `Resize` exclusively via `End + Backspace`.

## 7. Measured Scaling & Resource Footprint (Baseline Integrated-GPU Laptop)

| Stress Test | Measured Baseline | Engineering Takeaway |
| :--- | :--- | :--- |
| **Canvas Resolution Ceiling** | `960×540`: `~160 MB` • `1920×1080`: `~193 MB` • `2560×1440`: `~232 MB` • **`3840×2160` (4K)**: **`~291 MB`** | Even **4K** stays under `300 MB` RAM; always use `--native-capture` above your unscaled display workspace |
| **Layer Scaling (`1920×1080`)** | `2L=201 MB`, `4L=233 MB`, `8L=297 MB`, `12L=360 MB`, **`16L=425 MB`** (`+16 MB/layer`, constant `~282 ms` `add_layer`) | `4–12` HD layers run smoothly with constant creation latency |
| **Undo Depth Cap** | **Exact `101` consecutive strokes** | Double Windows 10's 50-step cap |
| **Stroke Speed Recall Knee** | Auto-benchmarked per PC by `calibrate_mspaint.py` (`INPUT_MOUSE` typically `0.0009–0.0022 s`; `PT_PEN` typically `0.0016–0.0025 s`) | Never hardcode ultra-fast sleeps across different PCs; let `calibration.json` pick your machine's reliable floor |

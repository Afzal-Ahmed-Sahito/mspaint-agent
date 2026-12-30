"""
Portable Auto-Calibrator for Windows 11 Microsoft Paint.
Discovers exact UI coordinates, modal dialog boxes, flyout menus, brush widths,
and opacity curves for ANY Windows 11 screen resolution and DPI scaling.

IMPORTANT: Never runs UI Automation while Edit Colors is open (which hangs Win11 Paint).
Uses UIA strictly once on the idle main window, then pure computer vision + Win32 SendInput.
"""

import argparse
import json
import subprocess
import tempfile
import time
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageGrab

from mspaint_driver import (
    MSPaintDriver,
    click,
    default_calibration_path,
    get_windows_theme,
    is_paint_running,
    mouse_down,
    mouse_move,
    mouse_up,
    press_combo,
    screen_size,
    send_vk,
    type_text,
    user32,
)

PS_UIA_INSPECT = r"""
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::RootElement
$cond = New-Object System.Windows.Automation.PropertyCondition(
    [System.Windows.Automation.AutomationElement]::ClassNameProperty, "MSPaintApp"
)
$win = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $cond)
if (-not $win) {
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Children, [System.Windows.Automation.Condition]::TrueCondition)
    foreach ($el in $all) {
        if ($el.Current.Name -like "*Paint*") { $win = $el; break }
    }
}
if (-not $win) { Write-Error "MS Paint window not found"; exit 1 }
$items = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
$out = @()
foreach ($it in $items) {
    try {
        $r = $it.Current.BoundingRectangle
        if ($r.Width -gt 0 -and $r.Height -gt 0 -and -not [double]::IsInfinity($r.X)) {
            $out += [PSCustomObject]@{
                name = $it.Current.Name
                id   = $it.Current.AutomationId
                type = $it.Current.ControlType.ProgrammaticName
                x    = [int][Math]::Round($r.X)
                y    = [int][Math]::Round($r.Y)
                w    = [int][Math]::Round($r.Width)
                h    = [int][Math]::Round($r.Height)
                cx   = [int][Math]::Round($r.X + $r.Width / 2)
                cy   = [int][Math]::Round($r.Y + $r.Height / 2)
            }
        }
    } catch {}
}
$out | ConvertTo-Json -Depth 3 -Compress
"""


def query_idle_paint_uia() -> list:
    res = subprocess.run(
        ["powershell", "-NoProfile", "-Command", PS_UIA_INSPECT],
        capture_output=True, text=True, timeout=20,
    )
    if res.returncode != 0 or not res.stdout.strip():
        raise RuntimeError(f"UIA query failed: {res.stderr}")
    data = json.loads(res.stdout)
    return data if isinstance(data, list) else [data]


def find_el(elements, name=None, auto_id=None, ctype=None, name_prefix=None):
    for el in elements:
        if auto_id and el.get("id") != auto_id:
            continue
        if name and el.get("name") != name:
            continue
        if name_prefix and not str(el.get("name", "")).startswith(name_prefix):
            continue
        if ctype and ctype not in str(el.get("type", "")):
            continue
        return el
    return None


def detect_menu_item_ys(before_rgb: np.ndarray, after_rgb: np.ndarray, x_hint: int, y_btn: int,
                        expected_count: int, dpi_scale: float = 1.0):
    """Theme-independent (Light & Dark Mode) + DPI-aware flyout row detector."""
    diff = np.mean(np.abs(after_rgb.astype(np.float32) - before_rgb.astype(np.float32)), axis=2)
    h, w = diff.shape
    pad_l = int(round(180 * dpi_scale))
    pad_r = int(round(260 * dpi_scale))
    x1 = max(0, x_hint - pad_l)
    x2 = min(w, x_hint + pad_r)
    changed = (diff[:, x1:x2] > 14).astype(np.uint8)
    num, _, stats, _ = cv2.connectedComponentsWithStats(changed)
    if num <= 1:
        raise RuntimeError("Flyout menu did not visibly appear.")
    bi = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
    mx = int(stats[bi, cv2.CC_STAT_LEFT]) + x1
    mw = int(stats[bi, cv2.CC_STAT_WIDTH])
    my_bot = int(stats[bi, cv2.CC_STAT_TOP]) + int(stats[bi, cv2.CC_STAT_HEIGHT])
    center_x = mx + mw // 2

    # Contrast against median flyout surface (works identically on Windows Light Mode AND Dark Mode!)
    y_scan_top = max(0, y_btn + int(round(10 * dpi_scale)))
    y_scan_bot = max(y_scan_top + 20, my_bot - int(round(12 * dpi_scale)))
    m_in = max(8, int(round(12 * dpi_scale)))
    roi = after_rgb[y_scan_top:y_scan_bot, mx + m_in:max(mx + m_in + 8, mx + mw - m_in)].astype(np.float32)
    bg_med = np.median(roi.reshape(-1, 3), axis=0)
    contrast = np.max(np.abs(roi - bg_med[None, None, :]), axis=2)
    row_max = contrast.max(axis=1)
    min_h = max(3, int(round(4 * dpi_scale)))
    bands = []
    in_b = False
    start = 0
    for y_rel, val in enumerate(row_max):
        if val > 38.0 and not in_b:
            start = y_rel; in_b = True
        elif val <= 38.0 and in_b:
            if y_rel - start >= min_h:
                bands.append(y_scan_top + (start + y_rel) // 2)
            in_b = False
    if in_b and len(row_max) - start >= min_h:
        bands.append(y_scan_top + (start + len(row_max)) // 2)

    # Compute uniform stride from clean interior gaps (DPI-scaled bounds) and anchor from the bottom item
    min_stride = int(round(22 * dpi_scale))
    max_stride = int(round(88 * dpi_scale))
    if len(bands) >= 2:
        diffs = [b - a for a, b in zip(bands[:-1], bands[1:]) if min_stride <= (b - a) <= max_stride]
        stride = float(np.median(diffs)) if diffs else (46.0 * dpi_scale)
        while len(bands) >= 2 and (bands[-1] - bands[-2]) < 0.78 * stride:
            bands.pop()
        last_y = float(bands[-1])
        ys = [int(round(last_y - (expected_count - 1 - i) * stride)) for i in range(expected_count)]
    else:
        raise RuntimeError(f"Detected only {len(bands)} rows in flyout (expected {expected_count}).")
    return center_x, ys


def drag_h(x1: int, y: int, x2: int, step_sleep: float = 0.004, steps: int = 9):
    mouse_move(x1, y); time.sleep(0.01)
    mouse_down(x1, y); time.sleep(0.012)
    for k in range(1, steps + 1):
        mouse_move(x1 + (x2 - x1) * k / float(steps), y)
        time.sleep(step_sleep)
    mouse_up(x2, y); time.sleep(0.02)


def run_calibration(out_path: Path, force_close: bool = False):
    sw, sh = screen_size()
    theme = get_windows_theme()
    print(f"[Calibrate] Display physical resolution: {sw}x{sh} (theme={theme})")

    if is_paint_running():
        if not force_close:
            raise RuntimeError(
                "Microsoft Paint is already running. Save and close it first, or re-run with --force-close."
            )
        subprocess.run(["taskkill", "/F", "/IM", "mspaint.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(0.50)

    tmp_dir = Path(tempfile.mkdtemp(prefix="mspaint_cal_"))
    blank_png = tmp_dir / "cal_blank.png"
    cw_init, ch_init = 420, min(520, max(360, int(sh * 0.62)))
    Image.new("RGB", (cw_init, ch_init), (255, 255, 255)).save(blank_png)

    subprocess.Popen(["mspaint.exe", str(blank_png)])
    time.sleep(2.4)

    # Find, move to primary monitor, and maximize actual mspaint.exe window
    finder = MSPaintDriver(calibration={"screen_w": sw, "screen_h": sh})
    hwnd = finder._find_paint_window(timeout=10.0)
    if not hwnd:
        raise RuntimeError("Could not launch MS Paint.")
    finder.hwnd = hwnd
    finder._move_to_primary_monitor_and_maximize()
    time.sleep(1.0)
    dpi_scale = round(finder._dpi_scale(), 3)
    print(f"[Calibrate] Paint window DPI scale: {dpi_scale}x")

    # 1. Single UIA pass on IDLE main window
    els = query_idle_paint_uia()
    print(f"[Calibrate] UIA discovered {len(els)} elements on idle Paint window.")

    def req_xy(desc, **kw):
        e = find_el(els, **kw)
        if not e:
            raise RuntimeError(f"Could not find UI element: {desc} ({kw})")
        return [e["cx"], e["cy"]], e

    pencil_xy, _ = req_xy("Pencil", auto_id="PencilTool")
    fill_xy, _ = req_xy("Fill", name="Fill", ctype="Button")
    text_xy, _ = req_xy("Text", name="Text", ctype="Button")
    eraser_xy, _ = req_xy("Eraser", auto_id="EraserTool")
    picker_xy, _ = req_xy("Color picker", name="Color picker", ctype="Button")
    _, brushes_el = req_xy("Brushes", auto_id="BrushesSplitButton")
    # Click lower drop arrow of Brushes split button
    brushes_drop_xy = [brushes_el["cx"], brushes_el["y"] + int(brushes_el["h"] * 0.82)]

    edit_colors_xy, _ = req_xy("Edit colors", name="Edit colors", ctype="Button")
    layers_el = find_el(els, name="Layers", ctype="Group") or find_el(els, name="Layers", ctype="Button")
    layers_xy = [layers_el["cx"], layers_el["cy"] - 10] if layers_el else [edit_colors_xy[0] + 130, edit_colors_xy[1]]
    fit_xy, _ = req_xy("Fit to window", name="Fit to window", ctype="Button")
    c1_xy, _ = req_xy("Color 1", name_prefix="Color 1", ctype="RadioButton")
    c2_xy, _ = req_xy("Color 2", name_prefix="Color 2", ctype="RadioButton")
    s_out_xy, _ = req_xy("Shape outline", name="Shape outline", ctype="Button")
    s_fill_xy, _ = req_xy("Shape fill", name="Shape fill", ctype="Button")

    # Selection, Flip, Rotate, and Zoom ComboBox (display-independent!)
    sel_el = find_el(els, name="Select", ctype="RadioButton") or find_el(els, name="Selection", ctype="Group")
    select_btn_xy = [sel_el["cx"], sel_el["y"] + int(sel_el["h"] * 0.28)] if sel_el else [int(37 * dpi_scale), pencil_xy[1]]
    select_drop_xy = [sel_el["cx"], sel_el["y"] + int(sel_el["h"] * 0.84)] if sel_el else [int(37 * dpi_scale), eraser_xy[1]]
    flip_el = find_el(els, auto_id="Flip") or find_el(els, name="Flip", ctype="Button")
    flip_xy = [flip_el["cx"], flip_el["cy"]] if flip_el else [int(154 * dpi_scale), eraser_xy[1]]
    rot_el = find_el(els, auto_id="RotateDropdown") or find_el(els, name="Rotate", ctype="Button")
    rotate_xy = [rot_el["cx"], rot_el["cy"]] if rot_el else [int(154 * dpi_scale), pencil_xy[1]]
    zoom_el = find_el(els, auto_id="ZoomValuesComboBox") or find_el(els, name="Zoom", ctype="ComboBox")
    zoom_xy = [zoom_el["cx"], zoom_el["cy"]] if zoom_el else [fit_xy[0] + int(72 * dpi_scale), fit_xy[1]]

    # Shapes
    shape_map = {}
    for key, sname in [
        ("line", "Line"), ("curve", "Curve"), ("oval", "Oval"), ("rect", "Rectangle"),
        ("round_rect", "Rounded rectangle"), ("polygon", "Polygon"),
        ("triangle", "Triangle"), ("star5", "Five-point star"),
    ]:
        e = find_el(els, name=sname, ctype="Button") or find_el(els, name=sname)
        if e:
            shape_map[key] = [e["cx"], e["cy"]]

    # Ribbon standard + custom color swatches
    row1_names = ["Black", "Gray", "Dark red", "Red", "Orange", "Yellow", "Green", "Turquoise", "Indigo", "Purple"]
    swatch_xs = []
    row1_y = c1_xy[1]
    for nm in row1_names:
        e = find_el(els, name=nm, ctype="ListItem")
        if e:
            swatch_xs.append(e["cx"])
            row1_y = e["cy"]
    white_el = find_el(els, name="White", ctype="ListItem")
    row2_y = white_el["cy"] if white_el else row1_y + 24
    custom_y = row2_y + (row2_y - row1_y)

    # Sliders & workspace bounds
    _, size_el = req_xy("Size slider", name="Size", ctype="Slider")
    _, op_el = req_xy("Opacity slider", name="Opacity", ctype="Slider")
    scroll_el = find_el(els, auto_id="scrollViewer")
    ws_x1 = op_el["x"] + op_el["w"] + 8
    ws_y1 = scroll_el["y"] if scroll_el else brushes_el["y"] + brushes_el["h"] + 35
    ws_x2 = sw - 20
    ws_y2 = (scroll_el["y"] + scroll_el["h"]) if scroll_el else sh - 38

    # 2. Probe Brushes dropdown by image diff + theme-independent contrast detection (no UIA!)
    before = np.array(ImageGrab.grab())
    click(*brushes_drop_xy, pause=0.28)
    after = np.array(ImageGrab.grab())
    bm_x, bm_ys = detect_menu_item_ys(before, after, brushes_drop_xy[0], brushes_drop_xy[1], 9, dpi_scale=dpi_scale)
    click(bm_x, bm_ys[0], pause=0.18)  # Select Standard Brush to close menu
    print(f"[Calibrate] Brushes menu x={bm_x}, ys={bm_ys}")

    # 3. Probe Shape Outline & Shape Fill dropdowns
    click(*shape_map["oval"], pause=0.18)
    before = np.array(ImageGrab.grab())
    click(*s_out_xy, pause=0.28)
    after = np.array(ImageGrab.grab())
    sm_x, out_ys = detect_menu_item_ys(before, after, s_out_xy[0], s_out_xy[1], 7, dpi_scale=dpi_scale)
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.18)

    before = np.array(ImageGrab.grab())
    click(*s_fill_xy, pause=0.28)
    after = np.array(ImageGrab.grab())
    _, fill_ys = detect_menu_item_ys(before, after, s_fill_xy[0], s_fill_xy[1], 7, dpi_scale=dpi_scale)
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.20)
    print(f"[Calibrate] Shape menus x={sm_x}, outline_ys={out_ys}, fill_ys={fill_ys}")

    # 3B. Probe Flip dropdown (2 items: Flip vertical, Flip horizontal)
    before = np.array(ImageGrab.grab())
    click(*flip_xy, pause=0.28)
    after = np.array(ImageGrab.grab())
    try:
        fm_x, fm_ys = detect_menu_item_ys(before, after, flip_xy[0], flip_xy[1], 2, dpi_scale=dpi_scale)
        flip_menu_cal = {"vertical": [fm_x, fm_ys[0]], "horizontal": [fm_x, fm_ys[1]]}
    except Exception:
        flip_menu_cal = {"vertical": [flip_xy[0] - int(35 * dpi_scale), flip_xy[1] + int(40 * dpi_scale)],
                         "horizontal": [flip_xy[0] - int(35 * dpi_scale), flip_xy[1] + int(84 * dpi_scale)]}
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.18)
    print(f"[Calibrate] Flip menu: {flip_menu_cal}")

    # 3C. Probe Selection dropdown -> Transparent selection (via UIA name lookup, fallback to CV menu scan)
    before = np.array(ImageGrab.grab())
    click(*select_drop_xy, pause=0.30)
    after = np.array(ImageGrab.grab())
    transparent_sel_xy = None
    try:
        sel_els = query_idle_paint_uia()
        ts_el = find_el(sel_els, name="Transparent selection")
        if ts_el:
            transparent_sel_xy = [ts_el["cx"], ts_el["cy"]]
    except Exception:
        pass
    if transparent_sel_xy is None:
        try:
            sel_m_x, sel_m_ys = detect_menu_item_ys(before, after, select_drop_xy[0], select_drop_xy[1], 5, dpi_scale=dpi_scale)
            transparent_sel_xy = [sel_m_x, sel_m_ys[-1]]
        except Exception:
            transparent_sel_xy = [select_drop_xy[0] + int(58 * dpi_scale), select_drop_xy[1] + int(172 * dpi_scale)]
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.18)
    print(f"[Calibrate] Transparent selection item: {transparent_sel_xy}")

    # 3D. Probe Ctrl+W Resize and Skew modal via CV (Pixels radio, blue Link toggle, Horiz/Vert boxes, blue OK)
    before_rs = np.array(ImageGrab.grab())
    press_combo(0x11, 0x57)  # Ctrl+W
    time.sleep(0.55)
    after_rs = np.array(ImageGrab.grab())
    diff_rs = np.mean(np.abs(after_rs.astype(np.float32) - before_rs.astype(np.float32)), axis=2)
    rs_mask = (diff_rs > 12).astype(np.uint8)
    n_rs, _, st_rs, _ = cv2.connectedComponentsWithStats(rs_mask)
    if n_rs > 1:
        bi = 1 + int(np.argmax(st_rs[1:, cv2.CC_STAT_AREA]))
        rx, ry, rw, rh = int(st_rs[bi, 0]), int(st_rs[bi, 1]), int(st_rs[bi, 2]), int(st_rs[bi, 3])
        # Find theme-independent accent components inside dialog: upper radio dot (Percentage), mid Link btn, bottom OK btn
        dlg_roi = after_rs[ry:ry + rh, rx:rx + rw]
        cmax = dlg_roi.max(axis=2)
        cmin = dlg_roi.min(axis=2)
        accent_m = (((cmax.astype(np.int16) - cmin.astype(np.int16)) >= 42) & (cmax >= 105)).astype(np.uint8)
        nb, _, stb, ctb = cv2.connectedComponentsWithStats(accent_m)
        accents = []
        for idx_b in range(1, nb):
            if stb[idx_b, cv2.CC_STAT_AREA] >= 120:
                accents.append((int(ry + ctb[idx_b][1]), int(rx + ctb[idx_b][0]), int(stb[idx_b, cv2.CC_STAT_WIDTH]), int(stb[idx_b, cv2.CC_STAT_AREA])))
        accents.sort(key=lambda t: t[0])
        if len(accents) >= 3:
            pct_y, pct_x = accents[0][0], accents[0][1]
            link_y, link_x = accents[1][0], accents[1][1]
            ok_rs_y, ok_rs_x = accents[-1][0], accents[-1][1]
            skew_y = int(round(link_y + (ok_rs_y - link_y) * 0.59))
            resize_dlg_cal = {
                "pixels_radio": [int(rx + rw * 0.54), pct_y],
                "link_btn": [link_x, link_y],
                "horiz_box": [int(link_x - rw * 0.22), link_y],
                "vert_box": [int(link_x + rw * 0.22), link_y],
                "skew_horiz_box": [int(link_x - rw * 0.22), skew_y],
                "skew_vert_box": [int(link_x + rw * 0.22), skew_y],
                "ok_btn": [ok_rs_x, ok_rs_y],
            }
        else:
            resize_dlg_cal = {
                "pixels_radio": [int(rx + rw * 0.54), int(ry + rh * 0.22)],
                "link_btn": [int(rx + rw * 0.50), int(ry + rh * 0.37)],
                "horiz_box": [int(rx + rw * 0.28), int(ry + rh * 0.37)],
                "vert_box": [int(rx + rw * 0.72), int(ry + rh * 0.37)],
                "skew_horiz_box": [int(rx + rw * 0.28), int(ry + rh * 0.65)],
                "skew_vert_box": [int(rx + rw * 0.72), int(ry + rh * 0.65)],
                "ok_btn": [int(rx + rw * 0.30), int(ry + rh * 0.85)],
            }
    else:
        resize_dlg_cal = {
            "pixels_radio": [int(sw * 0.518), int(sh * 0.375)],
            "link_btn": [int(sw * 0.500), int(sh * 0.471)],
            "horiz_box": [int(sw * 0.443), int(sh * 0.471)],
            "vert_box": [int(sw * 0.556), int(sh * 0.471)],
            "skew_horiz_box": [int(sw * 0.443), int(sh * 0.635)],
            "skew_vert_box": [int(sw * 0.556), int(sh * 0.635)],
            "ok_btn": [int(sw * 0.450), int(sh * 0.750)],
        }
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.20)
    print(f"[Calibrate] Resize dialog: {resize_dlg_cal}")

    # 4. Probe Edit Colors modal via before/after diff + theme-independent contrast (Light/Dark + Ultrawide safe!)
    before_ec = np.array(ImageGrab.grab())
    t_ec_click = time.perf_counter()
    click(*edit_colors_xy, pause=0.06)
    ec_img = None
    ok_x = ok_y = None
    ex = ey = ew = eh = None
    modal_open_ms = 280.0
    t_ec = time.time()
    while time.time() - t_ec < 2.5:
        ec_img = np.array(ImageGrab.grab())
        diff_ec = np.mean(np.abs(ec_img.astype(np.float32) - before_ec.astype(np.float32)), axis=2)
        ec_mask = (diff_ec > 12).astype(np.uint8)
        n_ec, _, st_ec, _ = cv2.connectedComponentsWithStats(ec_mask)
        if n_ec > 1:
            bi_ec = 1 + int(np.argmax(st_ec[1:, cv2.CC_STAT_AREA]))
            if int(st_ec[bi_ec, cv2.CC_STAT_AREA]) > int(35000 * dpi_scale * dpi_scale):
                ex = int(st_ec[bi_ec, cv2.CC_STAT_LEFT])
                ey = int(st_ec[bi_ec, cv2.CC_STAT_TOP])
                ew = int(st_ec[bi_ec, cv2.CC_STAT_WIDTH])
                eh = int(st_ec[bi_ec, cv2.CC_STAT_HEIGHT])
                # Search lower 28% of dialog for theme-independent accented OK button
                y_ok0 = ey + int(eh * 0.72)
                x_ok0 = ex
                sub_ok = ec_img[y_ok0:ey + eh, x_ok0:ex + int(ew * 0.65)]
                cmax = sub_ok.max(axis=2)
                cmin = sub_ok.min(axis=2)
                ok_mask = (((cmax.astype(np.int16) - cmin.astype(np.int16)) >= 42) & (cmax >= 105)).astype(np.uint8)
                n_ok, _, st_ok, ct_ok = cv2.connectedComponentsWithStats(ok_mask)
                best_area = 0
                min_ok_area = int(380 * dpi_scale * dpi_scale)
                for idx_o in range(1, n_ok):
                    ow = int(st_ok[idx_o, cv2.CC_STAT_WIDTH])
                    oh = int(st_ok[idx_o, cv2.CC_STAT_HEIGHT])
                    oa = int(st_ok[idx_o, cv2.CC_STAT_AREA])
                    if oa >= min_ok_area and ow >= max(40, int(oh * 2.2)) and oa > best_area:
                        best_area = oa
                        ok_x = int(x_ok0 + ct_ok[idx_o][0])
                        ok_y = int(y_ok0 + ct_ok[idx_o][1])
                if ok_x is not None:
                    modal_open_ms = (time.perf_counter() - t_ec_click) * 1000.0
                    break
        time.sleep(0.06)
    if ok_x is None or ex is None:
        send_vk(0x1B, True); send_vk(0x1B, False)
        raise RuntimeError("Could not detect Edit Colors modal / accented OK button.")

    # Locate Hex input box (#RRGGBB) strictly inside modal upper-right using contrast against modal surface
    # (100% immune to ultrawide monitors AND works identically in Light Mode and Dark Mode!)
    modal_roi = ec_img[ey:ey + eh, ex:ex + ew].astype(np.float32)
    modal_bg = np.median(modal_roi.reshape(-1, 3), axis=0)
    hx1, hx2 = ex + int(ew * 0.60), ex + int(ew * 0.94)
    hy1, hy2 = ey + int(eh * 0.08), ey + int(eh * 0.24)
    hx = (hx1 + hx2) // 2
    hy = (hy1 + hy2) // 2
    roi_h = ec_img[hy1:hy2, hx1:hx2].astype(np.float32)
    contrast_h = np.max(np.abs(roi_h - modal_bg[None, None, :]), axis=2)
    hys, hxs = np.where(contrast_h > 45.0)
    if len(hxs):
        hx = int(hx1 + np.median(hxs))
        hy = int(hy1 + np.median(hys))
    send_vk(0x1B, True); time.sleep(0.02); send_vk(0x1B, False); time.sleep(0.25)
    print(f"[Calibrate] Edit Colors modal=({ex},{ey},{ew}x{eh}) hex=({hx},{hy}), OK=({ok_x},{ok_y}), open={modal_open_ms:.0f}ms")

    # 5. Probe Layers sidebar '+' button & exact card_step_y via UIA after adding a temp layer (Ctrl+Shift+N)
    before_l = np.array(ImageGrab.grab())
    click(*layers_xy, pause=0.35)
    after_l = np.array(ImageGrab.grab())
    lx_start = int(sw * 0.85)
    diff_l = np.mean(np.abs(after_l[ws_y1:ws_y2, lx_start:].astype(np.float32) - before_l[ws_y1:ws_y2, lx_start:].astype(np.float32)), axis=2)
    lys, lxs = np.where(diff_l > 12)
    if len(lxs):
        l_panel_cx = int(lx_start + (lxs.min() + lxs.max()) // 2)
        l_add_y = int(ws_y1 + lys.min() + 30)
        l_card0_y = int(ws_y1 + lys.min() + 100)
    else:
        l_panel_cx, l_add_y, l_card0_y = sw - 66, ws_y1 + 35, ws_y1 + 105
    l_card_step = int(round(94 * dpi_scale))
    try:
        # Add 1 temporary layer via Ctrl+Shift+N and measure exact card stride via UIA!
        send_vk(0x11, True); send_vk(0x10, True); send_vk(0x4E, True); time.sleep(0.025)
        send_vk(0x4E, False); send_vk(0x10, False); send_vk(0x11, False); time.sleep(0.40)
        l_els = query_idle_paint_uia()
        c_top = find_el(l_els, name="Layer 2", ctype="ListItem")
        c_bot = find_el(l_els, name="Layer 1", ctype="ListItem")
        if c_top and c_bot and c_bot["cy"] > c_top["cy"]:
            l_panel_cx = c_top["cx"]
            l_card0_y = c_top["cy"]
            l_card_step = int(c_bot["cy"] - c_top["cy"])
        # Delete the temporary Layer 2 via Ctrl+Shift+Delete
        send_vk(0x11, True); send_vk(0x10, True); send_vk(0x2E, True); time.sleep(0.025)
        send_vk(0x2E, False); send_vk(0x10, False); send_vk(0x11, False); time.sleep(0.30)
    except Exception:
        pass
    click(*layers_xy, pause=0.30)  # Close Layers panel
    print(f"[Calibrate] Layers panel add=({l_panel_cx},{l_add_y}), card0_y={l_card0_y}, card_step_y={l_card_step}")

    # 6. Build provisional calibration & empirically measure Size, Opacity & PC Stroke Speed!
    max_nonscroll_w = max(320, (ws_x2 - ws_x1) - int(round(180 * dpi_scale)))
    max_nonscroll_h = max(320, (ws_y2 - ws_y1) - int(round(48 * dpi_scale)))
    cal = {
        "screen_w": sw,
        "screen_h": sh,
        "dpi_scale": dpi_scale,
        "theme": theme,
        "recommended_max_canvas": [max_nonscroll_w, max_nonscroll_h],
        "tools": {
            "pencil": pencil_xy,
            "fill": fill_xy,
            "text": text_xy,
            "eraser": eraser_xy,
            "color_picker": picker_xy,
            "brushes_drop": brushes_drop_xy,
            "edit_colors": edit_colors_xy,
            "layers_btn": layers_xy,
            "fit_to_window": fit_xy,
            "color1": c1_xy,
            "color2": c2_xy,
            "shape_outline_btn": s_out_xy,
            "shape_fill_btn": s_fill_xy,
            "select_btn": select_btn_xy,
            "select_drop": select_drop_xy,
            "transparent_select_item": transparent_sel_xy,
            "flip_btn": flip_xy,
            "rotate_btn": rotate_xy,
            "zoom_combo": zoom_xy,
        },
        "flip_menu": flip_menu_cal,
        "resize_dialog": resize_dlg_cal,
        "shapes": shape_map,
        "ribbon_swatches": {
            "xs": swatch_xs,
            "row1_y": row1_y,
            "row2_y": row2_y,
            "custom_y": custom_y,
        },
        "edit_colors_dialog": {
            "hex_box": [hx, hy],
            "ok_btn": [ok_x, ok_y],
        },
        "brushes_menu": {
            "x": bm_x,
            "ys": bm_ys,
        },
        "shape_menus": {
            "x": sm_x,
            "outline_ys": out_ys,
            "fill_ys": fill_ys,
        },
        "layers_panel": {
            "add_btn": [l_panel_cx, l_add_y],
            "card0_xy": [l_panel_cx, l_card0_y],
            "card_step_y": l_card_step,
        },
        "sliders": {
            "size_x": size_el["cx"],
            "opacity_x": op_el["cx"],
            "opacity_top_y": op_el["y"] + 14,
            "opacity_span_y": max(120, op_el["h"] - 24),
            "brush_size_map": {},
            "pencil_size_map": {"1": size_el["y"] + size_el["h"] - 5},
        },
        "workspace_roi": [ws_x1, ws_y1, ws_x2, ws_y2],
    }

    drv = MSPaintDriver(calibration=cal)
    drv.hwnd = hwnd
    drv.canvas_w, drv.canvas_h = cw_init, ch_init
    drv.detect_canvas_rect()

    # Empirically calibrate Brush sizes along bottom 40% + extrapolate large wash sizes (54..180px)
    drv.select_brush("brush")
    drv.set_opacity(1.0)
    ok_col = drv.set_color(200, 40, 40)
    print(f"[Calibrate] Hex color verification ok={ok_col}")

    s_bot = size_el["y"] + size_el["h"] - 5
    s_span = size_el["h"]
    sample_fracs = [0.00, 0.04, 0.09, 0.14, 0.20, 0.26, 0.32, 0.38]
    size_map = {
        "180": int(round(s_bot - 0.88 * s_span)),
        "140": int(round(s_bot - 0.78 * s_span)),
        "112": int(round(s_bot - 0.65 * s_span)),
        "100": int(round(s_bot - 0.52 * s_span)),
        "84":  int(round(s_bot - 0.48 * s_span)),
        "54":  int(round(s_bot - 0.43 * s_span)),
    }
    for idx, frac in enumerate(sample_fracs):
        sy = int(round(s_bot - frac * s_span))
        click(size_el["cx"], sy, pause=0.05)
        y_c = 24 + idx * 42
        if y_c < ch_init - 24:
            p1 = drv.to_screen(20, y_c)
            p2 = drv.to_screen(160, y_c)
            drag_h(int(round(p1[0])), int(round(p1[1])), int(round(p2[0])))

    # Calibrate Opacity slider linear fit on right half
    drv.set_color(30, 80, 210)
    click(size_el["cx"], int(round(s_bot - 0.16 * s_span)), pause=0.05)
    op_top = op_el["y"] + 10
    op_bot = op_el["y"] + op_el["h"] - 18
    op_ys_test = [int(round(op_top + f * (op_bot - op_top))) for f in [0.02, 0.20, 0.45, 0.70, 0.90]]
    for idx, oy in enumerate(op_ys_test):
        click(op_el["cx"], oy, pause=0.05)
        y_c = 30 + idx * 55
        if y_c < ch_init - 24:
            p1 = drv.to_screen(210, y_c)
            p2 = drv.to_screen(370, y_c)
            drag_h(int(round(p1[0])), int(round(p1[1])), int(round(p2[0])))

    time.sleep(0.15)
    snap = drv.grab_canvas()

    for idx, frac in enumerate(sample_fracs):
        sy = int(round(s_bot - frac * s_span))
        y0 = 24 + idx * 42
        if y0 < snap.shape[0] - 24:
            col = snap[max(0, y0 - 24):min(snap.shape[0], y0 + 24), 90]
            nw = np.where(col[:, 1] < 235)[0]
            if len(nw):
                w_px = int(nw[-1] - nw[0] + 1)
                size_map[str(w_px)] = sy
    cal["sliders"]["brush_size_map"] = size_map
    print(f"[Calibrate] Measured brush widths (px -> slider_y): {size_map}")

    # Fit linear opacity_y -> alpha
    pts_y, pts_a = [], []
    for idx, oy in enumerate(op_ys_test):
        y0 = 30 + idx * 55
        if y0 < snap.shape[0] - 20:
            col = snap[max(0, y0 - 14):min(snap.shape[0], y0 + 14), 290]
            nw = np.where(col[:, 0] < 250)[0]
            if len(nw):
                mid_r = float(col[nw[len(nw) // 2], 0])
                alpha = (255.0 - mid_r) / (255.0 - 30.0)
                if 0.05 < alpha < 0.98:
                    pts_y.append(oy)
                    pts_a.append(alpha)
    if len(pts_y) >= 2:
        slope, intercept = np.polyfit(pts_a, pts_y, 1)  # oy = slope * alpha + intercept
        cal["sliders"]["opacity_top_y"] = int(round(slope * 1.0 + intercept))
        cal["sliders"]["opacity_span_y"] = int(round(-slope))
        print(f"[Calibrate] Fitted opacity curve: top_y={cal['sliders']['opacity_top_y']}, span_y={cal['sliders']['opacity_span_y']}")

    # 7. Benchmark PC stroke-recall speed knee (automatically adapts step_sleep to CPU/GPU speed!)
    drv.select_pencil(force=True)
    drv.set_diameter(1, tool="pencil")
    drv.set_opacity(1.0)
    drv.set_color(10, 10, 10)
    speed_candidates = [0.0008, 0.0012, 0.0018, 0.0025]
    best_sleep = 0.0012
    bench_y0 = min(ch_init - 48, max(260, ch_init - 56))
    for s_idx, cand_sleep in enumerate(speed_candidates):
        y_line = bench_y0 + s_idx * 10
        if y_line < ch_init - 8:
            p1 = drv.to_screen(210, y_line)
            p2 = drv.to_screen(350, y_line)
            drag_h(int(round(p1[0])), int(round(p1[1])), int(round(p2[0])), step_sleep=cand_sleep, steps=28)
    time.sleep(0.12)
    snap_spd = drv.grab_canvas()
    recalls = {}
    for s_idx, cand_sleep in enumerate(speed_candidates):
        y_line = bench_y0 + s_idx * 10
        if y_line < snap_spd.shape[0] - 4:
            band = snap_spd[max(0, y_line - 2):min(snap_spd.shape[0], y_line + 3), 214:346]
            dark_cols = np.any(band.mean(axis=2) < 120, axis=0)
            recalls[cand_sleep] = float(np.mean(dark_cols))
    for cand_sleep in speed_candidates:
        if recalls.get(cand_sleep, 0.0) >= 0.96:
            best_sleep = max(0.0009, cand_sleep)
            break
    else:
        best_sleep = 0.0022
    timing_scale = round(max(0.85, min(2.2, modal_open_ms / 280.0)), 2)
    cal["timing"] = {
        "step_sleep": round(best_sleep, 4),
        "pen_step_sleep": round(max(0.0016, best_sleep * 1.45), 4),
        "timing_scale": timing_scale,
        "modal_open_ms": round(modal_open_ms, 1),
        "stroke_recalls": {str(k): round(v, 3) for k, v in recalls.items()},
    }
    print(f"[Calibrate] PC speed profile: step_sleep={cal['timing']['step_sleep']}s, timing_scale={timing_scale}x, recalls={cal['timing']['stroke_recalls']}")

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(cal, indent=2), encoding="utf-8")
    print(f"[Calibrate] Saved calibration -> {out_path}")
    subprocess.run(["taskkill", "/F", "/IM", "mspaint.exe"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Auto-calibrate Windows 11 MS Paint UI & PC speed for the current display.")
    ap.add_argument("--out", default=str(default_calibration_path()), help="Output JSON calibration path.")
    ap.add_argument("--force-close", action="store_true", help="Automatically close an already-running MS Paint window.")
    args = ap.parse_args()
    run_calibration(Path(args.out), force_close=args.force_close)

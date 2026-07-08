#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Interactive geometry setup for wind-tunnel dust-pile experiments.

The image-processing pipeline needs a fixed geometric reference before the pile
outline can be measured. This script prepares that reference for every
experiment listed in the Excel sheet.

For each experiment it:
    1. Loads the checkerboard image listed in the Excel file.
    2. Computes the perspective calibration from four clicked checkerboard points.
    3. Uses the last TIFF frame as the empty-pipe reference.
    4. Fits the pipe circle from three clicked points on the pipe.
    5. Records left/right pile-base contact points on the first and last frames.
    6. Saves the resulting geometry JSON files under results_<experiment>/geometry/.

No pile metrics are calculated here. Run this once before running the batch
analysis script.
"""

import cv2
import numpy as np
import os
import glob
import shutil
import json
import datetime

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


# Geometry setup only: this file saves calibration and pipe-reference JSON files.

# ============================================================================
# CONFIGURATION — same style as v14
# ============================================================================
EXPERIMENT_EXCEL = os.environ.get("EXPERIMENT_EXCEL", r"E:\Ioannidou_Camera_recordings\Camera\excels\allexpbiochar2.xlsx")
BASE_OUT_DIR     = os.environ.get("BASE_OUT_DIR", r"E:\Ioannidou_Camera_recordings\Camera\Processed")

TIFF_PATTERN = "??????.tiff"
ROI = None

SQUARE_SIZE_MM = 5.0
ANALYSIS_ZONE_FRACTION = 1.09


# ============================================================================
# MATERIAL PROPERTIES — same as v14, stored in geometry_config.json
# ============================================================================
MATERIAL_PROPERTIES = {
    'cao': {
        'name':                   'Calcium Oxide (CaO)',
        'particle_density_kg_m3': 3340,
        'particle_diameter_um':   12.92,
    },
    'biochar': {
        'name':                   'Biochar',
        'particle_density_kg_m3': 1550,
        'particle_diameter_um':   35.83,
    },
    'flour': {
        'name':                   'Plain Flour',
        'particle_density_kg_m3': 1470,
        'particle_diameter_um':   57.04,
    },
}


# ============================================================================
# EXCEL EXPERIMENT LOADER — copied from v14 logic
# ============================================================================
def load_experiments(excel_path):
    """
    Required columns:
        folder_path
        checkerboard_image

    Optional columns:
        experiment_id
        material
        initial_mass_g
        ramp_duration_s
        max_frequency_hz
        pipe_diameter_mm

    The pipe reference image is the LAST TIFF in each folder automatically.
    """
    if not os.path.isfile(excel_path):
        raise FileNotFoundError(f"Experiment Excel not found: {excel_path}")

    df = pd.read_excel(excel_path, dtype=str)
    df.columns = (df.columns
                  .str.strip()
                  .str.lower()
                  .str.replace(' ', '_', regex=False))

    required = {'folder_path', 'checkerboard_image'}
    missing  = required - set(df.columns)
    if missing:
        raise ValueError(f"Excel is missing required column(s): {missing}\n"
                         f"Found columns: {list(df.columns)}")

    df = df.dropna(subset=['folder_path'], how='any')
    df = df[df['folder_path'].str.strip() != '']

    tiff_folders = {}
    metadata     = {}

    def _float(val):
        try:
            s = val.strip() if isinstance(val, str) else ''
            return float(s) if s else None
        except (ValueError, AttributeError):
            return None

    def _str(val, default='—'):
        s = val.strip() if isinstance(val, str) else ''
        return s if s else default

    for _, row in df.iterrows():
        folder = row['folder_path'].strip()

        if not os.path.isdir(folder):
            print(f"  WARNING: folder not found — skipping: {folder}")
            continue

        tiffs = sorted(glob.glob(os.path.join(folder, TIFF_PATTERN)))
        if not tiffs:
            tiffs = sorted(glob.glob(os.path.join(folder, "*.tiff")) +
                           glob.glob(os.path.join(folder, "*.tif")))
        if not tiffs:
            print(f"  WARNING: no TIFFs found in {folder} — skipping.")
            continue
        pipe_ref = tiffs[-1]
        tiff_folders[folder] = pipe_ref

        cb = _str(row.get('checkerboard_image', ''), default='')
        if not cb or cb == '—':
            print(f"  WARNING: checkerboard_image blank — skipping: {folder}")
            continue
        if not os.path.isfile(cb):
            print(f"  WARNING: checkerboard_image not found — skipping: {cb}")
            continue

        mat_key   = _str(row.get('material', ''), default='').lower()
        mat_props = MATERIAL_PROPERTIES.get(mat_key, {})
        density   = mat_props.get('particle_density_kg_m3', None)
        diameter  = mat_props.get('particle_diameter_um',   None)

        exp_id = _str(row.get('experiment_id', ''), default='')
        if exp_id == '—' or not exp_id:
            exp_id = os.path.basename(os.path.normpath(folder))

        metadata[folder] = {
            'experiment_id':          exp_id,
            'checkerboard_image':     cb,
            'material':               mat_key if mat_key else '—',
            'initial_mass_g':         _float(row.get('initial_mass_g', '')),
            'ramp_duration_s':        _float(row.get('ramp_duration_s', '')),
            'max_frequency_hz':       _float(row.get('max_frequency_hz', '')),
            'pipe_diameter_mm':       _float(row.get('pipe_diameter_mm', '')),
            'particle_density_kg_m3': density,
            'particle_diameter_um':   diameter,
        }

        print(f"  Folder      : {os.path.basename(folder)}")
        print(f"  Exp ID      : {exp_id}")
        print(f"  Pipe ref    : {os.path.basename(pipe_ref)}")
        print(f"  Cal file    : {cb}")
        m = metadata[folder]
        print(f"  Material    : {m['material']}  |  "
              f"rho={m['particle_density_kg_m3']} kg/m3  |  "
              f"d={m['particle_diameter_um']} um")
        print(f"  Initial mass: {m['initial_mass_g']} g  |  "
              f"Pipe D: {m['pipe_diameter_mm']} mm")
        print(f"  Ramp        : {m['ramp_duration_s']} s  ->  "
              f"max {m['max_frequency_hz']} Hz")

    if not tiff_folders:
        raise RuntimeError("No valid experiment folders found in Excel.")

    print(f"\n  Loaded {len(tiff_folders)} experiment(s) from Excel.")
    return tiff_folders, metadata


# ============================================================================
# TIME EXTRACTION FROM FILE METADATA — same as v14
# ============================================================================
def build_timestamp_map(all_files, verbose=True):
    if verbose:
        print("\n  Building timestamp map from file modification times...")

    mtimes = [os.path.getmtime(p) for p in all_files]
    t0     = mtimes[0]
    times  = [t - t0 for t in mtimes]

    n_nonmono = sum(1 for i in range(1, len(times)) if times[i] < times[i-1])
    if n_nonmono > 0 and verbose:
        print(f"  WARNING: {n_nonmono} file(s) have non-monotonic mtimes.")
        print("           Timestamps may be unreliable for those frames.")

    phases    = []
    in_phase2 = False
    for i, t in enumerate(times):
        if not in_phase2 and i > 0:
            gap = times[i] - times[i - 1]
            if gap < 0.6:
                in_phase2 = True
        phases.append('P2' if in_phase2 else 'P1')

    if verbose:
        t_first  = datetime.datetime.fromtimestamp(t0)
        t_last   = datetime.datetime.fromtimestamp(mtimes[-1])
        duration = times[-1]
        p2_start = next((t for t, ph in zip(times, phases) if ph == 'P2'), None)
        p1_count = phases.count('P1')
        p2_count = phases.count('P2')
        print(f"  First frame   : {t_first.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
        print(f"  Last frame    : {t_last.strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
        print(f"  Duration      : {duration:.3f} s  ({len(all_files)} frames)")
        print(f"  P1 frames     : {p1_count}   P2 frames: {p2_count}")
        if p2_start is not None:
            print(f"  Phase 2 start : {p2_start:.3f} s")
        else:
            print("  Phase 2 start : not detected (all frames at ~1 FPS?)")

    return times, phases


# ============================================================================
# HELPERS
# ============================================================================
def warp_frame(img, M, out_dims):
    return cv2.warpPerspective(img, M, out_dims) if M is not None else img


def normalize_to_uint8(raw):
    if raw is None:
        return None
    if raw.dtype != np.uint8:
        raw = cv2.normalize(raw, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    return raw


def read_gray(path):
    raw = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    raw = normalize_to_uint8(raw)
    if raw is None:
        return None
    return cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY) if raw.ndim == 3 else raw


def json_dump(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


# ============================================================================
# PERSPECTIVE CALIBRATION — same click logic as v14
# ============================================================================
def _ask_num_squares():
    while True:
        try:
            n = int(input("\nHow many SQUARES fit across the top edge of the "
                          "checkerboard (count full squares): "))
            if n > 0:
                return n
        except ValueError:
            pass
        print("  Please enter a positive integer.")


def calibrate_perspective(img_path, out_dir):
    print("\n" + "="*60)
    print("PERSPECTIVE CALIBRATION")
    print("="*60)
    img = cv2.imread(img_path)
    if img is None:
        raise RuntimeError(f"Cannot read: {img_path}")
    gray    = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    display = cv2.cvtColor(cv2.equalizeHist(gray), cv2.COLOR_GRAY2BGR)
    h, w    = img.shape[:2]
    pts     = []
    labels  = ["TL (top-left)", "TR (top-right)", "BR (bottom-right)", "BL (bottom-left)"]
    colours = [(0,255,0),(0,180,255),(0,60,255),(255,60,0)]

    def _click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(pts) < 4:
            pts.append((x, y))

    win = "CALIBRATION — click TL -> TR -> BR -> BL  |  Z=undo  R=reset  ENTER=confirm  Q=abort"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win, min(1600, w), min(900, h))
    cv2.setMouseCallback(win, _click)
    while True:
        vis = display.copy()
        for i, p in enumerate(pts):
            cv2.circle(vis, p, 10, colours[i], -1)
            cv2.circle(vis, p, 10, (255,255,255), 2)
            cv2.putText(vis, labels[i], (p[0]+14, p[1]-8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.65, colours[i], 2)
        if len(pts) >= 2:
            for k in range(len(pts)-1):
                cv2.line(vis, pts[k], pts[k+1], (0,220,220), 1)
        if len(pts) == 4:
            cv2.line(vis, pts[3], pts[0], (0,220,220), 1)
        status = (f"Click {labels[len(pts)]}  ({len(pts)}/4)"
                  if len(pts) < 4 else "4/4 — press ENTER to confirm")
        cv2.putText(vis, status, (10, h-12), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200,200,200), 1)
        cv2.imshow(win, vis)
        k = cv2.waitKey(30) & 0xFF
        if k in (ord('z'), ord('Z')) and pts:
            pts.pop()
        elif k in (ord('r'), ord('R')):
            pts.clear()
        elif k in (13, 32) and len(pts) == 4:
            break
        elif k in (ord('q'), ord('Q')):
            cv2.destroyWindow(win)
            raise RuntimeError("Calibration aborted.")
    cv2.destroyWindow(win)

    src  = np.float32(pts)
    mw   = int(max(np.linalg.norm(src[0]-src[1]), np.linalg.norm(src[3]-src[2])))
    mh   = int(max(np.linalg.norm(src[0]-src[3]), np.linalg.norm(src[1]-src[2])))
    dst  = np.float32([[0,0],[mw,0],[mw,mh],[0,mh]])
    M    = cv2.getPerspectiveTransform(src, dst)
    cal_dims   = (mw, mh)
    frame_dims = (w, h)

    mm_per_pixel = None
    if SQUARE_SIZE_MM is not None:
        n_sq         = _ask_num_squares()
        mm_per_pixel = SQUARE_SIZE_MM / (mw / n_sq)
        print(f"  Calibration: {mm_per_pixel:.4f} mm/pixel  ({mw}px / {n_sq} squares)")

    orig_v = cv2.imread(img_path)
    for p in pts:
        cv2.circle(orig_v, p, 15, (0,255,0), -1)
    warp_v = cv2.warpPerspective(cv2.imread(img_path), M, cal_dims)
    disp_h = min(h, 900)
    orig_r = cv2.resize(orig_v, (int(w * disp_h / h), disp_h))
    warp_r = cv2.resize(warp_v, (int(mw * disp_h / mh), disp_h))
    pad_w  = max(orig_r.shape[1], warp_r.shape[1])

    def _pad(im, tw):
        p = tw - im.shape[1]
        return np.hstack([im, np.zeros((im.shape[0], p, 3), np.uint8)]) if p > 0 else im

    comp = np.hstack([_pad(orig_r, pad_w), _pad(warp_r, pad_w)])
    cv2.putText(comp, "ORIGINAL",  (10,       20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)
    cv2.putText(comp, "RECTIFIED", (pad_w+10, 20), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0,255,0), 2)
    cv2.line(comp, (pad_w,0), (pad_w, comp.shape[0]), (0,255,0), 2)
    os.makedirs(out_dir, exist_ok=True)
    cv2.imwrite(os.path.join(out_dir, "calibration_comparison.png"), comp)
    json_dump({'M': M.tolist(), 'cal_dims': list(cal_dims), 'frame_dims': list(frame_dims),
               'pts': [list(p) for p in pts], 'mm_per_pixel': mm_per_pixel},
              os.path.join(out_dir, 'calibration_data.json'))
    print("  Perspective matrix saved.")
    return M, cal_dims, frame_dims, mm_per_pixel, [list(p) for p in pts], comp


# ============================================================================
# PIPE CIRCLE — same click logic as v14
# ============================================================================
def _circle_from_3pts(p1, p2, p3):
    ax, ay   = float(p1[0]), float(p1[1])
    bx, by   = float(p2[0]), float(p2[1])
    cx_, cy_ = float(p3[0]), float(p3[1])
    D = 2*(ax*(by-cy_)+bx*(cy_-ay)+cx_*(ay-by))
    if abs(D) < 1e-6:
        raise ValueError("Points are collinear.")
    ux = ((ax**2+ay**2)*(by-cy_)+(bx**2+by**2)*(cy_-ay)+(cx_**2+cy_**2)*(ay-by))/D
    uy = ((ax**2+ay**2)*(cx_-bx)+(bx**2+by**2)*(ax-cx_)+(cx_**2+cy_**2)*(bx-ax))/D
    return ux, uy, np.sqrt((ax-ux)**2+(ay-uy)**2)


def draw_circle_on_frame(gray_frame, cx, cy, r, x_zone_left, x_zone_right, title=""):
    vis = cv2.cvtColor(gray_frame, cv2.COLOR_GRAY2BGR)
    cv2.circle(vis, (cx, cy), r, (0, 255, 0), 2)
    cv2.circle(vis, (cx, cy), 5, (0, 0, 255), -1)
    for xi in range(max(0, cx - r), min(vis.shape[1], cx + r + 1)):
        inside = r**2 - (xi - cx)**2
        if inside >= 0:
            yp = cy - int(np.sqrt(inside))
            if 0 <= yp < vis.shape[0]:
                cv2.circle(vis, (xi, yp), 1, (0, 255, 255), -1)
    for xz in [int(round(x_zone_left)), int(round(x_zone_right))]:
        if 0 <= xz < vis.shape[1]:
            cv2.line(vis, (xz, 0), (xz, vis.shape[0]-1), (255, 128, 0), 2)
    cv2.putText(vis, f"{title}  cx={cx} cy={cy} r={r}",
                (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (255, 255, 255), 2)
    return vis


def detect_pipe_circle(pipe_img_path, M, frame_dims, roi, all_files,
                       x0_roi, y0_roi, out_dir):
    print("\n" + "="*60)
    print("PIPE CIRCLE DETECTION")
    print("="*60)
    print("  Click 3 points on the BOTTOM edge of the bright pipe surface.")
    print("  Spread them: left end, middle, right end of the arc.")
    print("  Z=undo  R=reset  ENTER=confirm  Q=abort")

    img = cv2.imread(pipe_img_path, cv2.IMREAD_GRAYSCALE)
    if img is None:
        raise RuntimeError(f"Cannot read: {pipe_img_path}")
    x0, y0, x1, y1 = roi
    roi_img = warp_frame(img, M, frame_dims)[y0:y1, x0:x1]
    display = cv2.cvtColor(cv2.equalizeHist(roi_img), cv2.COLOR_GRAY2BGR)
    h_d, w_d = display.shape[:2]
    pts      = []
    colours  = [(0,255,0),(0,180,255),(0,60,255)]
    labels   = ["LEFT","MID","RIGHT"]

    def _click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(pts) < 3:
            pts.append((x, y))

    win = "Click 3 points on BOTTOM of pipe arc | Z=undo R=reset ENTER=confirm Q=abort"
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win, min(1400, w_d), min(900, h_d))
    cv2.imshow(win, display)
    cv2.waitKey(1)
    cv2.setMouseCallback(win, _click)
    while True:
        vis = display.copy()
        for i, p in enumerate(pts):
            cv2.circle(vis, p, 10, colours[i], -1)
            cv2.circle(vis, p, 10, (255,255,255), 2)
            cv2.putText(vis, labels[i], (p[0]+12, p[1]-8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.8, colours[i], 2)
        if len(pts) == 3:
            try:
                pcx, pcy, pr = _circle_from_3pts(*pts)
                cv2.circle(vis, (int(pcx), int(pcy)), int(pr), (0,255,255), 2)
                cv2.circle(vis, (int(pcx), int(pcy)), 4, (0,255,255), -1)
                cv2.putText(vis, f"r={pr:.0f}px", (10, h_d-40),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0,255,255), 2)
                status = "ENTER to confirm, R to redo"
            except ValueError:
                status = "Points collinear — R=reset"
        else:
            status = f"Click {labels[len(pts)]} point  ({len(pts)}/3)"
        cv2.putText(vis, status, (10, h_d-12), cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200,200,200), 1)
        cv2.imshow(win, vis)
        k = cv2.waitKey(30) & 0xFF
        if k in (ord('z'), ord('Z')) and pts:
            pts.pop()
        elif k in (ord('r'), ord('R')):
            pts.clear()
        elif k in (13, 32) and len(pts) == 3:
            break
        elif k in (ord('q'), ord('Q')):
            cv2.destroyWindow(win)
            raise RuntimeError("Pipe circle selection aborted.")
    cv2.destroyWindow(win)

    cx_f, cy_f, r_f = _circle_from_3pts(*pts)
    cx, cy, r = int(round(cx_f)), int(round(cy_f)), int(round(r_f))
    print(f"\n  Circle: cx={cx}  cy={cy}  r={r} px")

    roi_w         = x1 - x0
    x_arr         = np.arange(0, roi_w, dtype=float)
    dx            = x_arr - cx
    valid         = np.abs(dx) <= r
    y_pipe        = np.full(roi_w, np.nan)
    y_pipe[valid] = cy - np.sqrt(np.maximum(r**2 - dx[valid]**2, 0))
    x_pipe        = x_arr[valid]
    yp            = y_pipe[valid]

    zone_half    = r * ANALYSIS_ZONE_FRACTION
    x_zone_left  = cx - zone_half
    x_zone_right = cx + zone_half
    print(f"  Zone: x=[{x_zone_left:.1f}, {x_zone_right:.1f}]")

    vis2 = draw_circle_on_frame(roi_img, cx, cy, r, x_zone_left, x_zone_right, "PIPE REF")
    for i, p in enumerate(pts):
        cv2.circle(vis2, p, 8, colours[i], -1)
    cv2.imwrite(os.path.join(out_dir, "pipe_circle_selected.png"), vis2)

    print("\n  Verifying circle on first & last frame...")

    def load_roi_gray(path):
        raw = cv2.imread(path, cv2.IMREAD_UNCHANGED)
        raw = normalize_to_uint8(raw)
        if raw is None:
            return None
        g = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY) if raw.ndim == 3 else raw
        return warp_frame(g, M, frame_dims)[y0:y1, x0:x1]

    panels = []
    for lbl, gf in [("FIRST FRAME", load_roi_gray(all_files[0])),
                    ("LAST FRAME",  load_roi_gray(all_files[-1]))]:
        if gf is not None:
            panels.append(draw_circle_on_frame(gf, cx, cy, r,
                                               x_zone_left, x_zone_right, lbl))
    combined = None
    if panels:
        th  = max(p.shape[0] for p in panels)
        tw  = panels[0].shape[1]
        div = np.full((th, 6, 3), (80,80,80), np.uint8)
        combined = panels[0]
        for p in panels[1:]:
            combined = np.hstack([combined, div, cv2.resize(p, (tw, th))])
        cv2.imwrite(os.path.join(out_dir, "circle_verification_first_last.png"), combined)
        win_v = "Circle verification — FIRST | LAST  |  ENTER=accept  Q=abort"
        cv2.namedWindow(win_v, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(win_v, min(1600, combined.shape[1]), min(900, combined.shape[0]))
        cv2.imshow(win_v, combined)
        print("  >> ENTER to accept, Q to abort.")
        while True:
            k2 = cv2.waitKey(0) & 0xFF
            if k2 in (13, 32):
                cv2.destroyWindow(win_v)
                print("  Circle accepted.")
                break
            elif k2 in (ord('q'), ord('Q')):
                cv2.destroyWindow(win_v)
                raise RuntimeError("Circle rejected. Re-run and click different points.")

    pipe_data = {
        'cx': cx,
        'cy': cy,
        'r': r,
        'clicked_points': [list(p) for p in pts],
        'analysis_zone_fraction': ANALYSIS_ZONE_FRACTION,
        'x_zone_left': x_zone_left,
        'x_zone_right': x_zone_right,
        'pipe_reference_image': pipe_img_path,
        'pipe_reference_filename': os.path.basename(pipe_img_path),
    }

    analysis_zone_data = {
        'cx': cx,
        'cy': cy,
        'r': r,
        'analysis_zone_fraction': ANALYSIS_ZONE_FRACTION,
        'x_zone_left': x_zone_left,
        'x_zone_right': x_zone_right,
    }

    return cx, cy, r, x_pipe, yp, x_zone_left, x_zone_right, pipe_data, analysis_zone_data, vis2, combined


def make_y_pipe_col(roi_w, cx, cy, r):
    y_col = np.full(roi_w, np.nan)
    for xc in range(roi_w):
        dx = xc - cx
        if abs(dx) <= r:
            y_col[xc] = cy - np.sqrt(max(r**2 - dx**2, 0))
    return y_col


# ============================================================================
# MANUAL CLOSING POINTS — same click logic as v14
# ============================================================================
def pick_closing_points(frame_path, M, frame_dims, roi, label):
    x0, y0, x1, y1 = roi
    raw = cv2.imread(frame_path, cv2.IMREAD_UNCHANGED)
    raw = normalize_to_uint8(raw)
    if raw is None:
        raise RuntimeError(f"Cannot read: {frame_path}")
    gray    = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY) if raw.ndim == 3 else raw
    roi_img = warp_frame(gray, M, frame_dims)[y0:y1, x0:x1]
    display = cv2.cvtColor(cv2.equalizeHist(roi_img), cv2.COLOR_GRAY2BGR)
    h_d, w_d = display.shape[:2]
    pts      = []
    colours  = [(0, 80, 255), (0, 220, 255)]
    labels   = ["LEFT base", "RIGHT base"]

    def _click(event, x, y, flags, param):
        if event == cv2.EVENT_LBUTTONDOWN and len(pts) < 2:
            pts.append((x, y))

    win = (f"[{label}] Click LEFT then RIGHT dust-base points  |  "
           "Z=undo  R=reset  ENTER=confirm  Q=skip")
    print(f"  Opening window: {label}  (image size {w_d}x{h_d})")
    cv2.namedWindow(win, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(win, min(1400, w_d), min(900, h_d))
    cv2.imshow(win, display)
    cv2.waitKey(1)
    cv2.setMouseCallback(win, _click)
    while True:
        vis = display.copy()
        for i, p in enumerate(pts):
            cv2.circle(vis, p, 10, colours[i], -1)
            cv2.circle(vis, p, 10, (255,255,255), 2)
            cv2.putText(vis, labels[i], (p[0]+12, p[1]-8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.75, colours[i], 2)
        status = (f"Click {labels[len(pts)]}  ({len(pts)}/2)"
                  if len(pts) < 2 else "ENTER to confirm, R to redo, Q to skip")
        cv2.putText(vis, status, (10, h_d-12),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.65, (200,200,200), 1)
        cv2.imshow(win, vis)
        k = cv2.waitKey(30) & 0xFF
        if k in (ord('z'), ord('Z')) and pts:
            pts.pop()
        elif k in (ord('r'), ord('R')):
            pts.clear()
        elif k in (13, 32) and len(pts) == 2:
            break
        elif k in (ord('q'), ord('Q')):
            cv2.destroyWindow(win)
            return None, None, []
    cv2.destroyWindow(win)
    x_left  = float(pts[0][0])
    x_right = float(pts[1][0])
    if x_left > x_right:
        x_left, x_right = x_right, x_left
        pts = [pts[1], pts[0]]
    print(f"  [{label}] x_left={x_left:.1f}  x_right={x_right:.1f}")
    return x_left, x_right, [list(p) for p in pts]


# ============================================================================
# PREVIEW SAVING
# ============================================================================
def create_geometry_preview(first_frame, last_frame, M, frame_dims, roi,
                            cx, cy, r, x_zone_left, x_zone_right,
                            first_pts=None, last_pts=None):
    x0, y0, x1, y1 = roi

    def load_panel(path, title, pts=None):
        g = read_gray(path)
        if g is None:
            return None
        roi_img = warp_frame(g, M, frame_dims)[y0:y1, x0:x1]
        vis = draw_circle_on_frame(roi_img, cx, cy, r, x_zone_left, x_zone_right, title)
        if pts:
            colors = [(0, 80, 255), (0, 220, 255)]
            labels = ["L contact", "R contact"]
            for i, p in enumerate(pts):
                x, y = int(round(p[0])), int(round(p[1]))
                cv2.circle(vis, (x, y), 9, colors[i], -1)
                cv2.circle(vis, (x, y), 9, (255,255,255), 2)
                cv2.putText(vis, labels[i], (x+12, y-8),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, colors[i], 2)
        return vis

    panels = []
    a = load_panel(first_frame, "FIRST FRAME GEOMETRY", first_pts)
    b = load_panel(last_frame,  "LAST FRAME GEOMETRY",  last_pts)
    if a is not None:
        panels.append(a)
    if b is not None:
        panels.append(b)
    if not panels:
        return None
    th = max(p.shape[0] for p in panels)
    tw = panels[0].shape[1]
    div = np.full((th, 6, 3), (80,80,80), np.uint8)
    out = panels[0]
    for p in panels[1:]:
        out = np.hstack([out, div, cv2.resize(p, (tw, th))])
    return out


# ============================================================================
# MAIN
# ============================================================================
def main():
    os.makedirs(BASE_OUT_DIR, exist_ok=True)
    print(f"Base output dir -> {BASE_OUT_DIR}")

    try:
        shutil.copy2(os.path.abspath(__file__),
                     os.path.join(BASE_OUT_DIR, "00_geometry_setup_from_v14_per_row_cal.py"))
    except Exception as e:
        print(f"(script copy skipped: {e})")

    print("\n" + "="*60)
    print("GEOMETRY SETUP ONLY — based on v14 setup logic")
    print("="*60)
    TIFF_FOLDERS, EXPERIMENT_META = load_experiments(EXPERIMENT_EXCEL)

    print(f"\nWill set geometry for {len(TIFF_FOLDERS)} folder(s).")
    print("Each experiment uses its own checkerboard_image from its Excel row.")

    for folder_idx, (TIFF_FOLDER, PIPE_REFERENCE_IMAGE) in enumerate(TIFF_FOLDERS.items()):
        tiff_folder_name = os.path.basename(os.path.normpath(TIFF_FOLDER))
        OUT_DIR          = os.path.join(BASE_OUT_DIR, f"results_{tiff_folder_name}")
        GEOM_DIR         = os.path.join(OUT_DIR, "geometry")
        os.makedirs(GEOM_DIR, exist_ok=True)

        _meta                 = EXPERIMENT_META.get(TIFF_FOLDER, {})
        experiment_id         = _meta.get('experiment_id',          tiff_folder_name)
        material              = _meta.get('material',               '—')
        initial_mass_g        = _meta.get('initial_mass_g',         None)
        ramp_duration_s       = _meta.get('ramp_duration_s',        None)
        max_frequency_hz      = _meta.get('max_frequency_hz',       None)
        pipe_diameter_mm      = _meta.get('pipe_diameter_mm',       None)
        particle_density      = _meta.get('particle_density_kg_m3', None)
        particle_diameter     = _meta.get('particle_diameter_um',   None)
        checkerboard_image    = _meta.get('checkerboard_image',     None)

        if not checkerboard_image or not os.path.isfile(checkerboard_image):
            print(f"  WARNING: calibration file missing for {tiff_folder_name}: {checkerboard_image}")
            continue

        print("\n" + "="*60)
        print(f"FOLDER [{folder_idx+1}/{len(TIFF_FOLDERS)}]: {tiff_folder_name}")
        print(f"  Exp ID       : {experiment_id}")
        print(f"  Material     : {material}  "
              f"(rho={particle_density} kg/m3, d={particle_diameter} um)")
        print(f"  Initial mass : {initial_mass_g} g")
        print(f"  Pipe D       : {pipe_diameter_mm} mm")
        print(f"  Ramp         : {ramp_duration_s} s  ->  max {max_frequency_hz} Hz")
        print(f"  Empty pipe   : {os.path.basename(PIPE_REFERENCE_IMAGE)}")
        print(f"  Cal file     : {checkerboard_image}")
        print(f"  Geometry out : {GEOM_DIR}")
        print("="*60)

        # Per-experiment perspective calibration: do not reuse the first row's calibration.
        M, cal_dims, frame_dims, mm_per_pixel, perspective_pts, calibration_preview = calibrate_perspective(
            checkerboard_image, GEOM_DIR)

        if ROI is not None:
            x0_roi, y0_roi, x1_roi, y1_roi = ROI
        else:
            x0_roi, y0_roi, x1_roi, y1_roi = 0, 0, frame_dims[0], frame_dims[1]
        roi = (x0_roi, y0_roi, x1_roi, y1_roi)

        perspective_data = {
            'M': M.tolist(),
            'cal_dims': list(cal_dims),
            'frame_dims': list(frame_dims),
            'pts': perspective_pts,
            'mm_per_pixel': mm_per_pixel,
            'checkerboard_image': checkerboard_image,
            'roi': list(roi),
            'square_size_mm': SQUARE_SIZE_MM,
        }

        all_files = sorted(glob.glob(os.path.join(TIFF_FOLDER, TIFF_PATTERN)))
        if not all_files:
            all_files = sorted(glob.glob(os.path.join(TIFF_FOLDER, "*.tiff")) +
                               glob.glob(os.path.join(TIFF_FOLDER, "*.tif")))
        if not all_files:
            print("  WARNING: no TIFFs found — skipping.")
            continue

        total_frames = len(all_files)
        print(f"  TIFFs found  : {total_frames}")

        all_timestamps, all_phases = build_timestamp_map(all_files, verbose=True)
        ts_df = pd.DataFrame({
            'filename':    [os.path.basename(f) for f in all_files],
            'elapsed_sec': all_timestamps,
            'phase':       all_phases,
        })
        ts_df.to_csv(os.path.join(OUT_DIR, "recovered_timestamps.csv"), index=False)
        ts_df.to_csv(os.path.join(GEOM_DIR, "recovered_timestamps.csv"), index=False)
        print("  Saved recovered_timestamps.csv")

        (cx, cy, r, x_pipe_arc, y_pipe_arc, x_zone_left, x_zone_right,
         pipe_data, analysis_zone_data, pipe_preview, circle_preview) = detect_pipe_circle(
            PIPE_REFERENCE_IMAGE, M, frame_dims, roi, all_files, x0_roi, y0_roi, GEOM_DIR)

        _s = read_gray(all_files[0])
        if _s is None:
            print("  WARNING: first frame unreadable — skipping closing points.")
            continue
        _sr = warp_frame(_s, M, frame_dims)[y0_roi:y1_roi, x0_roi:x1_roi]
        roi_h, roi_w = _sr.shape[:2]
        y_pipe_col = make_y_pipe_col(roi_w, cx, cy, r)
        x_lo = max(0,         int(np.floor(x_zone_left)))
        x_hi = min(roi_w - 1, int(np.ceil(x_zone_right)))
        print(f"  ROI: {roi_w}x{roi_h} px  |  Scale: "
              f"{'%.4f mm/px' % mm_per_pixel if mm_per_pixel else 'px only'}")

        print("\n" + "-"*60)
        print("CLOSING POINT SELECTION")
        print("-"*60)

        _cp_xl_first, _cp_xr_first, first_pts = pick_closing_points(
            all_files[0],  M, frame_dims, roi, f"FIRST FRAME [{tiff_folder_name}]")
        _cp_xl_last,  _cp_xr_last,  last_pts  = pick_closing_points(
            all_files[-1], M, frame_dims, roi, f"LAST FRAME  [{tiff_folder_name}]")

        if _cp_xl_first is not None and _cp_xl_last is not None:
            closing_x_left  = np.interp(np.arange(total_frames), [0, total_frames-1],
                                        [_cp_xl_first, _cp_xl_last])
            closing_x_right = np.interp(np.arange(total_frames), [0, total_frames-1],
                                        [_cp_xr_first, _cp_xr_last])
            print(f"  Closing x interpolated across {total_frames} frames.")
            closing_mode = "manual_first_last_interpolated"
        else:
            closing_x_left = closing_x_right = None
            closing_mode = "skipped_auto_snap"
            print("  Closing points skipped — future scripts should use automatic snap.")

        contact_data = {
            'mode': closing_mode,
            'first_frame': {
                'frame_index': 0,
                'filename': os.path.basename(all_files[0]),
                'left_x': _cp_xl_first,
                'right_x': _cp_xr_first,
                'clicked_points': first_pts,
            },
            'last_frame': {
                'frame_index': total_frames - 1,
                'filename': os.path.basename(all_files[-1]),
                'left_x': _cp_xl_last,
                'right_x': _cp_xr_last,
                'clicked_points': last_pts,
            },
            'interpolation': {
                'frame_count': total_frames,
                'left_x_by_frame': closing_x_left.tolist() if closing_x_left is not None else None,
                'right_x_by_frame': closing_x_right.tolist() if closing_x_right is not None else None,
            }
        }

        preview = create_geometry_preview(
            all_files[0], all_files[-1], M, frame_dims, roi,
            cx, cy, r, x_zone_left, x_zone_right,
            first_pts=first_pts, last_pts=last_pts
        )
        if preview is not None:
            cv2.imwrite(os.path.join(GEOM_DIR, "geometry_preview.png"), preview)

        # Save calibration preview inside each geometry folder too
        cv2.imwrite(os.path.join(GEOM_DIR, "calibration_preview.png"), calibration_preview)

        # Save requested files
        json_dump(perspective_data, os.path.join(GEOM_DIR, "perspective.json"))
        json_dump(pipe_data, os.path.join(GEOM_DIR, "pipe_reference.json"))
        json_dump(contact_data, os.path.join(GEOM_DIR, "contact_points.json"))
        json_dump(analysis_zone_data, os.path.join(GEOM_DIR, "analysis_zone.json"))

        geometry_config = {
            'created_by': '00_geometry_setup_from_v14_per_row_cal.py',
            'created_at': datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
            'source_v14_logic': True,
            'experiment': {
                'experiment_id': experiment_id,
                'tiff_folder': TIFF_FOLDER,
                'tiff_folder_name': tiff_folder_name,
                'total_frames': total_frames,
                'first_frame': all_files[0],
                'last_frame': all_files[-1],
                'empty_pipe_reference_image': PIPE_REFERENCE_IMAGE,
                'empty_pipe_reference_filename': os.path.basename(PIPE_REFERENCE_IMAGE),
                'checkerboard_image': checkerboard_image,
                'material': material,
                'initial_mass_g': initial_mass_g,
                'ramp_duration_s': ramp_duration_s,
                'max_frequency_hz': max_frequency_hz,
                'pipe_diameter_mm': pipe_diameter_mm,
                'particle_density_kg_m3': particle_density,
                'particle_diameter_um': particle_diameter,
            },
            'perspective': perspective_data,
            'pipe_reference': pipe_data,
            'contact_points': contact_data,
            'analysis_zone': analysis_zone_data,
            'roi': {
                'x0': x0_roi,
                'y0': y0_roi,
                'x1': x1_roi,
                'y1': y1_roi,
                'width': roi_w,
                'height': roi_h,
            },
            'processing_constants_from_v14': {
                'TIFF_PATTERN': TIFF_PATTERN,
                'ANALYSIS_ZONE_FRACTION': ANALYSIS_ZONE_FRACTION,
                'SQUARE_SIZE_MM': SQUARE_SIZE_MM,
            },
            'outputs': {
                'geometry_dir': GEOM_DIR,
                'geometry_config': os.path.join(GEOM_DIR, 'geometry_config.json'),
                'perspective': os.path.join(GEOM_DIR, 'perspective.json'),
                'pipe_reference': os.path.join(GEOM_DIR, 'pipe_reference.json'),
                'contact_points': os.path.join(GEOM_DIR, 'contact_points.json'),
                'analysis_zone': os.path.join(GEOM_DIR, 'analysis_zone.json'),
                'geometry_preview': os.path.join(GEOM_DIR, 'geometry_preview.png'),
                'calibration_preview': os.path.join(GEOM_DIR, 'calibration_preview.png'),
            }
        }

        json_dump(geometry_config, os.path.join(GEOM_DIR, "geometry_config.json"))

        print("\n  Saved geometry files:")
        print(f"    {os.path.join(GEOM_DIR, 'geometry_config.json')}")
        print(f"    {os.path.join(GEOM_DIR, 'perspective.json')}")
        print(f"    {os.path.join(GEOM_DIR, 'pipe_reference.json')}")
        print(f"    {os.path.join(GEOM_DIR, 'contact_points.json')}")
        print(f"    {os.path.join(GEOM_DIR, 'analysis_zone.json')}")
        print(f"    {os.path.join(GEOM_DIR, 'geometry_preview.png')}")
        print(f"    {os.path.join(GEOM_DIR, 'calibration_preview.png')}")
        print(f"\n  Geometry complete -> {GEOM_DIR}")

    print("\n" + "="*60)
    print("ALL GEOMETRY SETUP COMPLETE")
    print(f"Base output dir -> {BASE_OUT_DIR}")
    print("="*60)


if __name__ == "__main__":
    main()

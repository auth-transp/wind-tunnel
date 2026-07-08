#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Batch dust-pile outline analysis from saved geometry.

This script processes TIFF image sequences from wind-tunnel experiments in which
powder piles are placed on cylindrical pipe surfaces. It uses saved geometry
calibration files, so the pipe position and contact points do not need to be
clicked again for every processing run.

Main outputs per experiment:
    - profile CSV files with one outline per processed frame
    - summary CSV files with height, area, centroid and angle-of-repose metrics
    - overlay images for visual checking
    - time-series plots for the pile evolution

The selected production method combines Canny edge detection with an
intensity-rise rule for the upper pile boundary. A temporal consistency check is
used to avoid frame-to-frame metric jumps when the camera image has not changed
meaningfully.
"""

import os
import glob
import json
import csv
import datetime
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

try:
    from scipy.signal import savgol_filter
    SCIPY_OK = True
except Exception:
    SCIPY_OK = False


# =============================================================================
# USER CONFIGURATION
# =============================================================================

# Excel file with at least a folder_path column. Optional metadata columns are carried into the outputs.
EXPERIMENT_EXCEL = os.environ.get("EXPERIMENT_EXCEL", r"E:\Ioannidou_Camera_recordings\Camera\excels\allexp.xlsx")
BASE_OUT_DIR     = os.environ.get("BASE_OUT_DIR", r"E:\Ioannidou_Camera_recordings\Camera\Processed")

# Optional Hz -> m/s calibration. Set to None to keep only Hz.
HZ_CAL_PATH = os.environ.get("HZ_CAL_PATH", r"E:\Ioannidou_Camera_recordings\Camera\excels\hz_to_ms_cal.xlsx")

TIFF_PATTERN = "??????.tiff"

# Process frames. For final thesis use "even_120_bookends" or "all".
FRAME_MODE = "even_120_bookends"       # "all" | "nth" | "nth_bookends" | "even_120_bookends"
FRAME_INTERVAL = 10
N_SAMPLE_POINTS = 70
TIMESERIES_SKIP_INDICES = {0}           # frame 0 excluded from timeseries rows, but still used as reference

# Production outline method used for the thesis processing.
METHODS = [
    "canny_outermost_column",
]

# Save visual debug output for every processed frame.
SAVE_OVERLAYS = True
SAVE_MASKS = False                      # set True if you want masks/evidence images too

# Crop around analysis zone for speed and lower memory.
CROP_PAD_X = 70
CROP_TOP_PAD = 260
CROP_BOTTOM_PAD = 60

# Pipe/reflection exclusion.
USE_PIPE_BAND_MASK = True
PIPE_BAND_MARGIN_PX = 10
PIPE_TOLERANCE_PX = 2

# Preprocessing.
USE_CLAHE = True
CLAHE_CLIP_LIMIT = 2.0
CLAHE_TILE_GRID = 8
GAUSS_BLUR_KSIZE = 5


#Before 60% drop: max height anywhere
#After 60% drop: max height only near frame-0 center
CENTER_HEIGHT_WINDOW_PX = 0.01
CENTER_ONLY_AFTER_FRACTION = 0.01   # after 60% drop

# Canny.
CANNY_LOW = 5
CANNY_HIGH = 30
CANNY_DILATE_KSIZE = 3

# Top-outline detection before the under-switch.
# This uses the vertical intensity-rise rule:
#   scan downward in each column, ignore black pixels, then place the outline
#   at the first lower pixel that is brighter than the pixel directly above it.
INTENSITY_RISE_BLACK_THRESHOLD = 15
INTENSITY_RISE_DELTA = 10
INTENSITY_RISE_MIN_START_Y_OFFSET = 0

# Morphology for mask/contour methods.
OPEN_KSIZE = 3
CLOSE_KSIZE = 7
MIN_COMPONENT_AREA_PX = 150

# Adaptive threshold.
ADAPTIVE_BLOCK_SIZE = 51
ADAPTIVE_C = -4

# Empty-pipe difference threshold.
DIFF_THRESHOLD = 18

# Profile smoothing.
SMOOTH_PROFILE = True
SG_WINDOW = 51
SG_POLYORDER = 3

# Height time-series cleanup.
# IMPORTANT: this does NOT delete frames. It keeps raw max-height values for audit,
# then creates a smoothed physically constrained height signal for CSV/Excel/time-series plots.
# The raw jumps usually come from the envelope catching a single edge pixel, not from a real pile change.
HEIGHT_TIMESERIES_SMOOTHING_ENABLED = True
HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW = 5      # odd number; 5 is usually enough for single-frame pixel jumps
HEIGHT_SMOOTH_ENFORCE_NONINCREASING = True   # pile height is allowed to stay constant or decrease only
HEIGHT_SMOOTH_REPLACE_REPORTED_HEIGHT = True # max_height_px/mm become the smoothed values; raw values are kept separately

# Temporal envelope lock.
# This is the important pre-metric guard against wonky envelopes:
# if the TIFF crop has not meaningfully changed, a suddenly different envelope is rejected
# and the previous accepted envelope/profile is reused. Raw detected values are still kept
# in the CSV/Excel for audit.
TEMPORAL_ENVELOPE_LOCK_ENABLED = True

# Optional strict mode: when enabled, stable image regions reuse the last accepted envelope.
TEMPORAL_STRICT_FREEZE_IF_IMAGE_STABLE = False

# Compare RAW cropped grayscale by default. CLAHE/blur can amplify tiny camera noise and
# make visually identical frames look numerically different. Detection still uses your
# normal preprocessing; this setting is only for deciding whether the frame changed.
TEMPORAL_COMPARE_USE_PREPROCESSED = False

# Three independent similarity checks. If ANY says stable, the frame is treated as stable.
TEMPORAL_IMAGE_CHANGE_MAX = 0.25      # mean raw gray-level change in valid ROI
TEMPORAL_BINARY_CHANGE_MAX_FRACTION = 0.003    # <=1% foreground-mask pixels changed
TEMPORAL_CORRELATION_MIN = 0.9985              # normalized correlation in valid ROI

# Only used if strict freeze is False. In strict mode, stable image => reuse envelope directly.
TEMPORAL_PROFILE_JUMP_MAX_PX = 6.0

TEMPORAL_USE_LOCAL_MEDIAN_REFERENCE = False
TEMPORAL_LOCAL_REFERENCE_RADIUS = 5      # compares against a median of frame i-5 ... i+5
TEMPORAL_LOCAL_MIN_IMAGES = 3
TEMPORAL_CACHE_MAX_IMAGES = 256

# Maximum number of consecutive envelope reuses allowed by the temporal check.
TEMPORAL_MAX_CONSECUTIVE_REUSES = 20  # strict: no automatic refresh while image is stable

# Height-based switch / critical criterion.
HEIGHT_SWITCH_FRACTION = 0.01 # switch when current height <= 80% of initial height = 20% loss

# For contour methods, before critical point use top outline. After critical point,
# the script also computes under-outline for records if enabled.
AFTER_HALF_HEIGHT_USE_UNDER_OUTLINE = True

# Angle of repose fitting.
AOR_MIN_HEIGHT_PX = 5.0
AOR_MIN_POINTS_PER_SIDE = 6
AOR_TRACE_MIN_POINTS = 12
AOR_TRACE_MAX_RMS_FACTOR = 2.8
AOR_TRACE_MIN_VERTICAL_FRAC = 0.18
AOR_LOCAL_MIN_POINTS_FALLBACK = 4

PROCESSING_TIMESTAMP = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


# =============================================================================
# DATA STRUCTURES
# =============================================================================

@dataclass
class Zone:
    cx: int
    cy: int
    r: int
    x_left: float
    x_right: float

@dataclass
class CropInfo:
    x0: int
    y0: int
    x1: int
    y1: int


# =============================================================================
# BASIC HELPERS
# =============================================================================

def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def _norm_cols(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = df.columns.str.strip().str.lower().str.replace(" ", "_", regex=False)
    return df


def _float_or_none(v):
    try:
        if pd.isna(v):
            return None
        s = str(v).strip()
        return float(s) if s else None
    except Exception:
        return None


def _str_or_blank(v):
    if pd.isna(v):
        return ""
    return str(v).strip()


def load_experiment_rows(excel_path: str) -> List[Dict]:
    if not os.path.isfile(excel_path):
        raise FileNotFoundError(f"Experiment Excel not found: {excel_path}")
    df = _norm_cols(pd.read_excel(excel_path, dtype=str))
    if "folder_path" not in df.columns:
        raise ValueError(f"Excel must contain folder_path. Found columns: {list(df.columns)}")
    df = df.dropna(subset=["folder_path"])
    df = df[df["folder_path"].astype(str).str.strip() != ""]

    rows = []
    for _, row in df.iterrows():
        folder = _str_or_blank(row.get("folder_path"))
        if not os.path.isdir(folder):
            print(f"WARNING: folder not found, skipping: {folder}")
            continue
        exp_name = _str_or_blank(row.get("experiment_id")) or os.path.basename(os.path.normpath(folder))
        d = {c: _str_or_blank(row.get(c)) for c in df.columns}
        d.update({
            "folder_path": folder,
            "experiment_id": exp_name,
            "tiff_folder_name": os.path.basename(os.path.normpath(folder)),
            "initial_mass_g": _float_or_none(row.get("initial_mass_g")),
            "ramp_duration_s": _float_or_none(row.get("ramp_duration_s")),
            "max_frequency_hz": _float_or_none(row.get("max_frequency_hz")),
            "pipe_diameter_mm": _float_or_none(row.get("pipe_diameter_mm")),
            # Optional Excel column. Examples: "72,73,80-85" or blank.
            "exclude_frames": _str_or_blank(row.get("exclude_frames")),
        })
        rows.append(d)
    if not rows:
        raise RuntimeError("No valid experiment folders found in Excel.")
    return rows


def load_tiffs(folder: str) -> List[str]:
    files = sorted(glob.glob(os.path.join(folder, TIFF_PATTERN)))
    if not files:
        files = sorted(glob.glob(os.path.join(folder, "*.tiff")) + glob.glob(os.path.join(folder, "*.tif")))
    if not files:
        raise RuntimeError(f"No TIFF files found in {folder}")
    return files


def read_gray(path: str) -> np.ndarray:
    raw = cv2.imread(path, cv2.IMREAD_UNCHANGED)
    if raw is None:
        raise RuntimeError(f"Cannot read image: {path}")
    if raw.dtype != np.uint8:
        raw = cv2.normalize(raw, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
    if raw.ndim == 3:
        raw = cv2.cvtColor(raw, cv2.COLOR_BGR2GRAY)
    return raw


def warp_if_needed(gray: np.ndarray, M, frame_dims):
    if M is None or frame_dims is None:
        return gray
    return cv2.warpPerspective(gray, M, tuple(frame_dims))


def save_json(path: str, obj) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=2)


def load_json(path: str) -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# WIND / TIMESTAMPS
# =============================================================================

_HZ_CAL_TABLE = None

def _load_hz_cal():
    global _HZ_CAL_TABLE
    if _HZ_CAL_TABLE is not None:
        return
    if HZ_CAL_PATH is None:
        return
    if not os.path.isfile(HZ_CAL_PATH):
        print(f"WARNING: Hz calibration file not found: {HZ_CAL_PATH}")
        return
    ext = os.path.splitext(HZ_CAL_PATH)[1].lower()
    cal = pd.read_csv(HZ_CAL_PATH) if ext in (".csv", ".txt") else pd.read_excel(HZ_CAL_PATH)
    cal.columns = cal.columns.str.strip().str.lower()
    if "hz" not in cal.columns or "ms" not in cal.columns:
        print("WARNING: Hz cal table must have columns 'hz' and 'ms'.")
        return
    cal = cal[["hz", "ms"]].dropna().astype(float)
    _HZ_CAL_TABLE = cal.sort_values("hz").drop_duplicates("hz").reset_index(drop=True)
    print(f"Hz→m/s calibration loaded: {len(_HZ_CAL_TABLE)} points")


def hz_to_ms(hz):
    _load_hz_cal()
    if _HZ_CAL_TABLE is None or hz is None:
        return None
    return float(np.interp(hz, _HZ_CAL_TABLE["hz"].values, _HZ_CAL_TABLE["ms"].values))


def wind_at_frame(time_sec, ramp_duration_s, max_frequency_hz):
    if ramp_duration_s is None or max_frequency_hz is None:
        return None, None
    t = min(float(time_sec), float(ramp_duration_s))
    hz = float(max_frequency_hz) * (t / float(ramp_duration_s))
    ms = hz_to_ms(hz)
    return round(hz, 4), (round(ms, 4) if ms is not None else None)


def build_timestamp_map(all_files):
    mtimes = [os.path.getmtime(p) for p in all_files]
    t0 = mtimes[0]
    times = [t - t0 for t in mtimes]
    phases = []
    in_phase2 = False
    for i, _ in enumerate(times):
        if not in_phase2 and i > 0:
            if times[i] - times[i - 1] < 0.6:
                in_phase2 = True
        phases.append("P2" if in_phase2 else "P1")
    return times, phases


# =============================================================================
# GEOMETRY LOADING
# =============================================================================

def candidate_results_dirs(row: Dict) -> List[str]:
    
    names = []
    for name in (row.get("tiff_folder_name"), row.get("experiment_id")):
        if name and name not in names:
            names.append(name)

    bases = []
    def add_base(b):
        if b and b not in bases:
            bases.append(b)

    add_base(BASE_OUT_DIR)

    folder = row.get("folder_path", "")
    if folder:
        # folder = .../Camera/recordings/exp_x -> camera_root = .../Camera
        recordings_dir = os.path.dirname(os.path.normpath(folder))
        camera_root = os.path.dirname(recordings_dir)
        add_base(os.path.join(camera_root, "Processed"))

    # Excel usually lives in .../Camera/excels/file.xlsx, so parent of excels is Camera.
    excel_dir = os.path.dirname(os.path.abspath(EXPERIMENT_EXCEL))
    excel_parent = os.path.dirname(excel_dir)
    add_base(os.path.join(excel_parent, "Processed"))

    out = []
    for b in bases:
        for name in names:
            out.append(os.path.join(b, f"results_{name}"))
    return out


def get_results_dir(row: Dict) -> str:
    candidates = candidate_results_dirs(row)
    for d in candidates:
        if os.path.isdir(os.path.join(d, "geometry")):
            return d
    # Return first candidate for clear error messages if nothing exists.
    return candidates[0]


def get_geometry_dir(row: Dict) -> str:
    return os.path.join(get_results_dir(row), "geometry")


def _extract_perspective_from_dict(d: Dict):
    # Supports geometry_config.json or perspective.json produced by earlier script.
    candidates = [d]
    for key in ("perspective", "calibration"):
        if isinstance(d.get(key), dict):
            candidates.append(d[key])
    for dd in candidates:
        M = dd.get("M") or dd.get("matrix") or dd.get("perspective_matrix")
        frame_dims = dd.get("frame_dims") or dd.get("out_dims") or dd.get("cal_dims")
        mm_per_pixel = dd.get("mm_per_pixel")
        if M is not None:
            M = np.asarray(M, dtype=np.float32)
            if M.shape == (3, 3):
                if frame_dims is not None and len(frame_dims) == 2:
                    frame_dims = tuple(int(v) for v in frame_dims)
                else:
                    frame_dims = None
                return M, frame_dims, mm_per_pixel
    return None, None, None


def _extract_pipe_from_dict(d: Dict):
    candidates = [d]
    for key in ("pipe", "pipe_reference", "analysis_zone"):
        if isinstance(d.get(key), dict):
            candidates.append(d[key])
    for dd in candidates:
        if all(k in dd for k in ("cx", "cy", "r")):
            cx = int(round(float(dd["cx"])))
            cy = int(round(float(dd["cy"])))
            r = int(round(float(dd["r"])))
            x_left = float(dd.get("x_zone_left", cx - 1.09 * r))
            x_right = float(dd.get("x_zone_right", cx + 1.09 * r))
            return Zone(cx, cy, r, x_left, x_right)
        if all(k in dd for k in ("center_x", "center_y", "radius")):
            cx = int(round(float(dd["center_x"])))
            cy = int(round(float(dd["center_y"])))
            r = int(round(float(dd["radius"])))
            x_left = float(dd.get("x_zone_left", cx - 1.09 * r))
            x_right = float(dd.get("x_zone_right", cx + 1.09 * r))
            return Zone(cx, cy, r, x_left, x_right)
    return None


def _extract_contacts_from_dict(d: Dict):
    candidates = [d]
    for key in ("contact_points", "closing_points"):
        if isinstance(d.get(key), dict):
            candidates.append(d[key])
    for dd in candidates:
        # Per-frame first/last contact x values.
        keys = set(dd.keys())
        if {"first_left_x", "first_right_x", "last_left_x", "last_right_x"}.issubset(keys):
            return {
                "first_left_x": float(dd["first_left_x"]),
                "first_right_x": float(dd["first_right_x"]),
                "last_left_x": float(dd["last_left_x"]),
                "last_right_x": float(dd["last_right_x"]),
            }
        if {"first", "last"}.issubset(keys):
            f = dd["first"]
            l = dd["last"]
            return {
                "first_left_x": float(f.get("left_x", f["left"][0] if isinstance(f.get("left"), list) else f.get("left"))),
                "first_right_x": float(f.get("right_x", f["right"][0] if isinstance(f.get("right"), list) else f.get("right"))),
                "last_left_x": float(l.get("left_x", l["left"][0] if isinstance(l.get("left"), list) else l.get("left"))),
                "last_right_x": float(l.get("right_x", l["right"][0] if isinstance(l.get("right"), list) else l.get("right"))),
            }
        # Format written by 00_geometry_setup_from_v14_per_row_cal.py:
        # {
        #   "first_frame": {"left_x": ..., "right_x": ...},
        #   "last_frame":  {"left_x": ..., "right_x": ...},
        #   "interpolation": {"left_x_by_frame": [...], "right_x_by_frame": [...]}
        # }
        if {"first_frame", "last_frame"}.issubset(keys):
            f = dd["first_frame"]
            l = dd["last_frame"]
            if f.get("left_x") is None or f.get("right_x") is None or l.get("left_x") is None or l.get("right_x") is None:
                return None
            out = {
                "first_left_x": float(f["left_x"]),
                "first_right_x": float(f["right_x"]),
                "last_left_x": float(l["left_x"]),
                "last_right_x": float(l["right_x"]),
            }
            interp = dd.get("interpolation")
            if isinstance(interp, dict):
                if interp.get("left_x_by_frame") is not None and interp.get("right_x_by_frame") is not None:
                    out["left_x_by_frame"] = interp.get("left_x_by_frame")
                    out["right_x_by_frame"] = interp.get("right_x_by_frame")
            return out
        if {"left_x", "right_x"}.issubset(keys):
            # Same contacts for all frames.
            return {
                "first_left_x": float(dd["left_x"]),
                "first_right_x": float(dd["right_x"]),
                "last_left_x": float(dd["left_x"]),
                "last_right_x": float(dd["right_x"]),
            }
    return None


def load_geometry(row: Dict):
    geom_dir = get_geometry_dir(row)
    if not os.path.isdir(geom_dir):
        raise FileNotFoundError(f"Missing geometry folder: {geom_dir}")

    master = os.path.join(geom_dir, "geometry_config.json")
    cfg = load_json(master) if os.path.isfile(master) else {}

    M, frame_dims, mm_per_pixel = _extract_perspective_from_dict(cfg)
    zone = _extract_pipe_from_dict(cfg)
    contacts = _extract_contacts_from_dict(cfg)

    # Fallback separate files.
    for name in ("perspective.json", "calibration_data.json"):
        p = os.path.join(geom_dir, name)
        if M is None and os.path.isfile(p):
            M, frame_dims, mm2 = _extract_perspective_from_dict(load_json(p))
            mm_per_pixel = mm_per_pixel if mm_per_pixel is not None else mm2

    for name in ("pipe_reference.json", "analysis_zone.json"):
        p = os.path.join(geom_dir, name)
        if zone is None and os.path.isfile(p):
            zone = _extract_pipe_from_dict(load_json(p))

    p = os.path.join(geom_dir, "contact_points.json")
    if contacts is None and os.path.isfile(p):
        contacts = _extract_contacts_from_dict(load_json(p))

    # Fallback to old v14 analysis_zone.json in result root.
    old_zone = os.path.join(get_results_dir(row), "analysis_zone.json")
    if zone is None and os.path.isfile(old_zone):
        zone = _extract_pipe_from_dict(load_json(old_zone))

    # Fallback to old v14 calibration file in result root or base out.
    for p in [os.path.join(get_results_dir(row), "calibration_data.json"), os.path.join(BASE_OUT_DIR, "calibration_data.json")]:
        if M is None and os.path.isfile(p):
            M, frame_dims, mm2 = _extract_perspective_from_dict(load_json(p))
            mm_per_pixel = mm_per_pixel if mm_per_pixel is not None else mm2

    if zone is None:
        raise RuntimeError(f"Could not load pipe/analysis zone from geometry folder: {geom_dir}")
    if contacts is None:
        print(f"WARNING: missing contact_points.json for {row['experiment_id']} -> automatic profile ends only.")

    return {
        "geometry_dir": geom_dir,
        "M": M,
        "frame_dims": frame_dims,
        "mm_per_pixel": mm_per_pixel,
        "zone_full": zone,
        "contacts": contacts,
        "raw_config": cfg,
    }


# =============================================================================
# IMAGE / GEOMETRY HELPERS
# =============================================================================

def make_crop(shape, zone: Zone) -> CropInfo:
    h, w = shape[:2]
    x0 = max(0, int(np.floor(zone.x_left)) - CROP_PAD_X)
    x1 = min(w, int(np.ceil(zone.x_right)) + CROP_PAD_X)
    y_crown = zone.cy - zone.r
    y0 = max(0, int(y_crown) - CROP_TOP_PAD)
    y1 = min(h, int(zone.cy + CROP_BOTTOM_PAD))
    if y1 <= y0 or x1 <= x0:
        raise RuntimeError(f"Bad crop: {(x0, y0, x1, y1)} from image shape {shape}")
    return CropInfo(x0, y0, x1, y1)


def crop_image(img: np.ndarray, crop: CropInfo) -> np.ndarray:
    return img[crop.y0:crop.y1, crop.x0:crop.x1]


def zone_to_crop(zone: Zone, crop: CropInfo) -> Zone:
    return Zone(
        cx=zone.cx - crop.x0,
        cy=zone.cy - crop.y0,
        r=zone.r,
        x_left=zone.x_left - crop.x0,
        x_right=zone.x_right - crop.x0,
    )


def contacts_to_crop(contacts: Optional[Dict], crop: CropInfo, total_frames: int):
    if contacts is None:
        return None, None

    # Prefer already saved per-frame interpolation if present.
    if contacts.get("left_x_by_frame") is not None and contacts.get("right_x_by_frame") is not None:
        left = np.asarray(contacts["left_x_by_frame"], dtype=float) - crop.x0
        right = np.asarray(contacts["right_x_by_frame"], dtype=float) - crop.x0
        if len(left) == total_frames and len(right) == total_frames:
            return left, right

    # Otherwise rebuild the same first-to-last interpolation.
    left = np.interp(
        np.arange(total_frames), [0, total_frames - 1],
        [contacts["first_left_x"] - crop.x0, contacts["last_left_x"] - crop.x0]
    )
    right = np.interp(
        np.arange(total_frames), [0, total_frames - 1],
        [contacts["first_right_x"] - crop.x0, contacts["last_right_x"] - crop.x0]
    )
    return left, right


def pipe_arc_y_for_columns(width: int, zone: Zone) -> np.ndarray:
    xs = np.arange(width, dtype=np.float32)
    dx = xs - float(zone.cx)
    y = np.full(width, np.nan, dtype=np.float32)
    ok = np.abs(dx) <= zone.r
    y[ok] = zone.cy - np.sqrt(np.maximum(zone.r * zone.r - dx[ok] * dx[ok], 0.0))
    return y


def make_valid_keep_mask(shape, zone: Zone) -> np.ndarray:
    h, w = shape[:2]
    keep = np.ones((h, w), dtype=bool)
    y_arc = pipe_arc_y_for_columns(w, zone)
    for x in range(w):
        ya = y_arc[x]
        if not np.isfinite(ya):
            keep[:, x] = False
            continue
        keep[int(min(h, max(0, ya + PIPE_TOLERANCE_PX + 1))):, x] = False
        if USE_PIPE_BAND_MASK:
            y_low = int(max(0, np.floor(ya - PIPE_BAND_MARGIN_PX)))
            y_high = int(min(h, np.ceil(ya + PIPE_BAND_MARGIN_PX + 1)))
            keep[y_low:y_high, x] = False
    return keep


def preprocess(gray: np.ndarray) -> np.ndarray:
    out = gray.copy()
    if USE_CLAHE:
        clahe = cv2.createCLAHE(clipLimit=CLAHE_CLIP_LIMIT, tileGridSize=(CLAHE_TILE_GRID, CLAHE_TILE_GRID))
        out = clahe.apply(out)
    k = int(GAUSS_BLUR_KSIZE)
    if k > 1:
        if k % 2 == 0:
            k += 1
        out = cv2.GaussianBlur(out, (k, k), 0)
    return out


def smooth_y(y: np.ndarray) -> np.ndarray:
    y = np.asarray(y, dtype=np.float32)
    if not SMOOTH_PROFILE or len(y) < 7:
        return y
    if SCIPY_OK:
        w = min(SG_WINDOW, len(y))
        if w % 2 == 0:
            w -= 1
        w = max(5, w)
        p = min(SG_POLYORDER, w - 2)
        try:
            return savgol_filter(y, w, p).astype(np.float32)
        except Exception:
            pass
    k = min(9, len(y))
    if k % 2 == 0:
        k -= 1
    kernel = np.ones(k, dtype=np.float32) / k
    pad = k // 2
    yp = np.pad(y, (pad, pad), mode="edge")
    return np.convolve(yp, kernel, mode="valid").astype(np.float32)


def morph_clean(mask: np.ndarray) -> np.ndarray:
    m = (mask > 0).astype(np.uint8) * 255
    if OPEN_KSIZE > 1:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (OPEN_KSIZE, OPEN_KSIZE))
        m = cv2.morphologyEx(m, cv2.MORPH_OPEN, k, iterations=1)
    if CLOSE_KSIZE > 1:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (CLOSE_KSIZE, CLOSE_KSIZE))
        m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k, iterations=1)
    return m


def largest_relevant_component(mask: np.ndarray, zone: Zone) -> np.ndarray:
    m = (mask > 0).astype(np.uint8)
    n, labels, stats, cents = cv2.connectedComponentsWithStats(m, 8)
    if n <= 1:
        return np.zeros_like(mask)
    best = -1
    best_score = -1.0
    x_mid = float(zone.cx)
    for lab in range(1, n):
        area = stats[lab, cv2.CC_STAT_AREA]
        if area < MIN_COMPONENT_AREA_PX:
            continue
        cx_comp, cy_comp = cents[lab]
        score = area - 0.3 * abs(cx_comp - x_mid)
        if score > best_score:
            best_score = score
            best = lab
    if best < 0:
        return np.zeros_like(mask)
    return ((labels == best).astype(np.uint8) * 255)


# =============================================================================
# PROFILE EXTRACTION
# =============================================================================

def interpolate_profile(xs, ys, close_left=None, close_right=None, y_pipe_col=None):
    if len(xs) < 4:
        return np.array([], dtype=np.float32), np.array([], dtype=np.float32)
    xs = np.asarray(xs, dtype=np.float32)
    ys = np.asarray(ys, dtype=np.float32)
    order = np.argsort(xs)
    xs, ys = xs[order], ys[order]

    unique_x, unique_y = [], []
    for x in np.unique(xs):
        vals = ys[xs == x]
        unique_x.append(x)
        unique_y.append(float(np.median(vals)))
    xs = np.asarray(unique_x, dtype=np.float32)
    ys = np.asarray(unique_y, dtype=np.float32)
    if len(xs) < 4:
        return np.array([], dtype=np.float32), np.array([], dtype=np.float32)

    # Optional v14-style manual close to pipe-contact x positions.
    if close_left is not None and y_pipe_col is not None:
        cl = int(round(close_left))
        if 0 <= cl < len(y_pipe_col) and np.isfinite(y_pipe_col[cl]) and cl < xs[0]:
            x_join = np.arange(cl, int(np.floor(xs[0])), dtype=np.float32)
            if len(x_join) > 0:
                y_join = np.linspace(float(y_pipe_col[cl]), float(ys[0]), len(x_join)).astype(np.float32)
                xs = np.concatenate([x_join, xs])
                ys = np.concatenate([y_join, ys])
    if close_right is not None and y_pipe_col is not None:
        cr = int(round(close_right))
        if 0 <= cr < len(y_pipe_col) and np.isfinite(y_pipe_col[cr]) and cr > xs[-1]:
            x_join = np.arange(int(np.ceil(xs[-1])) + 1, cr + 1, dtype=np.float32)
            if len(x_join) > 0:
                y_join = np.linspace(float(ys[-1]), float(y_pipe_col[cr]), len(x_join)).astype(np.float32)
                xs = np.concatenate([xs, x_join])
                ys = np.concatenate([ys, y_join])

    x_full = np.arange(int(np.ceil(xs[0])), int(np.floor(xs[-1])) + 1, dtype=np.float32)
    if len(x_full) < 4:
        return np.array([], dtype=np.float32), np.array([], dtype=np.float32)
    y_full = np.interp(x_full, xs, ys).astype(np.float32)
    y_full = smooth_y(y_full)
    return x_full, y_full


def profile_from_edge_columns(edge_mask: np.ndarray, zone: Zone, mode: str,
                              close_left=None, close_right=None,
                              intensity_img: Optional[np.ndarray] = None,
                              top_search_px: int = 12,
                              brightness_weight: float = 0.45):
    """
    Extract one y-value per image column from Canny edges.

    Modes:
      - top: choose a candidate near the highest edge, but also prefer bright edge pixels.
             This avoids selecting a single highest noise/glare pixel when a nearby brighter
             surface edge exists.
      - under: choose the down-most edge candidate.
      - median: choose the median candidate.

    For top mode, the score is:
        score = normalized_height_priority + brightness_weight * normalized_brightness

    where normalized_height_priority is strongest for the highest candidate in the upper band.
    """
    h, w = edge_mask.shape[:2]
    rows = np.arange(h)
    y_arc = pipe_arc_y_for_columns(w, zone)
    x_lo = max(0, int(np.floor(zone.x_left)))
    x_hi = min(w - 1, int(np.ceil(zone.x_right)))
    xs, ys = [], []

    for x in range(x_lo, x_hi + 1):
        ya = y_arc[x]
        if not np.isfinite(ya):
            continue

        col = edge_mask[:, x] > 0
        candidates = rows[col & (rows <= ya + PIPE_TOLERANCE_PX)]
        if len(candidates) == 0:
            continue

        if mode == "median":
            y = candidates[len(candidates) // 2]

        elif mode == "under":
            y = candidates[-1]

        else:
            # TOP + BRIGHTNESS mode.
            # Start from the highest edge, but search a small vertical band below it.
            # This still follows the top surface, while preferring the brightest real surface edge.
            top_y = int(candidates[0])
            band = candidates[candidates <= top_y + int(top_search_px)]
            if len(band) == 0:
                band = candidates[:min(5, len(candidates))]

            if intensity_img is not None:
                vals = intensity_img[band, x].astype(np.float32)
                if float(vals.max()) > float(vals.min()):
                    bright_score = (vals - vals.min()) / (vals.max() - vals.min())
                else:
                    bright_score = np.zeros_like(vals, dtype=np.float32)

                # Highest candidate gets height_score=1; lower candidates decay to 0.
                denom = max(1.0, float(band[-1] - band[0]))
                height_score = 1.0 - ((band.astype(np.float32) - float(band[0])) / denom)

                score = height_score + float(brightness_weight) * bright_score
                y = int(band[int(np.argmax(score))])
            else:
                # fallback: median of first few upper candidates is safer than a single top pixel
                y = int(np.median(band[:min(5, len(band))]))

        xs.append(float(x))
        ys.append(float(y))

    return interpolate_profile(xs, ys, close_left, close_right, y_arc)



def profile_from_intensity_rise(gray: np.ndarray, zone: Zone, close_left=None, close_right=None,
                                black_threshold: int = INTENSITY_RISE_BLACK_THRESHOLD,
                                rise_threshold: int = INTENSITY_RISE_DELTA):
    """
    Extract top surface using vertical intensity-rise logic instead of Canny top edge.

    For each column:
      1. Scan downward from the top of the analysis crop to the pipe arc.
      2. Ignore black/background pixels until the first non-black pixel is found.
      3. Continue downward and compare adjacent pixels.
      4. Place the outline on the first lower pixel where:
             gray[y+1, x] > gray[y, x] + rise_threshold

    Therefore the outline is placed over the brighter lower pixel and under the
    darker/less-bright pixel immediately above it.
    """
    h, w = gray.shape[:2]
    y_arc = pipe_arc_y_for_columns(w, zone)
    x_lo = max(0, int(np.floor(zone.x_left)))
    x_hi = min(w - 1, int(np.ceil(zone.x_right)))
    xs, ys = [], []

    for x in range(x_lo, x_hi + 1):
        ya = y_arc[x]
        if not np.isfinite(ya):
            continue

        y_start = max(0, int(INTENSITY_RISE_MIN_START_Y_OFFSET))
        y_stop = int(min(h - 2, ya + PIPE_TOLERANCE_PX))
        if y_stop <= y_start:
            continue

        started = False
        chosen_y = None

        for yy in range(y_start, y_stop):
            current = int(gray[yy, x])
            below = int(gray[yy + 1, x])

            if not started:
                if current > int(black_threshold):
                    started = True
                continue

            if below > current + int(rise_threshold):
                chosen_y = yy + 1
                break

        if chosen_y is not None:
            xs.append(float(x))
            ys.append(float(chosen_y))

    return interpolate_profile(xs, ys, close_left, close_right, y_arc)

def profile_from_filled_mask(mask: np.ndarray, zone: Zone, mode: str, close_left=None, close_right=None):
    h, w = mask.shape[:2]
    rows = np.arange(h)
    y_arc = pipe_arc_y_for_columns(w, zone)
    x_lo = max(0, int(np.floor(zone.x_left)))
    x_hi = min(w - 1, int(np.ceil(zone.x_right)))
    xs, ys = [], []
    for x in range(x_lo, x_hi + 1):
        ya = y_arc[x]
        if not np.isfinite(ya):
            continue
        col = mask[:, x] > 0
        candidates = rows[col & (rows <= ya + PIPE_TOLERANCE_PX)]
        if len(candidates) == 0:
            continue
        y = candidates[-1] if mode == "under" else candidates[0]
        xs.append(float(x)); ys.append(float(y))
    return interpolate_profile(xs, ys, close_left, close_right, y_arc)


# =============================================================================
# DETECTION METHODS
# =============================================================================

def _contour_mode_for_frame(use_under: bool) -> str:
    return "under" if use_under else "top"


def method_v14_canny_median(gray, empty, zone, keep, close_left, close_right, use_under=False):
    src = preprocess(gray)
    edges = cv2.Canny(src, CANNY_LOW, CANNY_HIGH)
    edges[~keep] = 0
    if CANNY_DILATE_KSIZE > 1:
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (CANNY_DILATE_KSIZE, CANNY_DILATE_KSIZE))
        edges = cv2.dilate(edges, k, iterations=1)
    mode = "under" if use_under else "median"
    x, y = profile_from_edge_columns(edges, zone, mode=mode, close_left=close_left, close_right=close_right, intensity_img=src)
    return x, y, edges, "edge"


def method_canny_outermost(gray, empty, zone, keep, close_left, close_right, use_under=False):
    src = preprocess(gray)

    # AFTER the height-drop switch: use down-most / under Canny exactly as before.
    if use_under:
        edges = cv2.Canny(src, CANNY_LOW, CANNY_HIGH)
        edges[~keep] = 0
        if CANNY_DILATE_KSIZE > 1:
            k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (CANNY_DILATE_KSIZE, CANNY_DILATE_KSIZE))
            edges = cv2.dilate(edges, k, iterations=1)
        x, y = profile_from_edge_columns(edges, zone, mode="under", close_left=close_left, close_right=close_right, intensity_img=src)
        return x, y, edges, "edge"

    # BEFORE the height-drop switch: use the intensity-rise rule for the top outline.
    # Evidence image is the preprocessed intensity image thresholded only for visualization.
    x, y = profile_from_intensity_rise(src, zone, close_left=close_left, close_right=close_right)
    evidence = np.zeros_like(src, dtype=np.uint8)
    evidence[src > INTENSITY_RISE_BLACK_THRESHOLD] = 255
    evidence[~keep] = 0
    return x, y, evidence, "edge"

def method_white_global_otsu(gray, empty, zone, keep, close_left, close_right, use_under=False):
    src = preprocess(gray)
    src2 = src.copy()
    src2[~keep] = 0
    _, m = cv2.threshold(src2, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    m[~keep] = 0
    comp = largest_relevant_component(morph_clean(m), zone)
    x, y = profile_from_filled_mask(comp, zone, _contour_mode_for_frame(use_under), close_left, close_right)
    return x, y, comp, "mask"


def method_white_adaptive(gray, empty, zone, keep, close_left, close_right, use_under=False):
    src = preprocess(gray)
    bs = int(ADAPTIVE_BLOCK_SIZE)
    if bs % 2 == 0:
        bs += 1
    bs = max(3, bs)
    m = cv2.adaptiveThreshold(src, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, bs, ADAPTIVE_C)
    m[~keep] = 0
    comp = largest_relevant_component(morph_clean(m), zone)
    x, y = profile_from_filled_mask(comp, zone, _contour_mode_for_frame(use_under), close_left, close_right)
    return x, y, comp, "mask"


def method_empty_diff(gray, empty, zone, keep, close_left, close_right, use_under=False):
    diff = cv2.absdiff(gray, empty)
    diff = cv2.GaussianBlur(diff, (5, 5), 0)
    _, m = cv2.threshold(diff, DIFF_THRESHOLD, 255, cv2.THRESH_BINARY)
    m[~keep] = 0
    comp = largest_relevant_component(morph_clean(m), zone)
    x, y = profile_from_filled_mask(comp, zone, _contour_mode_for_frame(use_under), close_left, close_right)
    return x, y, comp, "mask"


def method_hybrid_white_and_diff(gray, empty, zone, keep, close_left, close_right, use_under=False):
    src = preprocess(gray)
    _, bright = cv2.threshold(src, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    diff = cv2.absdiff(gray, empty)
    _, dmask = cv2.threshold(diff, DIFF_THRESHOLD, 255, cv2.THRESH_BINARY)
    m = cv2.bitwise_or(bright, dmask)
    m[~keep] = 0
    comp = largest_relevant_component(morph_clean(m), zone)
    x, y = profile_from_filled_mask(comp, zone, _contour_mode_for_frame(use_under), close_left, close_right)
    return x, y, comp, "mask"


METHOD_FUNCS = {
    "v14_canny_median_column": method_v14_canny_median,
    "canny_outermost_column": method_canny_outermost,
    "white_global_otsu_contour": method_white_global_otsu,
    "white_adaptive_contour": method_white_adaptive,
    "empty_diff_contour": method_empty_diff,
    "hybrid_white_and_diff_contour": method_hybrid_white_and_diff,
}


# =============================================================================
# METRICS AND AOR
# =============================================================================

def pipe_arc_y(x_query, zone: Zone):
    dx = np.asarray(x_query, dtype=float) - zone.cx
    out = np.full_like(dx, np.nan, dtype=float)
    ok = np.abs(dx) <= zone.r
    out[ok] = zone.cy - np.sqrt(np.maximum(zone.r**2 - dx[ok]**2, 0))
    return out


def calculate_metrics(x_dust, y_dust_smooth, zone: Zone, mm_per_pixel, fixed_center_x_px=None):
    if len(x_dust) == 0:
        return None
    zm = (x_dust >= zone.x_left) & (x_dust <= zone.x_right)
    x_dust = x_dust[zm]
    y_dust_smooth = y_dust_smooth[zm]
    if len(x_dust) < 4:
        return None

    y_arc = pipe_arc_y(x_dust, zone)
    valid = np.isfinite(y_arc)
    if not np.any(valid):
        return None
    x_c = x_dust[valid]
    yd = y_dust_smooth[valid]
    yp = y_arc[valid]
    height = np.maximum(yp - yd, 0)

    if len(x_c) < 4 or float(np.max(height)) <= 0:
        return None

    area_px = float(np.trapezoid(height, x_c))
    max_height_px = float(np.max(height))
    peak_idx = int(np.argmax(height))
    peak_x_px = float(x_c[peak_idx])

    w_mask = height > 1.0
    full_w_px = float(x_c[np.where(w_mask)[0][-1]] - x_c[np.where(w_mask)[0][0]]) if np.any(w_mask) else 0.0

    fwhm_px = 0.0
    if max_height_px > 0:
        hm = height >= max_height_px / 2.0
        if np.any(hm):
            hi = np.where(hm)[0]
            fwhm_px = float(x_c[hi[-1]] - x_c[hi[0]])

    dynamic_centroid_x_px = float(np.trapezoid(x_c * height, x_c) / np.trapezoid(height, x_c)) if area_px > 0 else peak_x_px
    center_x_px = dynamic_centroid_x_px if fixed_center_x_px is None else float(fixed_center_x_px)

    if np.any(w_mask):
        wi = np.where(w_mask)[0]
        left_width_px = float(center_x_px - x_c[wi[0]])
        right_width_px = float(x_c[wi[-1]] - center_x_px)
        asymmetry_fixed_center = (left_width_px / right_width_px) if right_width_px > 0 else None
    else:
        left_width_px = right_width_px = asymmetry_fixed_center = None

    # Pipe-crown-reference AoR, adapted from v14.
    y_ref = float(zone.cy - zone.r)
    angle_left = angle_right = angle_mean = None
    angle_left_n = angle_right_n = 0
    x_left_intersect = x_right_intersect = None
    left_line = right_line = None

    if max_height_px >= AOR_MIN_HEIGHT_PX and len(x_c) >= 10:
        d = yd - y_ref
        peak_i = int(np.argmin(yd))

        def _interp_crossing(x1, y1, x2, y2, y0):
            den = (y2 - y1)
            if abs(den) < 1e-12:
                return float((x1 + x2) / 2.0)
            t = (y0 - y1) / den
            t = max(0.0, min(1.0, float(t)))
            return float(x1 + t * (x2 - x1))

        left_cross_candidates = []
        for i in range(0, max(0, peak_i)):
            if np.isfinite(d[i]) and np.isfinite(d[i+1]) and (d[i] == 0 or d[i] * d[i+1] <= 0):
                left_cross_candidates.append((i, _interp_crossing(x_c[i], yd[i], x_c[i+1], yd[i+1], y_ref)))
        if left_cross_candidates:
            _, x_left_intersect = left_cross_candidates[-1]

        right_cross_candidates = []
        for i in range(max(0, peak_i), len(x_c)-1):
            if np.isfinite(d[i]) and np.isfinite(d[i+1]) and (d[i] == 0 or d[i] * d[i+1] <= 0):
                right_cross_candidates.append((i, _interp_crossing(x_c[i], yd[i], x_c[i+1], yd[i+1], y_ref)))
        if right_cross_candidates:
            _, x_right_intersect = right_cross_candidates[0]

        if x_left_intersect is None and peak_i > 1:
            li = int(np.argmin(np.abs(d[:peak_i])))
            x_left_intersect = float(x_c[li])
        if x_right_intersect is None and peak_i < len(x_c)-2:
            ri_rel = int(np.argmin(np.abs(d[peak_i:])))
            x_right_intersect = float(x_c[peak_i + ri_rel])

        ref_height = y_ref - yd
        h_ref_max = float(np.nanmax(ref_height)) if np.any(np.isfinite(ref_height)) else 0.0

        def _fit_line_y_on_x(xf, yf):
            xf = np.asarray(xf, dtype=float)
            yf = np.asarray(yf, dtype=float)
            good = np.isfinite(xf) & np.isfinite(yf)
            xf, yf = xf[good], yf[good]
            if len(xf) < 2 or np.ptp(xf) < 1e-6:
                return None
            m, b = np.polyfit(xf, yf, 1)
            resid = yf - (m * xf + b)
            rms = float(np.sqrt(np.mean(resid**2))) if len(resid) else np.inf
            return float(m), float(b), rms

        def _best_continuous_window(side_indices, idx0, side):
            side_indices = np.asarray(side_indices, dtype=int)
            side_indices = side_indices[(side_indices >= 0) & (side_indices < len(x_c))]
            if len(side_indices) < AOR_TRACE_MIN_POINTS:
                return None
            pos0 = int(np.argmin(np.abs(side_indices - idx0)))
            min_pts = max(AOR_TRACE_MIN_POINTS, AOR_LOCAL_MIN_POINTS_FALLBACK)
            yy = yd[side_indices].astype(float)
            if len(yy) >= 5:
                curv = np.diff(yy, n=2)
                noise = 1.4826 * np.median(np.abs(curv - np.median(curv))) if len(curv) else 1.0
                noise = float(max(1.0, noise))
            else:
                noise = 1.0
            best = None
            best_score = -np.inf
            for a in range(0, pos0 + 1):
                for bpos in range(pos0, len(side_indices)):
                    n = bpos - a + 1
                    if n < min_pts:
                        continue
                    inds = side_indices[a:bpos+1]
                    fit = _fit_line_y_on_x(x_c[inds], yd[inds])
                    if fit is None:
                        continue
                    m, bfit, rms = fit
                    if side == "left" and m >= 0:
                        continue
                    if side == "right" and m <= 0:
                        continue
                    vertical_span = float(np.nanmax(yd[inds]) - np.nanmin(yd[inds]))
                    if h_ref_max > 0 and vertical_span < AOR_TRACE_MIN_VERTICAL_FRAC * h_ref_max:
                        continue
                    rms_limit = max(2.0, AOR_TRACE_MAX_RMS_FACTOR * noise)
                    if rms > rms_limit and n > min_pts:
                        continue
                    score = (vertical_span * np.sqrt(n)) / (1.0 + rms)
                    if score > best_score:
                        best_score = score
                        best = (inds, m, bfit, rms)
            if best is None:
                half = max(min_pts // 2, 3)
                a = max(0, pos0 - half)
                bpos = min(len(side_indices)-1, pos0 + half)
                inds = side_indices[a:bpos+1]
                fit = _fit_line_y_on_x(x_c[inds], yd[inds])
                if fit is None:
                    return None
                m, bfit, rms = fit
                best = (inds, m, bfit, rms)
            return best

        def _fit_side(side):
            if h_ref_max <= 0:
                return None, 0, None
            if side == "left":
                if x_left_intersect is None:
                    return None, 0, None
                x0 = float(x_left_intersect)
                idx0 = int(np.argmin(np.abs(x_c - x0)))
                side_indices = np.arange(0, peak_i + 1, dtype=int)
            else:
                if x_right_intersect is None:
                    return None, 0, None
                x0 = float(x_right_intersect)
                idx0 = int(np.argmin(np.abs(x_c - x0)))
                side_indices = np.arange(peak_i, len(x_c), dtype=int)
            y0 = float(y_ref)
            best = _best_continuous_window(side_indices, idx0, side)
            if best is None:
                return None, 0, None
            inds, _, _, _ = best
            xf = x_c[inds].astype(float)
            yf = yd[inds].astype(float)
            dx = xf - x0
            dy = yf - y0
            good = np.isfinite(dx) & np.isfinite(dy) & (np.abs(dx) > 1e-6)
            if np.sum(good) < AOR_LOCAL_MIN_POINTS_FALLBACK:
                return None, int(np.sum(good)), None
            xf, yf, dx, dy = xf[good], yf[good], dx[good], dy[good]
            slopes = dy / dx
            slopes = slopes[np.isfinite(slopes)]
            if len(slopes) < AOR_LOCAL_MIN_POINTS_FALLBACK:
                return None, int(len(slopes)), None
            m = float(np.median(slopes))
            if (side == "left" and m >= 0) or (side == "right" and m <= 0):
                m = float(np.sum(dx * dy) / np.sum(dx * dx))
            bfit = float(y0 - m * x0)
            angle = float(np.degrees(np.arctan(abs(m))))
            x1 = float(np.nanmin(xf)); x2 = float(np.nanmax(xf))
            y1 = float(y0 + m * (x1 - x0)); y2 = float(y0 + m * (x2 - x0))
            return angle, int(len(xf)), (x1, y1, x2, y2, float(m), float(bfit))

        angle_left, angle_left_n, left_line = _fit_side("left")
        angle_right, angle_right_n, right_line = _fit_side("right")
        vals = [v for v in (angle_left, angle_right) if v is not None]
        angle_mean = float(np.mean(vals)) if vals else None

    def _mm(v):
        return v * mm_per_pixel if mm_per_pixel and v is not None else None
    def _mm2(v):
        return v * (mm_per_pixel ** 2) if mm_per_pixel and v is not None else None

    return {
        "area_pixels": area_px,
        "max_height_px": max_height_px,
        "full_width_px": full_w_px,
        "fwhm_px": fwhm_px,
        "peak_x_px": peak_x_px,
        "dynamic_centroid_x_px": dynamic_centroid_x_px,
        "fixed_center_x_px": center_x_px,
        "left_width_from_fixed_center_px": left_width_px,
        "right_width_from_fixed_center_px": right_width_px,
        "asymmetry_fixed_center": asymmetry_fixed_center,
        "max_height_mm": _mm(max_height_px),
        "area_mm2": _mm2(area_px),
        "full_width_mm": _mm(full_w_px),
        "fwhm_mm": _mm(fwhm_px),
        "fixed_center_x_mm": _mm(center_x_px),
        "dynamic_centroid_x_mm": _mm(dynamic_centroid_x_px),
        "angle_left_deg": angle_left,
        "angle_right_deg": angle_right,
        "angle_mean_deg": angle_mean,
        "angle_left_n": angle_left_n,
        "angle_right_n": angle_right_n,
        "aor_reference_y_px": y_ref,
        "aor_left_intersection_x_px": x_left_intersect,
        "aor_right_intersection_x_px": x_right_intersect,
        "aor_left_line": left_line,
        "aor_right_line": right_line,
        "x_profile": x_c,
        "height_profile": height,
    }


# =============================================================================
# OUTPUT / VISUALS
# =============================================================================

def draw_pipe_and_zone(vis, zone: Zone):
    h, w = vis.shape[:2]
    y_arc = pipe_arc_y_for_columns(w, zone)
    pts = []
    for x, y in enumerate(y_arc):
        if np.isfinite(y) and 0 <= y < h:
            pts.append((x, int(round(y))))
    if len(pts) > 1:
        cv2.polylines(vis, [np.asarray(pts, np.int32)], False, (0, 0, 255), 1)
    for xz in [zone.x_left, zone.x_right]:
        xi = int(round(xz))
        if 0 <= xi < w:
            cv2.line(vis, (xi, 0), (xi, h - 1), (255, 128, 0), 1)


def overlay_result(gray, method_name, frame_num, x, y, evidence, evidence_kind, zone, met, wind_ms=None):
    base = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    draw_pipe_and_zone(base, zone)
    if evidence is not None and np.any(evidence):
        if evidence_kind == "edge":
            base[evidence > 0] = (0, 180, 0)
        else:
            tint = base.copy()
            tint[evidence > 0] = (80, 80, 180)
            base = cv2.addWeighted(base, 0.72, tint, 0.28, 0)
    if len(x) > 1:
        pts = np.column_stack([x, y]).astype(np.int32)
        cv2.polylines(base, [pts], False, (0, 255, 255), 2)
    if met is not None:
        c = int(round(met["fixed_center_x_px"]))
        if 0 <= c < base.shape[1]:
            cv2.line(base, (c, 0), (c, base.shape[0]-1), (255, 0, 255), 1)
            cv2.putText(base, "fixed center", (max(0, c-55), 18), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 0, 255), 1)
        txt2 = f"H={met['max_height_px']:.1f}px A={met['area_pixels']:.0f}px2 AoR={met['angle_mean_deg']:.1f}" if met.get("angle_mean_deg") is not None else f"H={met['max_height_px']:.1f}px A={met['area_pixels']:.0f}px2"
    else:
        txt2 = "NO PROFILE"
    txt1 = f"Frame {frame_num} | {method_name}"
    if wind_ms is not None:
        txt1 += f" | U={wind_ms:.3f} m/s"
    cv2.putText(base, txt1, (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 2)
    cv2.putText(base, txt2, (8, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 1)
    return base


def write_csv(path: str, rows: List[Dict]):
    if not rows:
        return
    keys = []
    for r in rows:
        for k in r.keys():
            if k not in keys:
                keys.append(k)
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(rows)



# =============================================================================
# EXCLUDED FRAME HELPERS
# =============================================================================

def parse_exclude_frames(text: str) -> set:
    """
    Parse Excel exclude_frames strings.

    Accepted examples:
        "72,73,74"
        "72-80"
        "72-80,95,100-105"

    Returns a set of integer frame numbers to skip completely.
    """
    out = set()
    if text is None:
        return out
    text = str(text).strip()
    if not text:
        return out

    # Allow semicolons too, in case Excel text uses them.
    text = text.replace(";", ",")

    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            bits = part.split("-")
            if len(bits) != 2:
                print(f"WARNING: could not parse exclude_frames part: {part}")
                continue
            try:
                a = int(float(bits[0].strip()))
                b = int(float(bits[1].strip()))
            except Exception:
                print(f"WARNING: could not parse exclude_frames range: {part}")
                continue
            if b < a:
                a, b = b, a
            out.update(range(a, b + 1))
        else:
            try:
                out.add(int(float(part)))
            except Exception:
                print(f"WARNING: could not parse exclude_frames frame: {part}")
    return out

# =============================================================================
# FRAME SELECTION
# =============================================================================

def select_frame_indices(total_frames: int) -> List[int]:
    if FRAME_MODE == "all":
        return list(range(total_frames))
    if FRAME_MODE == "nth":
        return list(range(0, total_frames, FRAME_INTERVAL))
    if FRAME_MODE == "nth_bookends":
        inds = [0] + list(range(FRAME_INTERVAL, total_frames - 1, FRAME_INTERVAL))
        if total_frames - 1 not in inds:
            inds.append(total_frames - 1)
        return sorted(set(inds))
    if FRAME_MODE == "even_120_bookends":
        n_points = min(N_SAMPLE_POINTS, total_frames)
        inds = np.rint(np.linspace(0, total_frames - 1, n_points)).astype(int).tolist()
        inds = sorted(set(inds))
        while len(inds) < n_points:
            missing = [i for i in range(total_frames) if i not in inds]
            if not missing:
                break
            gaps = []
            for a, b in zip(inds[:-1], inds[1:]):
                if b - a > 1:
                    gaps.append((b - a, a, b))
            if gaps:
                _, a, b = max(gaps)
                candidate = int(round((a + b) / 2))
                if candidate in inds:
                    candidate = min(missing, key=lambda m: abs(m - candidate))
            else:
                candidate = missing[0]
            inds.append(candidate)
            inds = sorted(set(inds))
        return inds
    raise ValueError(f"Unknown FRAME_MODE: {FRAME_MODE}")



# =============================================================================
# V14-STYLE PRESENTATION OUTPUTS FOR FINAL METHOD
# =============================================================================

def _safe_num(v, fmt=".1f"):
    if v is None:
        return "—"
    try:
        if not np.isfinite(float(v)):
            return "—"
        return f"{float(v):{fmt}}"
    except Exception:
        return "—"


def pipe_arc_arrays(width: int, zone: Zone):
    y_arc = pipe_arc_y_for_columns(width, zone)
    x = np.arange(width, dtype=np.float32)
    ok = np.isfinite(y_arc)
    return x[ok], y_arc[ok]


def save_overlay_v14style(gray, method_name, frame_num, x, y, evidence, evidence_kind,
                          zone, met, out_dir, wind_ms=None, wind_hz=None):
    """Presentation-style overlay similar to v14, but using the final Canny outermost method."""
    vis = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    # Empty-pipe crown / pipe reference in green.
    x_pipe, y_pipe = pipe_arc_arrays(vis.shape[1], zone)
    if len(x_pipe) > 1:
        pts_pipe = np.column_stack([x_pipe, y_pipe]).astype(np.int32)
        cv2.polylines(vis, [pts_pipe], False, (0, 200, 0), 2)

    # Analysis-zone limits in orange/blue.
    for xz in [int(round(zone.x_left)), int(round(zone.x_right))]:
        if 0 <= xz < vis.shape[1]:
            cv2.line(vis, (xz, 0), (xz, vis.shape[0]-1), (255, 128, 0), 2)

    # Optional raw Canny evidence in darker green.
    if evidence is not None and evidence_kind == "edge" and np.any(evidence):
        vis[evidence > 0] = (0, 120, 0)

    # Final continuous outline in bright green.
    if len(x) > 1:
        pts = np.column_stack([x, y]).astype(np.int32)
        cv2.polylines(vis, [pts], False, (51, 204, 51), 2)
        lx = int(x[len(x)//2])
        ly = max(8, int(y[len(y)//2]) - 8)
        cv2.putText(vis, "Canny outermost", (lx, ly),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (51, 204, 51), 1)

    if met is not None:
        # Fixed frame-0 centroid/center in magenta.
        c = int(round(met.get("fixed_center_x_px", np.nan)))
        if 0 <= c < vis.shape[1]:
            cv2.line(vis, (c, 0), (c, vis.shape[0]-1), (255, 0, 255), 1)
            cv2.putText(vis, "fixed frame-0 center", (max(0, c-80), 18),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.42, (255, 0, 255), 1)

        # Pipe-crown reference line and AoR construction.
        y_ref = met.get("aor_reference_y_px")
        if y_ref is not None and np.isfinite(y_ref):
            yr = int(round(y_ref))
            cv2.line(vis, (0, yr), (vis.shape[1]-1, yr), (0, 0, 255), 2)

        for key in ["aor_left_intersection_x_px", "aor_right_intersection_x_px"]:
            xi = met.get(key)
            if xi is not None and y_ref is not None and np.isfinite(xi):
                cv2.circle(vis, (int(round(xi)), int(round(y_ref))), 7, (0, 255, 255), -1)

        for line_key in ["aor_left_line", "aor_right_line"]:
            line = met.get(line_key)
            if line is not None:
                x0, y0, x1, y1, *_ = line
                cv2.line(vis,
                         (int(round(x0)), int(round(y0))),
                         (int(round(x1)), int(round(y1))),
                         (0, 255, 255), 4)

        al = met.get("angle_left_deg")
        ar = met.get("angle_right_deg")
        am = met.get("angle_mean_deg")
        if None not in (al, ar, am):
            aor_txt = f"AoR L={al:.1f} R={ar:.1f} M={am:.1f}"
        else:
            aor_txt = "AoR pipe-crown ref"
        cv2.putText(vis, aor_txt, (10, 48),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)

        if wind_ms is not None:
            wind_txt = f"Wind speed = {wind_ms:.3f} m/s"
        elif wind_hz is not None:
            wind_txt = f"Wind = {wind_hz:.2f} Hz"
        else:
            wind_txt = "Wind speed = —"
        cv2.putText(vis, wind_txt, (10, 76),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 255, 255), 2)

    cv2.putText(vis, f"Frame {frame_num}", (10, 227),
                cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)

    cv2.imwrite(os.path.join(out_dir, f"overlay_{frame_num:06d}.png"), vis)


def save_analysis_plot_v14style(gray, method_name, frame_num, basename, time_sec,
                                zone, x, y, met, ref_met, rows_so_far,
                                out_dir, experiment_id, material, initial_mass_g,
                                pipe_diameter_mm, wind_ms=None, wind_hz=None,
                                mm_per_pixel=None):
    """V14-style multi-panel PNG for each processed frame."""
    has_mm = mm_per_pixel is not None
    fig = plt.figure(figsize=(22, 9))
    gs = fig.add_gridspec(3, 4, height_ratios=[3.5, 1.0, 1.8],
                          hspace=0.25, wspace=0.22)

    def _thumb(img, max_px=640):
        h, w = img.shape[:2]
        if w <= max_px:
            return img
        scale = max_px / w
        return cv2.resize(img, (max_px, int(h * scale)), interpolation=cv2.INTER_AREA)

    thumb = _thumb(gray)
    sx = thumb.shape[1] / gray.shape[1]
    sy = thumb.shape[0] / gray.shape[0]
    x_pipe, y_pipe = pipe_arc_arrays(gray.shape[1], zone)

    # Panel 0
    ax0 = fig.add_subplot(gs[0, 0])
    ax0.imshow(thumb, cmap="gray", aspect="auto")
    if len(x_pipe) > 1:
        ax0.plot(x_pipe * sx, y_pipe * sy, "r-", lw=1.5, label="Pipe arc")
    ax0.axvline(zone.x_left * sx, color="#FFA500", ls="--", lw=1.0, alpha=0.9, label="Zone")
    ax0.axvline(zone.x_right * sx, color="#FFA500", ls="--", lw=1.0, alpha=0.9)
    if len(x) > 1:
        ax0.plot(x * sx, y * sy, "-", color="cyan", lw=1.8, label="Dust surface")
    ax0.legend(fontsize=7, loc="upper right")
    ax0.set_title(f"Frame {frame_num}", fontsize=8)
    ax0.axis("off")

    # Panel 1
    ax1 = fig.add_subplot(gs[0, 1])
    if len(x_pipe) > 1:
        ax1.plot(x_pipe, y_pipe, "r--", lw=1.5, alpha=0.7, label="Pipe arc")
    ax1.axvline(zone.x_left, color="#FFA500", ls="--", lw=1.0, alpha=0.8, label="Zone")
    ax1.axvline(zone.x_right, color="#FFA500", ls="--", lw=1.0, alpha=0.8)
    if len(x) > 1:
        ax1.plot(x, y, color="cyan", lw=2, label="Dust (smoothed)")
    if met and met.get("fixed_center_x_px") is not None:
        ax1.axvline(met["fixed_center_x_px"], color="magenta", ls=":", lw=1.2, alpha=0.8, label="Fixed center")
    ax1.invert_yaxis()
    ax1.set_title("Dust surface vs pipe arc", fontsize=9)
    ax1.legend(fontsize=7)
    ax1.tick_params(labelsize=7)
    ax1.set_xlabel("x (px)", fontsize=8)
    ax1.set_ylabel("y (px)", fontsize=8)

    # Panel 2
    ax2 = fig.add_subplot(gs[0, 2])
    if met and len(met.get("x_profile", [])) > 0:
        xp = met["x_profile"]
        hp = met["height_profile"]
        pk = float(np.max(hp))
        ax2.fill_between(xp, 0, hp, alpha=0.25, color="steelblue")
        ax2.plot(xp, hp, "-", color="blue", lw=2)
        ax2.axhline(pk, color="red", ls="--", lw=1, alpha=0.8, label="Peak")
        ax2.axhline(pk/2.0, color="orange", ls="--", lw=1, alpha=0.8, label="Half-max")
        ax2.axvline(zone.x_left, color="#FFA500", ls=":", lw=1, alpha=0.7)
        ax2.axvline(zone.x_right, color="#FFA500", ls=":", lw=1, alpha=0.7)
        if met.get("fixed_center_x_px") is not None:
            ax2.axvline(met["fixed_center_x_px"], color="magenta", ls=":", lw=1.2,
                        alpha=0.8, label="Fixed center")
        ax2.legend(fontsize=7)
    ax2.set_title("Height profile", fontsize=9)
    ax2.set_xlabel("x (px)", fontsize=8)
    ax2.set_ylabel("Height (px)", fontsize=8)
    ax2.tick_params(labelsize=7)
    ax2.grid(alpha=0.25)

    # Panel 3
    ax3 = fig.add_subplot(gs[0, 3])
    if len(x_pipe) > 1:
        ax3.plot(x_pipe, y_pipe, "-", color="salmon", lw=1.5, alpha=0.7, label="Pipe")
    if len(x) > 1:
        ax3.plot(x, y, "-", color="blue", lw=2, label="Dust")
    ax3.axvline(zone.x_left, color="#FFA500", ls="--", lw=1.0, alpha=0.8, label="Zone")
    ax3.axvline(zone.x_right, color="#FFA500", ls="--", lw=1.0, alpha=0.8)
    if met and len(met.get("x_profile", [])) > 0:
        xp = met["x_profile"]
        hp = met["height_profile"]
        pk = float(np.max(hp))
        w_mask = hp > 1.0
        if np.any(w_mask):
            wi = np.where(w_mask)[0]
            xwl = float(xp[wi[0]])
            xwr = float(xp[wi[-1]])
            ywl = float(np.interp(xwl, x, y))
            ywr = float(np.interp(xwr, x, y))
            ax3.plot([xwl, xwr], [ywl, ywr], "-", color="green", lw=2.5, label="Full width")
        hm_mask = hp >= pk / 2.0
        if np.any(hm_mask):
            hi = np.where(hm_mask)[0]
            ax3.axvline(float(xp[hi[0]]), color="#FFA500", ls=":", lw=1.2, label="FWHM")
            ax3.axvline(float(xp[hi[-1]]), color="#FFA500", ls=":", lw=1.2)
    ax3.invert_yaxis()
    ax3.legend(fontsize=7)
    ax3.tick_params(labelsize=7)
    ax3.set_title("Width overlay", fontsize=9)
    ax3.set_xlabel("x (px)", fontsize=8)
    ax3.set_ylabel("y (px)", fontsize=8)
    
    # Keep top-row graph axes constant across all frames
    for ax in [ax0, ax1, ax3]:
        ax.set_xlim(0, gray.shape[1])
        ax.set_ylim(gray.shape[0], 0)
        ax.set_aspect("equal", adjustable="box")

    ax2.set_xlim(zone.x_left, zone.x_right)
    if ref_met is not None:
        ax2.set_ylim(0, ref_met["max_height_px"] * 1.15)


    # Metrics table
    ax_met = fig.add_subplot(gs[1, :2])
    ax_met.axis("off")

    def _v(key, fmt=".1f"):
        return _safe_num(met.get(key) if met else None, fmt)

    def _dv(key, fmt=".1f", pct=False):
        if met is None or ref_met is None:
            return ""
        v = met.get(key)
        rv = ref_met.get(key)
        if v is None or rv is None:
            return ""
        d = v - rv
        s = f"{d:+{fmt}}"
        if pct and rv != 0:
            s += f" ({100*d/rv:+.1f}%)"
        return s

    area_key = "area_mm2" if has_mm else "area_pixels"
    height_key = "max_height_mm" if has_mm else "max_height_px"
    fwhm_key = "fwhm_mm" if has_mm else "fwhm_px"
    area_label = f"{_v('area_pixels','.0f')} px²"
    height_label = f"{_v('max_height_px','.1f')} px"
    fwhm_label = f"{_v('fwhm_px','.1f')} px"
    if has_mm:
        area_label += f" / {_v('area_mm2','.2f')} mm²"
        height_label += f" / {_v('max_height_mm','.2f')} mm"
        fwhm_label += f" / {_v('fwhm_mm','.2f')} mm"

    wind_str = f"{wind_ms:.3f} m/s" if wind_ms is not None else ("—" if wind_hz is None else f"{wind_hz:.2f} Hz")
    tbl_data = [
        ["Method", method_name, ""],
        ["Material", material or "—", ""],
        ["Pipe Ø", f"{pipe_diameter_mm} mm" if pipe_diameter_mm else "—", ""],
        ["Initial mass", f"{initial_mass_g:.2f} g" if initial_mass_g is not None else "—", ""],
        ["Wind speed", wind_str, ""],
        ["Metric", "Value", "Δ vs frame 0"],
        ["Area", area_label, _dv(area_key, ".2f" if has_mm else ".0f", True)],
        ["Max height", height_label, _dv(height_key, ".2f" if has_mm else ".1f", True)],
        ["FWHM", fwhm_label, _dv(fwhm_key, ".2f" if has_mm else ".1f", True)],
    ]
    tbl = ax_met.table(cellText=tbl_data, loc="center", cellLoc="left",
                       bbox=[0.0, 0.0, 0.8, 1.15])
    tbl.auto_set_font_size(False)
    tbl.set_fontsize(6)
    tbl.scale(1, 24)
    for (ri, ci), cell in tbl.get_celld().items():
        cell.set_edgecolor("#cccccc")
        if ri < len(tbl_data) and tbl_data[ri][0] == "Wind speed":
            cell.set_facecolor("#fff2cc")

    # Angle panel
    ax_ang = fig.add_subplot(gs[1, 2:])
    ax_ang.axis("off")
    al = met.get("angle_left_deg") if met else None
    ar = met.get("angle_right_deg") if met else None
    am = met.get("angle_mean_deg") if met else None
    asy = met.get("asymmetry_fixed_center") if met else None
    lines = ["Angle of Repose  &  Shape\n"]
    lines += [f"Left side:  {_safe_num(al, '.1f')}°"]
    lines += [f"Right side: {_safe_num(ar, '.1f')}°"]
    lines += [f"\nMean angle : {_safe_num(am, '.1f')}°"]
    lines += [f"Fixed-center asymmetry: {_safe_num(asy, '.3f')}"]
    ax_ang.text(0.04, 0.96, "\n".join(lines),
                transform=ax_ang.transAxes, fontsize=9.5, va="top",
                fontfamily="monospace",
                bbox=dict(boxstyle="round,pad=0.6", facecolor="#e8f4fd",
                          edgecolor="steelblue", alpha=0.92))

    # Time-series mini-panels
    df_ts = pd.DataFrame(rows_so_far) if rows_so_far else pd.DataFrame()
    ts_specs = [
        ("area_mm2" if has_mm else "area_pixels", "Remaining area", "mm²" if has_mm else "px²", "tab:blue"),
        ("max_height_mm" if has_mm else "max_height_px", "Max height", "mm" if has_mm else "px", "tab:red"),
        ("remaining_area_fraction", "Remaining area frac", "—", "tab:orange"),
        ("angle_mean_deg", "Angle", "deg", "tab:purple"),
    ]
    for pi, (col, title, unit, color) in enumerate(ts_specs):
        ax_ts = fig.add_subplot(gs[2, pi])
        if not df_ts.empty and col in df_ts.columns:
            sub = df_ts.dropna(subset=[col])
            if not sub.empty:
                ax_ts.plot(sub["time_sec"], sub[col], "o-", color=color, lw=1.5, ms=4, alpha=0.75)
        cur_val = None
        if col == "remaining_area_fraction":
            cur_val = rows_so_far[-1].get(col) if rows_so_far else None
        elif met:
            cur_val = met.get(col)
        if cur_val is not None:
            ax_ts.scatter([time_sec], [cur_val], s=70, color=color, zorder=6)
        ax_ts.set_title(title, fontsize=8)
        ax_ts.set_xlabel("Time (s)", fontsize=7)
        ax_ts.set_ylabel(unit if unit != "—" else "", fontsize=7)
        ax_ts.tick_params(labelsize=7)
        ax_ts.grid(alpha=0.25)

    fig.suptitle(f"Time-Series of Particle Deposit Geometry — {experiment_id}",
                 fontsize=14, fontweight="bold", y=0.98)
    out_path = os.path.join(out_dir, f"analysis_{frame_num:06d}.png")
    plt.savefig(out_path, dpi=90)
    plt.close()



def _rolling_median_1d(values, window):
    """Centered rolling median that ignores NaNs and preserves length."""
    arr = np.asarray(values, dtype=float)
    out = arr.copy()
    if window is None or int(window) <= 1 or len(arr) == 0:
        return out
    window = int(window)
    if window % 2 == 0:
        window += 1
    half = window // 2
    for i in range(len(arr)):
        a = max(0, i - half)
        b = min(len(arr), i + half + 1)
        vals = arr[a:b]
        vals = vals[np.isfinite(vals)]
        if len(vals):
            out[i] = float(np.median(vals))
    return out


def _pava_nondecreasing(values):
    """Pool-adjacent-violators algorithm for a nondecreasing least-squares fit."""
    y = np.asarray(values, dtype=float)
    n = len(y)
    if n == 0:
        return y.copy()

    levels = []
    weights = []
    starts = []
    ends = []

    for i, yi in enumerate(y):
        levels.append(float(yi))
        weights.append(1.0)
        starts.append(i)
        ends.append(i)

        while len(levels) >= 2 and levels[-2] > levels[-1]:
            w = weights[-2] + weights[-1]
            lev = (levels[-2] * weights[-2] + levels[-1] * weights[-1]) / w
            levels[-2] = lev
            weights[-2] = w
            ends[-2] = ends[-1]
            levels.pop(); weights.pop(); starts.pop(); ends.pop()

    fitted = np.empty(n, dtype=float)
    for lev, a, b in zip(levels, starts, ends):
        fitted[a:b+1] = lev
    return fitted


def _isotonic_nonincreasing(values):
    """Least-squares monotonic non-increasing fit. This smooths without deleting frames."""
    y = np.asarray(values, dtype=float)
    out = np.full_like(y, np.nan, dtype=float)
    finite = np.isfinite(y)
    if not np.any(finite):
        return out
    yf = y[finite]
    # non-increasing y == non-decreasing -y
    out[finite] = -_pava_nondecreasing(-yf)
    return out


def apply_height_timeseries_smoothing(summary_rows, mm_per_pixel=None):
    """
    Replace reported max_height_px/mm with a cleaned height signal while preserving raw values.

    Why this exists:
    - The detected envelope can catch a single bright/edge pixel.
    - That creates fake frame-to-frame height jumps.
    - Physically, the pile max height should remain almost constant or decrease during entrainment.

    Method:
    1. Copy max_height_px -> raw_max_height_px.
    2. Apply centered rolling median to suppress single-frame pixel catches.
    3. Apply isotonic non-increasing regression so the final height series is smooth and cannot rise.
    4. Replace max_height_px/mm only for summary/Excel/time-series outputs.
    """
    if not HEIGHT_TIMESERIES_SMOOTHING_ENABLED or not summary_rows:
        return None

    valid_items = []
    for i, r in enumerate(summary_rows):
        h = r.get("max_height_px")
        try:
            h = float(h)
        except Exception:
            h = np.nan
        if np.isfinite(h):
            valid_items.append((i, h))

    if len(valid_items) < 3:
        return None

    row_indices = [i for i, _ in valid_items]
    raw_h = np.asarray([h for _, h in valid_items], dtype=float)
    med_h = _rolling_median_1d(raw_h, HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW)
    clean_h = _isotonic_nonincreasing(med_h) if HEIGHT_SMOOTH_ENFORCE_NONINCREASING else med_h.copy()

    # Keep the first valid height as the initial reference. This prevents the smoother from
    # artificially increasing or lowering the initial pile height used for normalization.
    clean_h[0] = raw_h[0]
    if HEIGHT_SMOOTH_ENFORCE_NONINCREASING:
        clean_h = np.minimum.accumulate(clean_h)

    raw_ref = raw_h[0] if raw_h[0] > 0 else np.nan
    smooth_ref = clean_h[0] if clean_h[0] > 0 else np.nan

    for j, row_i in enumerate(row_indices):
        r = summary_rows[row_i]
        raw_px = float(raw_h[j])
        med_px = float(med_h[j])
        smooth_px = float(clean_h[j])

        # Preserve original measured height and fractions for audit/debug.
        r["raw_max_height_px"] = raw_px
        r["raw_max_height_mm"] = raw_px * mm_per_pixel if mm_per_pixel else None
        r["raw_remaining_height_fraction"] = (raw_px / raw_ref) if np.isfinite(raw_ref) and raw_ref > 0 else None

        r["height_rolling_median_px"] = med_px
        r["height_rolling_median_mm"] = med_px * mm_per_pixel if mm_per_pixel else None
        r["max_height_smooth_px"] = smooth_px
        r["max_height_smooth_mm"] = smooth_px * mm_per_pixel if mm_per_pixel else None
        r["height_smoothing_method"] = "rolling_median_then_isotonic_nonincreasing"
        r["height_smoothing_window"] = int(HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW)

        if HEIGHT_SMOOTH_REPLACE_REPORTED_HEIGHT:
            r["max_height_px"] = smooth_px
            r["max_height_mm"] = smooth_px * mm_per_pixel if mm_per_pixel else None
            r["remaining_height_fraction"] = (smooth_px / smooth_ref) if np.isfinite(smooth_ref) and smooth_ref > 0 else None

    return {
        "valid_height_points": len(valid_items),
        "raw_initial_height_px": float(raw_h[0]),
        "smooth_initial_height_px": float(clean_h[0]),
        "raw_final_height_px": float(raw_h[-1]),
        "smooth_final_height_px": float(clean_h[-1]),
        "method": "rolling_median_then_isotonic_nonincreasing",
        "rolling_median_window": int(HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW),
        "replace_reported_height": bool(HEIGHT_SMOOTH_REPLACE_REPORTED_HEIGHT),
    }

def save_timeseries_plot_v14style(summary_rows, out_path, experiment_id, mm_per_pixel=None):
    if not summary_rows:
        return
    df = pd.DataFrame(summary_rows)
    has_mm = mm_per_pixel is not None
    fig, axes = plt.subplots(2, 2, figsize=(12, 7))
    axes = axes.flatten()
    specs = [
        ("area_mm2" if has_mm else "area_pixels", "Remaining area", "mm²" if has_mm else "px²"),
        ("max_height_mm" if has_mm else "max_height_px", "Max height", "mm" if has_mm else "px"),
        ("remaining_area_fraction", "Remaining area fraction", "—"),
        ("angle_mean_deg", "Angle of repose", "deg"),
    ]
    for ax, (col, title, unit) in zip(axes, specs):
        sub = df.dropna(subset=[col]) if col in df.columns else pd.DataFrame()
        if not sub.empty:
            # For height, show raw detected values faintly and the cleaned/smoothed signal strongly.
            if title == "Max height" and "raw_max_height_px" in df.columns:
                raw_col = "raw_max_height_mm" if has_mm and "raw_max_height_mm" in df.columns else "raw_max_height_px"
                raw_sub = df.dropna(subset=[raw_col])
                if not raw_sub.empty:
                    ax.plot(raw_sub["time_sec"], raw_sub[raw_col], "o--", lw=0.9, ms=3, alpha=0.35, label="raw")
                ax.plot(sub["time_sec"], sub[col], "o-", lw=2.0, ms=4, alpha=0.95, label="smooth")
                ax.legend(fontsize=8)
            else:
                ax.plot(sub["time_sec"], sub[col], "o-", lw=1.8, ms=5, alpha=0.8)
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Time (s)")
        ax.set_ylabel(unit if unit != "—" else "")
        ax.grid(alpha=0.3)
    plt.suptitle(f"Time-Series of Particle Deposit Geometry — {experiment_id}",
                 fontsize=14, fontweight="bold")
    plt.tight_layout()
    plt.savefig(out_path, dpi=90)
    plt.close()


def write_experiment_workbook(method_dir, method, summary_rows, profile_rows):
    xlsx_path = os.path.join(method_dir, f"results_{method}.xlsx")

    try:
        with pd.ExcelWriter(xlsx_path, engine="openpyxl") as writer:
            pd.DataFrame(summary_rows).to_excel(
                writer,
                sheet_name="summary",
                index=False
            )

            pd.DataFrame(profile_rows).to_excel(
                writer,
                sheet_name="xy_profiles",
                index=False
            )

        return xlsx_path

    except Exception as e:
        print(f"WARNING: Excel write failed: {e}")
        return None


# =============================================================================
# TEMPORAL ENVELOPE LOCK HELPERS
# =============================================================================

def _copy_profile_array(a):
    if a is None:
        return np.array([], dtype=np.float32)
    return np.asarray(a, dtype=np.float32).copy()


def apply_center_height_mode(met, ref_met):
    """Apply the late-stage center-window max-height correction to the active envelope."""
    if met is None:
        return None

    if (
        ref_met is not None
        and met.get("max_height_px") is not None
        and met["max_height_px"] <= CENTER_ONLY_AFTER_FRACTION * ref_met["max_height_px"]
    ):
        xc = met["fixed_center_x_px"]
        xp = met["x_profile"]
        hp = met["height_profile"]
        center_mask = np.abs(xp - xc) <= CENTER_HEIGHT_WINDOW_PX
        if np.any(center_mask):
            met["max_height_px"] = float(np.max(hp[center_mask]))
            met["peak_x_px"] = float(xp[center_mask][np.argmax(hp[center_mask])])
            met["height_mode"] = "center_window_after_drop"
        else:
            met["height_mode"] = "center_window_after_drop_no_points"
    else:
        met["height_mode"] = "global_max_height"
    return met


def temporal_image_for_compare(gray):
    """Return the image representation used for temporal frame-to-frame comparison."""
    if gray is None:
        return None
    if TEMPORAL_COMPARE_USE_PREPROCESSED:
        return preprocess(gray)
    return gray.copy()


def compute_roi_image_change(img_a, img_b, keep):
    """Mean absolute gray-level difference in the valid analysis region."""
    if img_a is None or img_b is None:
        return None
    if img_a.shape != img_b.shape:
        return None
    valid = keep.astype(bool)
    if not np.any(valid):
        return None
    a = img_a.astype(np.float32)
    b = img_b.astype(np.float32)
    return float(np.mean(np.abs(a[valid] - b[valid])))


def compute_roi_correlation(img_a, img_b, keep):
    """Pearson correlation of gray values in the valid ROI. Near 1 means same pattern."""
    if img_a is None or img_b is None:
        return None
    if img_a.shape != img_b.shape:
        return None
    valid = keep.astype(bool)
    if not np.any(valid):
        return None
    a = img_a.astype(np.float32)[valid].ravel()
    b = img_b.astype(np.float32)[valid].ravel()
    if a.size < 10:
        return None
    a = a - float(np.mean(a))
    b = b - float(np.mean(b))
    den = float(np.sqrt(np.sum(a * a) * np.sum(b * b)))
    if den <= 1e-12:
        return 1.0 if float(np.mean(np.abs(a - b))) < 1e-6 else 0.0
    return float(np.sum(a * b) / den)


def _temporal_foreground_mask(img, empty_img, keep):
    """Binary dust/evidence mask used only for frame-similarity checking."""
    if img is None or empty_img is None:
        return None
    if img.shape != empty_img.shape:
        return None
    # A deliberately soft empty-pipe difference mask. This is not the final envelope mask;
    # it only asks whether the visible powder region changed.
    diff = cv2.absdiff(img.astype(np.uint8), empty_img.astype(np.uint8))
    thr = max(6, int(round(DIFF_THRESHOLD * 0.50)))
    m = diff > thr
    if keep is not None:
        m = m & keep.astype(bool)
    # Remove tiny isolated flicker pixels so camera noise does not count as real change.
    k = np.ones((3, 3), np.uint8)
    m = cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, k).astype(bool)
    return m


def compute_roi_binary_change_fraction(img_a, img_b, empty_img, keep):
    """Fraction of valid pixels whose foreground/background status changed."""
    ma = _temporal_foreground_mask(img_a, empty_img, keep)
    mb = _temporal_foreground_mask(img_b, empty_img, keep)
    if ma is None or mb is None:
        return None
    valid = keep.astype(bool) if keep is not None else np.ones(ma.shape, dtype=bool)
    n = int(np.count_nonzero(valid))
    if n <= 0:
        return None
    return float(np.count_nonzero((ma ^ mb) & valid) / n)


def temporal_is_image_stable(image_change, binary_change, correlation):
    """Stable if any robust criterion says the ROI has not meaningfully changed."""
    stable_by_mean = image_change is not None and image_change <= TEMPORAL_IMAGE_CHANGE_MAX
    stable_by_binary = binary_change is not None and binary_change <= TEMPORAL_BINARY_CHANGE_MAX_FRACTION
    stable_by_corr = correlation is not None and correlation >= TEMPORAL_CORRELATION_MIN
    return bool(stable_by_mean or stable_by_binary or stable_by_corr), stable_by_mean, stable_by_binary, stable_by_corr


def compute_profile_jump_px(x_new, y_new, x_old, y_old):
    """Median absolute y-profile difference over the common x-range."""
    if x_new is None or y_new is None or x_old is None or y_old is None:
        return None
    x_new = np.asarray(x_new, dtype=float)
    y_new = np.asarray(y_new, dtype=float)
    x_old = np.asarray(x_old, dtype=float)
    y_old = np.asarray(y_old, dtype=float)
    if len(x_new) < 4 or len(x_old) < 4:
        return None

    good_new = np.isfinite(x_new) & np.isfinite(y_new)
    good_old = np.isfinite(x_old) & np.isfinite(y_old)
    x_new, y_new = x_new[good_new], y_new[good_new]
    x_old, y_old = x_old[good_old], y_old[good_old]
    if len(x_new) < 4 or len(x_old) < 4:
        return None

    x_min = max(float(np.min(x_new)), float(np.min(x_old)))
    x_max = min(float(np.max(x_new)), float(np.max(x_old)))
    if x_max <= x_min:
        return None

    x_common = np.arange(int(np.ceil(x_min)), int(np.floor(x_max)) + 1, dtype=float)
    if len(x_common) < 4:
        return None
    y_new_i = np.interp(x_common, x_new, y_new)
    y_old_i = np.interp(x_common, x_old, y_old)
    return float(np.median(np.abs(y_new_i - y_old_i)))


def _cache_put_limited(cache, key, value, max_items):
    cache[key] = value
    if max_items and max_items > 0:
        while len(cache) > max_items:
            oldest = next(iter(cache))
            if oldest == key and len(cache) == 1:
                break
            cache.pop(oldest, None)


def get_compare_image_for_frame(frame_num, files, M, frame_dims, crop, cache):
    """Read/crop/preprocess one frame for neighborhood temporal comparison."""
    if frame_num in cache:
        return cache[frame_num]
    gray_full = warp_if_needed(read_gray(files[frame_num]), M, frame_dims)
    gray = crop_image(gray_full, crop)
    cmp_img = temporal_image_for_compare(gray)
    _cache_put_limited(cache, frame_num, cmp_img, TEMPORAL_CACHE_MAX_IMAGES)
    return cmp_img


def build_local_median_compare_image(frame_num, files, M, frame_dims, crop, cache):
    """Median image from frame i-5 ... i+5, used as an extra guard."""
    if not TEMPORAL_USE_LOCAL_MEDIAN_REFERENCE:
        return None
    radius = int(TEMPORAL_LOCAL_REFERENCE_RADIUS)
    if radius <= 0:
        return None
    i0 = max(0, frame_num - radius)
    i1 = min(len(files) - 1, frame_num + radius)
    imgs = []
    for j in range(i0, i1 + 1):
        try:
            imgs.append(get_compare_image_for_frame(j, files, M, frame_dims, crop, cache))
        except Exception:
            continue
    if len(imgs) < int(TEMPORAL_LOCAL_MIN_IMAGES):
        return None
    stack = np.stack([im.astype(np.float32) for im in imgs], axis=0)
    return np.median(stack, axis=0).astype(np.uint8)


def evaluate_temporal_envelope_candidate(
    *,
    x_candidate,
    y_candidate,
    met_candidate,
    compare_img_current,
    compare_img_local_median,
    compare_img_empty,
    keep,
    previous_state,
    zone,
    mm_per_pixel,
    fixed_center_x_px,
    phase_label,
):
    """Decide whether to accept the new envelope or reuse the previous accepted one."""
    info = {
        "temporal_phase": phase_label,
        "temporal_action": "accepted_new_envelope",
        "temporal_reason": "first_valid_or_disabled",
        "temporal_image_change_vs_prev": None,
        "temporal_local_median_change_vs_prev": None,
        "temporal_binary_change_vs_prev": None,
        "temporal_local_binary_change_vs_prev": None,
        "temporal_corr_vs_prev": None,
        "temporal_local_corr_vs_prev": None,
        "temporal_stable_by_mean": None,
        "temporal_stable_by_binary": None,
        "temporal_stable_by_corr": None,
        "temporal_profile_jump_px": None,
        "temporal_previous_accepted_frame": previous_state.get("frame"),
        "detected_before_temporal_max_height_px": met_candidate.get("max_height_px") if met_candidate else None,
        "detected_before_temporal_area_pixels": met_candidate.get("area_pixels") if met_candidate else None,
        "detected_before_temporal_angle_mean_deg": met_candidate.get("angle_mean_deg") if met_candidate else None,
    }

    if not TEMPORAL_ENVELOPE_LOCK_ENABLED or met_candidate is None:
        info["temporal_reason"] = "disabled_or_no_metrics"
        return x_candidate, y_candidate, met_candidate, info, False

    prev_x = previous_state.get("x")
    prev_y = previous_state.get("y")
    prev_img = previous_state.get("compare_img")
    if prev_x is None or prev_y is None or prev_img is None:
        info["temporal_reason"] = "no_previous_accepted_envelope"
        return x_candidate, y_candidate, met_candidate, info, False

    image_change = compute_roi_image_change(compare_img_current, prev_img, keep)
    local_change = compute_roi_image_change(compare_img_local_median, prev_img, keep) if compare_img_local_median is not None else None
    binary_change = compute_roi_binary_change_fraction(compare_img_current, prev_img, compare_img_empty, keep)
    local_binary_change = compute_roi_binary_change_fraction(compare_img_local_median, prev_img, compare_img_empty, keep) if compare_img_local_median is not None else None
    corr = compute_roi_correlation(compare_img_current, prev_img, keep)
    local_corr = compute_roi_correlation(compare_img_local_median, prev_img, keep) if compare_img_local_median is not None else None
    profile_jump = compute_profile_jump_px(x_candidate, y_candidate, prev_x, prev_y)

    info["temporal_image_change_vs_prev"] = image_change
    info["temporal_local_median_change_vs_prev"] = local_change
    info["temporal_binary_change_vs_prev"] = binary_change
    info["temporal_local_binary_change_vs_prev"] = local_binary_change
    info["temporal_corr_vs_prev"] = corr
    info["temporal_local_corr_vs_prev"] = local_corr
    info["temporal_profile_jump_px"] = profile_jump

    stable_vs_previous, sbm, sbb, sbc = temporal_is_image_stable(image_change, binary_change, corr)
    local_stable_vs_previous, lsbm, lsbb, lsbc = temporal_is_image_stable(local_change, local_binary_change, local_corr)
    info["temporal_stable_by_mean"] = bool(sbm or lsbm)
    info["temporal_stable_by_binary"] = bool(sbb or lsbb)
    info["temporal_stable_by_corr"] = bool(sbc or lsbc)

    image_is_stable = stable_vs_previous or local_stable_vs_previous
    profile_jump_large = profile_jump is not None and profile_jump > TEMPORAL_PROFILE_JUMP_MAX_PX

    # Strict correction: if the image/foreground is practically unchanged, reuse the
    # previous accepted envelope even if the proposed envelope changed only slightly.
    # This directly prevents identical/same-looking TIFFs from producing different AoR,
    # height, area, centroid or profile rows.
    should_reuse = image_is_stable if TEMPORAL_STRICT_FREEZE_IF_IMAGE_STABLE else (image_is_stable and profile_jump_large)

    if should_reuse:
        # Optional escape hatch after a long plateau, to avoid freezing through true slow erosion.
        reuse_count = int(previous_state.get("consecutive_reuses", 0))
        if TEMPORAL_MAX_CONSECUTIVE_REUSES is not None and reuse_count >= int(TEMPORAL_MAX_CONSECUTIVE_REUSES):
            info["temporal_reason"] = "stable_but_max_consecutive_reuses_reached_accepting_refresh"
            return x_candidate, y_candidate, met_candidate, info, False

        x_reused = _copy_profile_array(prev_x)
        y_reused = _copy_profile_array(prev_y)
        met_reused = calculate_metrics(x_reused, y_reused, zone, mm_per_pixel, fixed_center_x_px)
        if met_reused is not None:
            met_reused["height_mode"] = "temporal_reused_previous_envelope"
        info["temporal_action"] = "reused_previous_envelope"
        info["temporal_reason"] = "strict_image_stable_reuse_previous_envelope" if TEMPORAL_STRICT_FREEZE_IF_IMAGE_STABLE else "image_stable_but_profile_jumped"
        return x_reused, y_reused, met_reused, info, True

    info["temporal_reason"] = "image_changed_enough_accepting_new_envelope"
    return x_candidate, y_candidate, met_candidate, info, False


# =============================================================================
# PROCESSING
# =============================================================================

def process_one_experiment(row: Dict, method: str, master_rows: List[Dict]) -> None:
    tiff_folder = row["folder_path"]
    experiment_id = row["experiment_id"]
    result_dir = get_results_dir(row)
    method_dir = os.path.join(result_dir, f"method_{method}_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH")
    print(f"  Output method folder: {method_dir}")
    overlay_dir = os.path.join(method_dir, "overlays")
    analysis_dir = os.path.join(method_dir, "analysis_pngs")
    mask_dir = os.path.join(method_dir, "masks")
    ensure_dir(method_dir)
    ensure_dir(analysis_dir)
    if SAVE_OVERLAYS:
        ensure_dir(overlay_dir)
    if SAVE_MASKS:
        ensure_dir(mask_dir)

    geom = load_geometry(row)
    files = load_tiffs(tiff_folder)
    total_frames = len(files)
    empty_path = files[-1]
    all_times, all_phases = build_timestamp_map(files)
    frame_indices = select_frame_indices(total_frames)
    if 0 not in frame_indices:
        frame_indices = [0] + frame_indices

    # Completely skip frames listed in the Excel column "exclude_frames".
    # Frame 0 is kept even if accidentally listed, because it defines the reference height/center.
    exclude_frames = parse_exclude_frames(row.get("exclude_frames", ""))
    if 0 in exclude_frames:
        print(f"WARNING: frame 0 was listed in exclude_frames for {experiment_id}; keeping frame 0 as reference.")
        exclude_frames.discard(0)
    if exclude_frames:
        before_n = len(frame_indices)
        frame_indices = [fr for fr in frame_indices if fr not in exclude_frames]
        print(f"  Excluding {before_n - len(frame_indices)} sampled frame(s) from Excel exclude_frames: {sorted(exclude_frames)}")

    M = geom["M"]
    frame_dims = geom["frame_dims"]
    mm_per_pixel = geom["mm_per_pixel"]
    zone_full = geom["zone_full"]

    empty_full = warp_if_needed(read_gray(empty_path), M, frame_dims)
    crop = make_crop(empty_full.shape, zone_full)
    zone = zone_to_crop(zone_full, crop)
    empty_crop = crop_image(empty_full, crop)
    empty_compare_img = temporal_image_for_compare(empty_crop)
    keep = make_valid_keep_mask(empty_crop.shape, zone)
    close_left_arr, close_right_arr = contacts_to_crop(geom["contacts"], crop, total_frames)

    func = METHOD_FUNCS[method]

    summary_rows = []
    profile_rows = []
    fixed_center_x_px = None
    ref_met = None
    switch_height_px = None
    critical_frame = None
    critical_time_sec = None
    critical_wind_hz = None
    critical_wind_ms = None

    temporal_previous_state = {}
    temporal_compare_cache = {}

    print(f"\n[{experiment_id}] method={method} frames={len(frame_indices)}")

    for loop_i, frame_num in enumerate(frame_indices):
        path = files[frame_num]
        basename = os.path.basename(path)
        time_sec = all_times[frame_num]
        phase = all_phases[frame_num]
        wind_hz, wind_ms = wind_at_frame(time_sec, row.get("ramp_duration_s"), row.get("max_frequency_hz"))

        gray_full = warp_if_needed(read_gray(path), M, frame_dims)
        gray = crop_image(gray_full, crop)
        cl = close_left_arr[frame_num] if close_left_arr is not None else None
        cr = close_right_arr[frame_num] if close_right_arr is not None else None

        compare_img_current = temporal_image_for_compare(gray)
        compare_img_local_median = None
        if TEMPORAL_ENVELOPE_LOCK_ENABLED and TEMPORAL_USE_LOCAL_MEDIAN_REFERENCE:
            try:
                compare_img_local_median = build_local_median_compare_image(
                    frame_num, files, M, frame_dims, crop, temporal_compare_cache
                )
            except Exception as e:
                print(f"  WARNING local temporal median failed for frame {frame_num}: {e}")
                compare_img_local_median = None

        # First pass: always top/normal outline. The temporal preview is applied before
        # deciding whether to switch to the under-outline, so a fake height drop cannot
        # trigger the under-outline mode.
        try:
            x, y, evidence, evidence_kind = func(gray, empty_crop, zone, keep, cl, cr, use_under=False)
            met = calculate_metrics(x, y, zone, mm_per_pixel, fixed_center_x_px)
        except Exception as e:
            print(f"  ERROR frame {frame_num} {basename}: {e}")
            x = y = np.array([], dtype=np.float32)
            evidence = np.zeros_like(gray)
            evidence_kind = "mask"
            met = None

        if frame_num == 0 and met is not None and fixed_center_x_px is None:
            fixed_center_x_px = met["dynamic_centroid_x_px"]
            met = calculate_metrics(x, y, zone, mm_per_pixel, fixed_center_x_px)
            ref_met = met
            switch_height_px = HEIGHT_SWITCH_FRACTION * met["max_height_px"]

        met = apply_center_height_mode(met, ref_met)

        x_preview, y_preview, met_preview, temporal_preview_info, _ = evaluate_temporal_envelope_candidate(
            x_candidate=x,
            y_candidate=y,
            met_candidate=met,
            compare_img_current=compare_img_current,
            compare_img_local_median=compare_img_local_median,
            compare_img_empty=empty_compare_img,
            keep=keep,
            previous_state=temporal_previous_state,
            zone=zone,
            mm_per_pixel=mm_per_pixel,
            fixed_center_x_px=fixed_center_x_px,
            phase_label="pre_switch_top",
        )

        # Optional under-outline after height criterion. The criterion uses the temporally
        # checked top outline, not the raw detected top outline.
        use_under = False
        temporal_info = temporal_preview_info.copy()
        x_final, y_final, met_final = x_preview, y_preview, met_preview

        if switch_height_px is not None and met_preview is not None and met_preview["max_height_px"] <= switch_height_px:
            if critical_frame is None:
                critical_frame = frame_num
                critical_time_sec = time_sec
                critical_wind_hz = wind_hz
                critical_wind_ms = wind_ms
            if AFTER_HALF_HEIGHT_USE_UNDER_OUTLINE:
                try:
                    x_under, y_under, evidence_under, evidence_kind_under = func(
                        gray, empty_crop, zone, keep, cl, cr, use_under=True
                    )
                    met_under = calculate_metrics(x_under, y_under, zone, mm_per_pixel, fixed_center_x_px)
                    met_under = apply_center_height_mode(met_under, ref_met)
                    x_final, y_final, met_final = x_under, y_under, met_under
                    evidence, evidence_kind = evidence_under, evidence_kind_under
                    use_under = True
                except Exception as e:
                    print(f"  ERROR under-outline frame {frame_num}: {e}")

        x, y, met, temporal_info, temporal_reused = evaluate_temporal_envelope_candidate(
            x_candidate=x_final,
            y_candidate=y_final,
            met_candidate=met_final,
            compare_img_current=compare_img_current,
            compare_img_local_median=compare_img_local_median,
            compare_img_empty=empty_compare_img,
            keep=keep,
            previous_state=temporal_previous_state,
            zone=zone,
            mm_per_pixel=mm_per_pixel,
            fixed_center_x_px=fixed_center_x_px,
            phase_label="final_outline",
        )
        if temporal_reused:
            use_under = bool(temporal_previous_state.get("use_under", use_under))
            temporal_previous_state["consecutive_reuses"] = int(temporal_previous_state.get("consecutive_reuses", 0)) + 1
            evidence_kind = str(evidence_kind) + "_TEMPORAL_REUSED"

        if met is not None and not temporal_reused:
            temporal_previous_state = {
                "frame": frame_num,
                "x": _copy_profile_array(x),
                "y": _copy_profile_array(y),
                "met": dict(met),
                "compare_img": compare_img_current.copy() if compare_img_current is not None else None,
                "use_under": bool(use_under),
                "consecutive_reuses": 0,
            }
        elif frame_num == 0 and met is not None:
            temporal_previous_state = {
                "frame": frame_num,
                "x": _copy_profile_array(x),
                "y": _copy_profile_array(y),
                "met": dict(met),
                "compare_img": compare_img_current.copy() if compare_img_current is not None else None,
                "use_under": bool(use_under),
                "consecutive_reuses": 0,
            }

        if met is not None:
            area_ref = ref_met["area_pixels"] if ref_met else None
            height_ref = ref_met["max_height_px"] if ref_met else None
            remaining_area_fraction = (met["area_pixels"] / area_ref) if area_ref and area_ref > 0 else None
            remaining_height_fraction = (met["max_height_px"] / height_ref) if height_ref and height_ref > 0 else None
        else:
            remaining_area_fraction = remaining_height_fraction = None

        row_out = {
            "experiment_id": experiment_id,
            "frame": frame_num,
            "filename": basename,
            "time_sec": time_sec,
            "phase": phase,
            "wind_hz": wind_hz,
            "wind_ms": wind_ms,
            "method": method,
            "outline_mode": "under" if use_under else "top",
            "fixed_center_x_px_crop": fixed_center_x_px,
            "fixed_center_x_px_full": (fixed_center_x_px + crop.x0) if fixed_center_x_px is not None else None,
            "critical_frame_so_far": critical_frame,
            "remaining_area_fraction": remaining_area_fraction,
            "remaining_height_fraction": remaining_height_fraction,
            "height_mode": met.get("height_mode") if met else None,
            "temporal_envelope_lock_enabled": TEMPORAL_ENVELOPE_LOCK_ENABLED,
            **temporal_info,
        }
        if met is not None:
            for k, v in met.items():
                if k not in ("x_profile", "height_profile", "aor_left_line", "aor_right_line"):
                    row_out[k] = v
            row_out["fixed_center_x_px_full"] = met["fixed_center_x_px"] + crop.x0
            row_out["dynamic_centroid_x_px_full"] = met["dynamic_centroid_x_px"] + crop.x0
        summary_rows.append(row_out)

        if len(x) > 0:
            for xx, yy in zip(x, y):
                profile_rows.append({
                    "experiment_id": experiment_id,
                    "frame": frame_num,
                    "filename": basename,
                    "time_sec": time_sec,
                    "wind_hz": wind_hz,
                    "wind_ms": wind_ms,
                    "method": method,
                    "temporal_action": temporal_info.get("temporal_action"),
                    "x_px_crop": float(xx),
                    "y_px_crop": float(yy),
                    "x_px_full": float(xx + crop.x0),
                    "y_px_full": float(yy + crop.y0),
                })

        if SAVE_OVERLAYS:
            save_overlay_v14style(gray, method, frame_num, x, y, evidence, evidence_kind,
                                  zone, met, overlay_dir, wind_ms=wind_ms, wind_hz=wind_hz)

        # V14-style analysis PNG for every processed frame.
        save_analysis_plot_v14style(
            gray=gray,
            method_name=method,
            frame_num=frame_num,
            basename=basename,
            time_sec=time_sec,
            zone=zone,
            x=x,
            y=y,
            met=met,
            ref_met=ref_met,
            rows_so_far=summary_rows,
            out_dir=analysis_dir,
            experiment_id=experiment_id,
            material=row.get("material"),
            initial_mass_g=row.get("initial_mass_g"),
            pipe_diameter_mm=row.get("pipe_diameter_mm"),
            wind_ms=wind_ms,
            wind_hz=wind_hz,
            mm_per_pixel=mm_per_pixel,
        )

        if SAVE_MASKS and evidence is not None:
            cv2.imwrite(os.path.join(mask_dir, f"evidence_{frame_num:06d}.png"), evidence)

        if loop_i % 20 == 0 or loop_i == len(frame_indices) - 1:
            htxt = f"H={met['max_height_px']:.1f}" if met else "H=—"
            print(f"  {loop_i+1}/{len(frame_indices)} frame {frame_num}: {htxt}")

    # Clean the max-height time series AFTER all frames are measured.
    # No frames are deleted: raw height is kept in raw_max_height_px/mm, while max_height_px/mm
    # becomes the smooth physically constrained signal used in CSV/Excel/time-series plots.
    height_smoothing_summary = apply_height_timeseries_smoothing(summary_rows, mm_per_pixel)
    if height_smoothing_summary:
        print(
            f"  Height smoothing: raw final H={height_smoothing_summary['raw_final_height_px']:.2f}px, "
            f"smooth final H={height_smoothing_summary['smooth_final_height_px']:.2f}px "
            f"({height_smoothing_summary['method']}, window={height_smoothing_summary['rolling_median_window']})"
        )

    write_csv(os.path.join(method_dir, f"summary_{method}.csv"), summary_rows)
    write_csv(os.path.join(method_dir, f"profiles_{method}.csv"), profile_rows)

    # Per-experiment Excel workbook and v14-style time-series plot.
    write_experiment_workbook(method_dir, method, summary_rows, profile_rows)
    save_timeseries_plot_v14style(
        summary_rows,
        os.path.join(method_dir, "timeseries_canny_outermost_STRICT_TEMPORAL_LOCK_NO_REFRESH.png"),
        experiment_id,
        mm_per_pixel=mm_per_pixel,
    )

    save_json(os.path.join(method_dir, "method_config.json"), {
        "method": method,
        "processing_timestamp": PROCESSING_TIMESTAMP,
        "frame_mode": FRAME_MODE,
        "height_switch_fraction": HEIGHT_SWITCH_FRACTION,
        "switch_meaning": "under-outline starts when current height <= 80% of initial height, i.e. after 20% height loss",
        "after_half_height_use_under_outline": AFTER_HALF_HEIGHT_USE_UNDER_OUTLINE,
        "height_timeseries_smoothing_enabled": HEIGHT_TIMESERIES_SMOOTHING_ENABLED,
        "height_smoothing_method": "rolling median followed by isotonic non-increasing regression",
        "height_smooth_rolling_median_window": HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW,
        "height_smooth_enforce_nonincreasing": HEIGHT_SMOOTH_ENFORCE_NONINCREASING,
        "height_smooth_replace_reported_height": HEIGHT_SMOOTH_REPLACE_REPORTED_HEIGHT,
        "height_smoothing_summary": height_smoothing_summary,
        "temporal_envelope_lock_enabled": TEMPORAL_ENVELOPE_LOCK_ENABLED,
        "temporal_strict_freeze_if_image_stable": TEMPORAL_STRICT_FREEZE_IF_IMAGE_STABLE,
        "temporal_compare_use_preprocessed": TEMPORAL_COMPARE_USE_PREPROCESSED,
        "temporal_image_change_max": TEMPORAL_IMAGE_CHANGE_MAX,
        "temporal_binary_change_max_fraction": TEMPORAL_BINARY_CHANGE_MAX_FRACTION,
        "temporal_correlation_min": TEMPORAL_CORRELATION_MIN,
        "temporal_profile_jump_max_px": TEMPORAL_PROFILE_JUMP_MAX_PX,
        "temporal_max_consecutive_reuses": TEMPORAL_MAX_CONSECUTIVE_REUSES,
        "temporal_use_local_median_reference": TEMPORAL_USE_LOCAL_MEDIAN_REFERENCE,
        "temporal_local_reference_radius": TEMPORAL_LOCAL_REFERENCE_RADIUS,
        "temporal_local_min_images": TEMPORAL_LOCAL_MIN_IMAGES,
        "temporal_cache_max_images": TEMPORAL_CACHE_MAX_IMAGES,
        "exclude_frames_from_excel": sorted(parse_exclude_frames(row.get("exclude_frames", ""))),
        "top_edge_selection": "intensity-rise top: scan down each column and place outline on first brighter lower pixel after non-black start",
        "intensity_rise_black_threshold": INTENSITY_RISE_BLACK_THRESHOLD,
        "intensity_rise_delta": INTENSITY_RISE_DELTA,
        "crop": crop.__dict__,
        "zone_crop": zone.__dict__,
        "zone_full": zone_full.__dict__,
        "mm_per_pixel": mm_per_pixel,
    })

    # Master summary for this experiment + method.
    valid_rows = [r for r in summary_rows if r.get("max_height_px") is not None]
    if valid_rows:
        initial = next((r for r in valid_rows if r["frame"] == 0), valid_rows[0])
        final = valid_rows[-1]
    else:
        initial = final = {}

    master_rows.append({
        "experiment_id": experiment_id,
        "tiff_folder_name": row["tiff_folder_name"],
        "folder_path": row["folder_path"],
        "method": method,
        "material": row.get("material"),
        "initial_mass_g": row.get("initial_mass_g"),
        "pipe_diameter_mm": row.get("pipe_diameter_mm"),
        "ramp_duration_s": row.get("ramp_duration_s"),
        "max_frequency_hz": row.get("max_frequency_hz"),
        "processed_frames": len(frame_indices),
        "valid_frames": len(valid_rows),
        "exclude_frames": row.get("exclude_frames"),
        "height_timeseries_smoothing_enabled": HEIGHT_TIMESERIES_SMOOTHING_ENABLED,
        "height_smoothing_method": "rolling_median_then_isotonic_nonincreasing",
        "height_smoothing_window": HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW,
        "temporal_envelope_lock_enabled": TEMPORAL_ENVELOPE_LOCK_ENABLED,
        "temporal_reused_frames": sum(1 for r in summary_rows if r.get("temporal_action") == "reused_previous_envelope"),
        "temporal_accepted_frames": sum(1 for r in summary_rows if r.get("temporal_action") == "accepted_new_envelope"),
        "fixed_center_x_px_full": (fixed_center_x_px + crop.x0) if fixed_center_x_px is not None else None,
        "fixed_center_x_px_crop": fixed_center_x_px,
        "critical_frame_half_height": critical_frame,
        "critical_time_sec_half_height": critical_time_sec,
        "critical_hz_half_height": critical_wind_hz,
        "critical_speed_ms_half_height": critical_wind_ms,
        "initial_aor_deg": initial.get("angle_mean_deg"),
        "final_aor_deg": final.get("angle_mean_deg"),
        "initial_left_aor_deg": initial.get("angle_left_deg"),
        "initial_right_aor_deg": initial.get("angle_right_deg"),
        "final_left_aor_deg": final.get("angle_left_deg"),
        "final_right_aor_deg": final.get("angle_right_deg"),
        "initial_height_px": initial.get("max_height_px"),
        "final_height_px": final.get("max_height_px"),
        "initial_height_mm": initial.get("max_height_mm"),
        "final_height_mm": final.get("max_height_mm"),
        "initial_raw_height_px": initial.get("raw_max_height_px"),
        "final_raw_height_px": final.get("raw_max_height_px"),
        "initial_raw_height_mm": initial.get("raw_max_height_mm"),
        "final_raw_height_mm": final.get("raw_max_height_mm"),
        "initial_smooth_height_px": initial.get("max_height_smooth_px"),
        "final_smooth_height_px": final.get("max_height_smooth_px"),
        "initial_smooth_height_mm": initial.get("max_height_smooth_mm"),
        "final_smooth_height_mm": final.get("max_height_smooth_mm"),
        "initial_area_px2": initial.get("area_pixels"),
        "final_area_px2": final.get("area_pixels"),
        "initial_area_mm2": initial.get("area_mm2"),
        "final_area_mm2": final.get("area_mm2"),
        "final_remaining_height_fraction": final.get("remaining_height_fraction"),
        "final_remaining_area_fraction": final.get("remaining_area_fraction"),
        "result_method_dir": method_dir,
    })


def write_master_excel(master_by_method: Dict[str, List[Dict]], path: str) -> None:
    ensure_dir(os.path.dirname(path))
    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for method, rows in master_by_method.items():
            df = pd.DataFrame(rows)
            sheet = method[:31]
            df.to_excel(writer, sheet_name=sheet, index=False)
    print(f"\nMaster Excel saved: {path}")


def main():
    print("=" * 80)
    print("FINAL INTENSITY-RISE TOP + UNDER CANNY + STRICT TEMPORAL ENVELOPE LOCK - NO REFRESH")
    print("=" * 80)
    print(f"EXPERIMENT_EXCEL: {EXPERIMENT_EXCEL}")
    print(f"BASE_OUT_DIR    : {BASE_OUT_DIR}")
    print(f"METHODS         : {', '.join(METHODS)}")
    print("=" * 80)

    rows = load_experiment_rows(EXPERIMENT_EXCEL)
    print(f"Loaded {len(rows)} experiment rows.")

    master_by_method = {m: [] for m in METHODS}

    for i, row in enumerate(rows, start=1):
        print("\n" + "=" * 80)
        print(f"EXPERIMENT {i}/{len(rows)}: {row['experiment_id']}")
        print(f"Folder: {row['folder_path']}")
        print(f"Geometry: {get_geometry_dir(row)}")
        print("=" * 80)
        for method in METHODS:
            try:
                process_one_experiment(row, method, master_by_method[method])
            except Exception as e:
                print(f"ERROR processing {row['experiment_id']} with {method}: {e}")
                master_by_method[method].append({
                    "experiment_id": row.get("experiment_id"),
                    "tiff_folder_name": row.get("tiff_folder_name"),
                    "folder_path": row.get("folder_path"),
                    "method": method,
                    "error": str(e),
                })

    master_path = os.path.join(BASE_OUT_DIR, "master_canny_intensityrise_STRICT_temporal_lock_biochar.xlsx")
    write_master_excel(master_by_method, master_path)

    print("\nALL DONE.")


if __name__ == "__main__":
    main()

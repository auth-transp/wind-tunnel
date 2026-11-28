#!/usr/bin/env python3
"""
Build an experiment-level master table from force-processed pile summaries.

This script reads the `summary_results_<experiment_id>.csv` files produced by
`compute_pile_forces_angle_based.py` and collapses each experiment into one row.
The resulting table is easier to use for thesis plots, parameter comparisons,
and nondimensional analysis.

Critical-point definition (changed)
-----------------------------------
The critical frame is now the COLLAPSE EVENT: the largest single frame-to-frame
decrease of the unsmoothed height `raw_max_height_mm`. The previous definition
-- largest cumulative loss of the smoothed height `max_height_mm`, ties broken
towards the lowest wind speed -- is retained under the `legacy_critical_*`
prefix so earlier tables remain comparable.

The change is required by the measurements. The deposit does not erode
progressively: in 111 of the 123 runs more than 80 per cent of the total height
loss occurs in one frame-to-frame step, and the median run has exactly one drop
event above 2 per cent of the initial height. `max_height_mm` is produced in
`process_dust_pile_from_geometry.py` by a width-5 rolling median followed by
isotonic non-increasing regression, which erases a collapse falling in the last
frames of a run. In 13 of 123 runs the smoothed series then misses more than
20 per cent of the height loss actually observed, and the tie-break returns the
earliest frame carrying an early measurement fluctuation. For `exp_f_1_30_1`
that produced a reported critical velocity of 0.207 m/s against an observed
collapse at 6.98 m/s.

Columns added alongside the critical block:

* `critical_velocity_bracket_ms` -- the wind-speed interval between the last
  pre-collapse frame and the collapse frame, i.e. the velocity resolution with
  which that run's threshold was measured;
* `residual_height_fraction` -- the height fraction surviving the collapse;
* `collapse_share_of_total_loss` and `collapse_event_count` -- abruptness
  diagnostics, so runs where a single-event definition is least safe can be
  reviewed.

`extract_collapse_events.py` performs the same detection standalone, together
with the validation statistics and the diagnostic figure.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Dict, List, Optional

import numpy as np
import pandas as pd


# =============================================================================
# Configuration
# =============================================================================

# BASE_OUT_DIR is the folder holding the results_<experiment> folders. It can be
# overridden with the BASE_OUT_DIR environment variable so the script runs
# against the extracted copy committed under processed/summary_results_extracted
# as well as against the full acquisition drive. OUT_DIR follows it unless
# MASTER_OUT_DIR is set.
BASE_OUT_DIR = Path(os.environ.get(
    "BASE_OUT_DIR", r"E:\Ioannidou_Camera_recordings\Camera\Processed"))
METHOD_DIR_EXACT = "method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH"
OUT_DIR = Path(os.environ.get(
    "MASTER_OUT_DIR", BASE_OUT_DIR / "META_FAST_ONE_PARAMETER_ANALYSIS"))

# This is the actual loading remaining on the pipe, estimated from the first
# force-processed frame. It is intentionally not the nominal funnel mass.
INITIAL_ON_PIPE_MASS_COLUMN = "pile_mass_estimated_g"


MATERIAL_MAP = {"b": "Biochar", "c": "CaO", "f": "Plain Flour"}
MATERIAL_CODE_NUMERIC = {"Biochar": 1.0, "CaO": 2.0, "Plain Flour": 3.0}
PIPE_MAP_MM = {"1": 31.0, "half": 21.0, "0.5": 21.0, "1/2": 21.0}


def ensure_dir(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)


def safe_float(value) -> float:
    try:
        if pd.isna(value):
            return np.nan
        return float(value)
    except Exception:
        return np.nan


def finite_series(series: pd.Series) -> pd.Series:
    values = pd.to_numeric(series, errors="coerce")
    return values[np.isfinite(values)]


def first_finite(series: pd.Series) -> float:
    values = finite_series(series)
    return float(values.iloc[0]) if len(values) else np.nan


def last_finite(series: pd.Series) -> float:
    values = finite_series(series)
    return float(values.iloc[-1]) if len(values) else np.nan


def max_finite(series: pd.Series) -> float:
    values = finite_series(series)
    return float(values.max()) if len(values) else np.nan


def min_finite(series: pd.Series) -> float:
    values = finite_series(series)
    return float(values.min()) if len(values) else np.nan


def parse_experiment_id(experiment_id: str) -> Dict[str, object]:
    parts = str(experiment_id).split("_")
    parsed = {
        "experiment_id": experiment_id,
        "material": None,
        "material_code_numeric": np.nan,
        "pipe_label": None,
        "pipe_outer_diameter_used_mm": np.nan,
        "initial_mass_nominal_from_id_g": np.nan,
        "repeat_id": np.nan,
    }

    if len(parts) >= 5 and parts[0] == "exp":
        material_token = parts[1].lower()
        pipe_token = parts[2].lower()
        material = MATERIAL_MAP.get(material_token, material_token)

        if pipe_token not in PIPE_MAP_MM and "half" in pipe_token:
            pipe_token = "half"

        parsed.update({
            "material": material,
            "material_code_numeric": MATERIAL_CODE_NUMERIC.get(material, np.nan),
            "pipe_label": "1 inch" if pipe_token == "1" else "half inch" if pipe_token == "half" else pipe_token,
            "pipe_outer_diameter_used_mm": PIPE_MAP_MM.get(pipe_token, np.nan),
            "initial_mass_nominal_from_id_g": safe_float(parts[3]),
            "repeat_id": safe_float(parts[4]),
        })

    return parsed


def find_summary_files() -> List[Path]:
    files = sorted(BASE_OUT_DIR.glob(f"results_exp_*/{METHOD_DIR_EXACT}/summary_results_exp_*.csv"))
    if not files:
        files = sorted(BASE_OUT_DIR.glob(f"**/{METHOD_DIR_EXACT}/summary_results_exp_*.csv"))
    return files


def add_summary_values(row: Dict[str, object], prefix: str, df: pd.DataFrame, column: str) -> None:
    if column in df.columns:
        row[f"initial_{prefix}"] = first_finite(df[column])
        row[f"final_{prefix}"] = last_finite(df[column])
        row[f"max_{prefix}"] = max_finite(df[column])
        row[f"min_{prefix}"] = min_finite(df[column])


# A frame-to-frame height drop of this fraction of the initial height counts
# as a distinct failure event.
EVENT_DROP_FRACTION = 0.02


def choose_legacy_critical_row(df: pd.DataFrame) -> pd.Series:
    """
    Select the critical frame as the largest cumulative loss of pile height.

    If several frames have the same height loss, the frame with the lower wind
    speed is selected. This is the definition used before the collapse-event
    revision; it is retained so earlier master tables remain comparable, but it
    is unsafe on the smoothed height series (see the module docstring).
    """
    height_col = None
    for column in ["max_height_mm", "max_height_smooth_mm", "raw_max_height_mm", "max_height_px"]:
        if column in df.columns:
            height_col = column
            break

    if height_col is None:
        return df.iloc[-1]

    heights = pd.to_numeric(df[height_col], errors="coerce")
    valid = df.loc[np.isfinite(heights)].copy()
    if valid.empty:
        return df.iloc[-1]

    valid_heights = pd.to_numeric(valid[height_col], errors="coerce")
    initial_height = float(valid_heights.iloc[0])
    valid["_cumulative_height_loss"] = initial_height - valid_heights

    largest_loss = valid["_cumulative_height_loss"].max()
    tied = valid[np.isclose(valid["_cumulative_height_loss"], largest_loss, rtol=1e-9, atol=1e-12)].copy()

    if "wind_ms" in tied.columns:
        tied["_wind_for_tie"] = pd.to_numeric(tied["wind_ms"], errors="coerce")
        tied = tied.sort_values("_wind_for_tie", na_position="last")

    return tied.iloc[0]


def choose_critical_row(df: pd.DataFrame) -> pd.Series:
    """
    Select the critical frame as the deposit collapse event.

    The collapse is the largest single frame-to-frame decrease of the
    UNSMOOTHED height, so that a step occurring in the final frames is not
    removed by the rolling median applied upstream. The frame returned is the
    one AT the collapse, i.e. the first frame showing the reduced deposit, so
    its wind speed is the velocity at which the deposit failed.
    """
    height_col = None
    for column in ["raw_max_height_mm", "raw_max_height_px", "max_height_mm"]:
        if column in df.columns:
            height_col = column
            break

    if height_col is None:
        return df.iloc[-1]

    ordered = df.sort_values("frame") if "frame" in df.columns else df
    heights = pd.to_numeric(ordered[height_col], errors="coerce").to_numpy(dtype=float)
    if len(heights) < 2 or not np.isfinite(heights[0]) or heights[0] <= 0:
        return ordered.iloc[-1]

    drops = -np.diff(heights / heights[0])
    if not np.isfinite(drops).any():
        return ordered.iloc[-1]

    return ordered.iloc[int(np.nanargmax(drops)) + 1]


def collapse_event_metrics(df: pd.DataFrame) -> Dict[str, object]:
    """
    Describe the collapse event: its velocity bracket, residual and abruptness.
    """
    blank = {
        "critical_velocity_bracket_ms": np.nan,
        "residual_height_fraction": np.nan,
        "collapse_share_of_total_loss": np.nan,
        "collapse_event_count": np.nan,
        "frames_after_collapse": np.nan,
    }
    if "raw_max_height_mm" not in df.columns:
        return blank

    ordered = df.sort_values("frame") if "frame" in df.columns else df
    heights = pd.to_numeric(ordered["raw_max_height_mm"], errors="coerce").to_numpy(dtype=float)
    if len(heights) < 2 or not np.isfinite(heights[0]) or heights[0] <= 0:
        return blank

    fraction = heights / heights[0]
    drops = -np.diff(fraction)
    if not np.isfinite(drops).any():
        return blank

    index = int(np.nanargmax(drops))
    total_loss = fraction[0] - fraction[-1]
    wind = pd.to_numeric(ordered.get("wind_ms"), errors="coerce").to_numpy(dtype=float) \
        if "wind_ms" in ordered.columns else np.full(len(fraction), np.nan)

    return {
        "critical_velocity_bracket_ms": float(wind[index + 1] - wind[index]),
        "residual_height_fraction": float(fraction[index + 1]),
        "collapse_share_of_total_loss": float(drops[index] / total_loss) if total_loss > 1e-9 else np.nan,
        "collapse_event_count": int(np.nansum(drops > EVENT_DROP_FRACTION)),
        "frames_after_collapse": int(len(fraction) - 1 - (index + 1)),
    }


def collapse_experiment(path: Path) -> Optional[Dict[str, object]]:
    try:
        df = pd.read_csv(path)
    except Exception as exc:
        print(f"Failed to read {path}: {exc}")
        return None

    if df.empty:
        return None

    df = df.loc[:, ~df.columns.duplicated()].copy()
    experiment_id = str(df["experiment_id"].iloc[0]) if "experiment_id" in df.columns else path.stem.replace("summary_results_", "")

    row: Dict[str, object] = parse_experiment_id(experiment_id)
    row["source_file"] = str(path)
    row["frame_count"] = int(len(df))

    if INITIAL_ON_PIPE_MASS_COLUMN in df.columns:
        row["initial_mass_on_pipe_g"] = first_finite(df[INITIAL_ON_PIPE_MASS_COLUMN])
        row["initial_mass_on_pipe_source"] = "first_frame_pile_mass_estimated_g"
    else:
        row["initial_mass_on_pipe_g"] = np.nan
        row["initial_mass_on_pipe_source"] = "missing_pile_mass_estimated_g"

    summary_columns = {
        "max_height_mm": "max_height_mm",
        "area_mm2": "area_mm2",
        "fwhm_mm": "fwhm_mm",
        "full_width_mm": "full_width_mm",
        "angle_mean_deg": "angle_mean_deg",
        "remaining_area_fraction": "remaining_area_fraction",
        "remaining_height_fraction": "remaining_height_fraction",
        "pile_volume_true_on_pipe_cm3": "pile_volume_true_on_pipe_cm3",
        "pile_projected_frontal_area_cm2": "pile_projected_frontal_area_cm2",
        "pile_free_surface_lateral_area_cm2": "pile_free_surface_lateral_area_cm2",
        "pile_pipe_contact_surface_area_cm2": "pile_pipe_contact_surface_area_cm2",
        "pile_mass_estimated_g": "pile_mass_estimated_g",
        "pile_weight_force_on_pipe_N": "pile_weight_force_on_pipe_N",
        "pile_drag_force_N": "pile_drag_force_N",
        "pile_friction_force_max_N": "pile_friction_force_max_N",
        "pile_drag_to_friction_ratio": "pile_drag_to_friction_ratio",
        "pile_mean_contact_pressure_Pa": "pile_mean_contact_pressure_Pa",
        "wind_ms": "wind_ms",
        "wind_hz": "wind_hz",
        "time_sec": "time_sec",
    }

    for column, prefix in summary_columns.items():
        add_summary_values(row, prefix, df, column)

    critical = choose_critical_row(df)
    critical_columns = [
        ("critical_time_sec", "time_sec"),
        ("critical_wind_ms", "wind_ms"),
        ("critical_wind_hz", "wind_hz"),
        ("critical_max_height_mm", "max_height_mm"),
        ("critical_area_mm2", "area_mm2"),
        ("critical_remaining_height_fraction", "remaining_height_fraction"),
        ("critical_remaining_area_fraction", "remaining_area_fraction"),
        ("critical_pile_drag_force_N", "pile_drag_force_N"),
        ("critical_pile_friction_force_max_N", "pile_friction_force_max_N"),
        ("critical_pile_drag_to_friction_ratio", "pile_drag_to_friction_ratio"),
        ("critical_pile_mass_estimated_g", "pile_mass_estimated_g"),
        ("critical_pile_volume_true_on_pipe_cm3", "pile_volume_true_on_pipe_cm3"),
    ]

    for output_column, source_column in critical_columns:
        row[output_column] = safe_float(critical.get(source_column, np.nan))

    # Collapse-event descriptors: velocity bracket, residual deposit, abruptness.
    row.update(collapse_event_metrics(df))

    # Previous definition, retained for comparison with earlier master tables.
    legacy = choose_legacy_critical_row(df)
    for output_column, source_column in critical_columns:
        row[output_column.replace("critical_", "legacy_critical_", 1)] = safe_float(
            legacy.get(source_column, np.nan)
        )

    pipe_diameter_m = safe_float(row.get("pipe_outer_diameter_used_mm")) / 1000.0
    initial_height_m = safe_float(row.get("initial_max_height_mm")) / 1000.0
    critical_wind_ms = safe_float(row.get("critical_wind_ms"))

    rho_air = 1.225
    mu_air = 1.81e-5
    gravity = 9.81

    if np.isfinite(pipe_diameter_m) and pipe_diameter_m > 0:
        row["initial_H_over_D"] = initial_height_m / pipe_diameter_m if np.isfinite(initial_height_m) else np.nan
        row["critical_Re_pipe_D"] = rho_air * critical_wind_ms * pipe_diameter_m / mu_air if np.isfinite(critical_wind_ms) else np.nan
        row["critical_Fr_pipe_D"] = critical_wind_ms / np.sqrt(gravity * pipe_diameter_m) if np.isfinite(critical_wind_ms) else np.nan
    else:
        row["initial_H_over_D"] = np.nan
        row["critical_Re_pipe_D"] = np.nan
        row["critical_Fr_pipe_D"] = np.nan

    return row


def make_light_frame(path: Path) -> Optional[pd.DataFrame]:
    try:
        df = pd.read_csv(path)
    except Exception:
        return None

    columns_to_keep = [
        "experiment_id",
        "frame",
        "time_sec",
        "wind_ms",
        "wind_hz",
        "material_resolved",
        "pipe_outer_diameter_used_mm",
        "max_height_mm",
        "area_mm2",
        "remaining_height_fraction",
        "remaining_area_fraction",
        "pile_mass_estimated_g",
        "pile_drag_force_N",
        "pile_friction_force_max_N",
        "pile_drag_to_friction_ratio",
        "pile_volume_true_on_pipe_cm3",
        "pile_projected_frontal_area_cm2",
    ]
    keep = [column for column in columns_to_keep if column in df.columns]
    return df[keep].copy() if keep else None


def main() -> None:
    ensure_dir(OUT_DIR)
    files = find_summary_files()

    print("=" * 88)
    print("EXPERIMENT MASTER TABLE BUILD")
    print("=" * 88)
    print(f"BASE_OUT_DIR : {BASE_OUT_DIR}")
    print(f"Files found  : {len(files)}")

    rows: List[Dict[str, object]] = []
    light_frames: List[pd.DataFrame] = []

    for index, file_path in enumerate(files, 1):
        row = collapse_experiment(file_path)
        if row is not None:
            rows.append(row)

        light_frame = make_light_frame(file_path)
        if light_frame is not None:
            light_frames.append(light_frame)

        if index % 25 == 0:
            print(f"Processed {index}/{len(files)} files...")

    experiment_df = pd.DataFrame(rows)
    experiment_df = experiment_df.loc[:, ~experiment_df.columns.duplicated()]

    master_path = OUT_DIR / "00_fast_experiment_master.csv"
    experiment_df.to_csv(master_path, index=False, encoding="utf-8-sig")

    if light_frames:
        frame_df = pd.concat(light_frames, ignore_index=True)
        frame_df.to_csv(OUT_DIR / "00_fast_per_frame_light.csv", index=False, encoding="utf-8-sig")
        frame_rows = len(frame_df)
    else:
        frame_rows = 0

    used_mass = int(
        pd.to_numeric(experiment_df.get("initial_mass_on_pipe_g", pd.Series(dtype=float)), errors="coerce")
        .notna()
        .sum()
    )

    summary = (
        f"Experiments found: {len(files)}\n"
        f"Experiment rows created: {len(experiment_df)}\n"
        f"Experiments with initial on-pipe mass from first-frame pile_mass_estimated_g: {used_mass}\n"
        f"Light per-frame rows: {frame_rows}\n"
        f"Master file: {master_path}\n"
    )

    (OUT_DIR / "00_fast_run_summary.txt").write_text(summary, encoding="utf-8")
    print(summary)
    print("Done.")


if __name__ == "__main__":
    main()

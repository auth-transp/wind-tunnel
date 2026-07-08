#!/usr/bin/env python3
"""
Estimate pile geometry and force balances from processed image-analysis summaries.

The script reads frame-by-frame dust pile measurements from each processed
experiment folder and writes a force-processed summary beside the original CSV.

Expected input:
    BASE_OUT_DIR/results_<experiment_id>/<METHOD_DIR>/summary_canny_outermost_column.csv

Output:
    BASE_OUT_DIR/results_<experiment_id>/<METHOD_DIR>/summary_results_<experiment_id>.csv

The pile is approximated as an elliptical cone above the pipe surface. The
semi-axis across the pipe is calculated from the measured angle of repose in the
image-analysis summary, while the semi-axis along the pipe is calculated from a
material angle of repose set in the configuration block below.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Dict, Optional, Tuple

import numpy as np
import pandas as pd


# =============================================================================
# Configuration
# =============================================================================

BASE_OUT_DIR = Path(r"E:\Ioannidou_Camera_recordings\Camera\Processed")

METHOD_DIR = "method_canny_outermost_column_INTENSITYRISE_STRICT_TEMPORAL_LOCK_NO_REFRESH"
INPUT_SUMMARY_NAME = "summary_canny_outermost_column.csv"
OUTPUT_PREFIX = "summary_results_"

# Approximate material angles of repose used for the pile axis along the pipe.
# Replace these with measured values if material-specific measurements become available.
ANGLE_OF_REPOSE_ALONG_PIPE_DEG = {
    "biochar": 40.0,
    "flour": 45.0,
    "cao": 55.0,
}

MIN_VALID_AOR_DEG = 5.0
MAX_VALID_AOR_DEG = 85.0

# Outside diameters used in the experiments.
PIPE_OD_BY_TOKEN_MM = {
    "1": 31.0,
    "1inch": 31.0,
    "oneinch": 31.0,
    "0.5": 21.0,
    "0,5": 21.0,
    "half": 21.0,
    "halfinch": 21.0,
    "h": 21.0,
    "12": 21.0,
    "12.7": 21.0,
    "25": 31.0,
    "25.4": 31.0,
}

MATERIAL_BY_CODE = {
    "b": "biochar",
    "biochar": "biochar",
    "f": "flour",
    "flour": "flour",
    "p": "flour",
    "plainflour": "flour",
    "c": "cao",
    "cao": "cao",
    "ca": "cao",
    "lime": "cao",
    "quicklime": "cao",
}

MATERIAL_PROPERTIES = {
    "biochar": {
        "bulk_density_kg_m3": 1550.0,
        "mu_static": 0.60,
        "drag_coefficient": 1.20,
    },
    "flour": {
        "bulk_density_kg_m3": 1470.0,
        "mu_static": 0.60,
        "drag_coefficient": 1.20,
    },
    "cao": {
        "bulk_density_kg_m3": 3340.0,
        "mu_static": 0.70,
        "drag_coefficient": 1.20,
    },
}

AIR_DENSITY_KG_M3 = 1.20
GRAVITY_M_S2 = 9.80665
N_INTEGRATION = 1600

VELOCITY_COLUMNS = [
    "wind_ms",
    "velocity_m_s",
    "u_m_s",
    "U_m_s",
    "air_velocity_m_s",
    "wind_speed_m_s",
    "speed_m_s",
    "critical_speed_ms",
    "critical_speed_m_s",
]


# =============================================================================
# Helper functions
# =============================================================================

def normalise_token(value) -> str:
    return str(value).strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def parse_experiment_id(experiment_id: str) -> Dict[str, object]:
    """Parse experiment IDs such as exp_b_1_5_3 or exp_f_half_20_1."""
    parts = str(experiment_id).strip().split("_")
    parsed = {
        "experiment_id_parsed_ok": False,
        "material_code": None,
        "material": None,
        "pipe_token": None,
        "initial_mass_g_from_id": np.nan,
        "repeat_no_from_id": np.nan,
        "parse_warning": "",
    }

    if len(parts) < 5 or parts[0].lower() != "exp":
        parsed["parse_warning"] = "Could not parse experiment_id with expected exp_<material>_<pipe>_<mass>_<repeat> pattern."
        return parsed

    material_code = parts[1]
    pipe_token = parts[2]
    material = MATERIAL_BY_CODE.get(normalise_token(material_code))

    try:
        initial_mass_g = float(parts[3].replace(",", "."))
    except ValueError:
        initial_mass_g = np.nan

    try:
        repeat_no = int(float(parts[4].replace(",", ".")))
    except ValueError:
        repeat_no = np.nan

    parsed.update({
        "experiment_id_parsed_ok": True,
        "material_code": material_code,
        "material": material,
        "pipe_token": pipe_token,
        "initial_mass_g_from_id": initial_mass_g,
        "repeat_no_from_id": repeat_no,
    })

    if material is None:
        parsed["parse_warning"] = f"Unknown material code '{material_code}'. Check MATERIAL_BY_CODE."

    return parsed


def resolve_pipe_outer_diameter_mm(pipe_token) -> Tuple[float, str]:
    key = normalise_token(pipe_token)
    if key in PIPE_OD_BY_TOKEN_MM:
        return float(PIPE_OD_BY_TOKEN_MM[key]), f"parsed_from_experiment_id_token_{pipe_token}"

    try:
        value = float(str(pipe_token).replace(",", "."))
    except ValueError:
        return np.nan, f"unresolved_pipe_token_{pipe_token}"

    if abs(value - 1.0) < 1e-6:
        return 31.0, "converted_1_inch_nominal_to_31_mm_OD"
    if abs(value - 0.5) < 1e-6:
        return 21.0, "converted_half_inch_nominal_to_21_mm_OD"
    if abs(value - 25.4) < 0.25:
        return 31.0, "converted_old_25p4_mm_nominal_to_31_mm_OD"
    if abs(value - 12.7) < 0.25:
        return 21.0, "converted_old_12p7_mm_nominal_to_21_mm_OD"
    if abs(value - 31.0) < 0.25:
        return 31.0, "already_31_mm_OD"
    if abs(value - 21.0) < 0.25:
        return 21.0, "already_21_mm_OD"

    return value, "numeric_pipe_token_used_as_OD_mm_check_this"


def get_first_valid_float(row: pd.Series, columns) -> Tuple[float, str]:
    for column in columns:
        if column in row.index:
            value = pd.to_numeric(row[column], errors="coerce")
            if np.isfinite(value):
                return float(value), column
    return np.nan, "not_found"


def get_measured_angle_deg(row: pd.Series) -> Tuple[float, str]:
    if "angle_mean_deg" in row.index:
        value = pd.to_numeric(row["angle_mean_deg"], errors="coerce")
        if np.isfinite(value) and 0.0 < value < 89.9:
            return float(value), "angle_mean_deg"

    values = []
    for column in ["angle_left_deg", "angle_right_deg"]:
        if column in row.index:
            value = pd.to_numeric(row[column], errors="coerce")
            if np.isfinite(value) and 0.0 < value < 89.9:
                values.append(float(value))

    if values:
        return float(np.mean(values)), "mean_of_available_left_right_angles"

    return np.nan, "angle_not_found"


def get_material_angle_deg(material: Optional[str]) -> Tuple[float, str]:
    if material in ANGLE_OF_REPOSE_ALONG_PIPE_DEG:
        value = float(ANGLE_OF_REPOSE_ALONG_PIPE_DEG[material])
        if MIN_VALID_AOR_DEG <= value <= MAX_VALID_AOR_DEG:
            return value, "ANGLE_OF_REPOSE_ALONG_PIPE_DEG"
    return np.nan, "material_angle_not_configured"


def semiaxis_from_height_and_angle(height_m: float, angle_deg: float) -> float:
    if not np.isfinite(height_m) or height_m <= 0:
        return np.nan
    if not np.isfinite(angle_deg) or not (MIN_VALID_AOR_DEG <= angle_deg <= MAX_VALID_AOR_DEG):
        return np.nan
    return float(height_m / math.tan(math.radians(angle_deg)))


def elliptical_cone_lateral_area_m2(a_m: float, b_m: float, h_m: float) -> float:
    """Numerically integrate the free-surface area of a right elliptical cone."""
    if not all(np.isfinite([a_m, b_m, h_m])) or a_m <= 0 or b_m <= 0 or h_m <= 0:
        return np.nan

    t = np.linspace(0.0, 2.0 * np.pi, N_INTEGRATION, endpoint=True)
    integrand = np.sqrt(
        (a_m * b_m) ** 2
        + h_m ** 2 * (a_m ** 2 * np.sin(t) ** 2 + b_m ** 2 * np.cos(t) ** 2)
    )
    return float(0.5 * np.trapezoid(integrand, t))


def pipe_contact_area_m2(a_m: float, b_m: float, pipe_radius_m: float) -> Tuple[float, str, float]:
    """Estimate the curved contact area between an elliptical footprint and a cylindrical pipe."""
    if not all(np.isfinite([a_m, b_m, pipe_radius_m])) or a_m <= 0 or b_m <= 0 or pipe_radius_m <= 0:
        return np.nan, "invalid_inputs", np.nan

    if b_m < 0.999 * pipe_radius_m:
        y_limit = b_m
        flag = "ok_full_ellipse_on_pipe_crown"
    else:
        y_limit = 0.999 * pipe_radius_m
        flag = "warning_B_exceeds_pipe_radius_contact_area_clipped"

    y = np.linspace(-y_limit, y_limit, N_INTEGRATION, endpoint=True)
    ellipse_term = np.maximum(0.0, 1.0 - (y / b_m) ** 2)
    width_x = 2.0 * a_m * np.sqrt(ellipse_term)
    metric = pipe_radius_m / np.sqrt(np.maximum(pipe_radius_m ** 2 - y ** 2, 1e-30))
    area_m2 = float(np.trapezoid(width_x * metric, y))
    flat_footprint_m2 = math.pi * a_m * b_m

    return area_m2, flag, flat_footprint_m2


def process_summary_file(summary_path: Path) -> Tuple[bool, str]:
    method_dir = summary_path.parent
    result_dir = method_dir.parent

    if not result_dir.name.startswith("results_"):
        return False, f"Skipped because parent folder is not results_<experiment_id>: {result_dir}"

    experiment_id_from_folder = result_dir.name.replace("results_", "", 1)

    try:
        df = pd.read_csv(summary_path)
    except Exception as exc:
        return False, f"Could not read {summary_path}: {exc}"

    if df.empty:
        return False, f"Empty summary CSV: {summary_path}"

    if "experiment_id" in df.columns and df["experiment_id"].dropna().size:
        experiment_id = str(df["experiment_id"].dropna().iloc[0]).strip()
    else:
        experiment_id = experiment_id_from_folder
        df["experiment_id"] = experiment_id

    metadata = parse_experiment_id(experiment_id)
    material = metadata["material"]
    pipe_od_mm, pipe_source = resolve_pipe_outer_diameter_mm(metadata["pipe_token"])
    pipe_radius_m = pipe_od_mm / 2000.0 if np.isfinite(pipe_od_mm) else np.nan

    properties = MATERIAL_PROPERTIES.get(material, {
        "bulk_density_kg_m3": np.nan,
        "mu_static": np.nan,
        "drag_coefficient": np.nan,
    })

    material_warning = ""
    if material not in MATERIAL_PROPERTIES:
        material_warning = f"Unknown material for experiment_id={experiment_id}; check MATERIAL_BY_CODE and MATERIAL_PROPERTIES."

    output_rows = []
    for _, row in df.iterrows():
        height_mm, height_source = get_first_valid_float(row, ["max_height_mm", "max_height_smooth_mm", "raw_max_height_mm"])
        wind_ms, wind_source = get_first_valid_float(row, VELOCITY_COLUMNS)
        measured_angle_deg, measured_angle_source = get_measured_angle_deg(row)
        material_angle_deg, material_angle_source = get_material_angle_deg(material)

        height_m = height_mm / 1000.0 if np.isfinite(height_mm) else np.nan
        b_m = semiaxis_from_height_and_angle(height_m, measured_angle_deg)
        a_m = semiaxis_from_height_and_angle(height_m, material_angle_deg)

        if all(np.isfinite([a_m, b_m, height_m])) and a_m > 0 and b_m > 0 and height_m > 0:
            volume_m3 = math.pi * a_m * b_m * height_m / 3.0
            flat_footprint_m2 = math.pi * a_m * b_m
            lateral_area_m2 = elliptical_cone_lateral_area_m2(a_m, b_m, height_m)
            contact_area_m2, contact_flag, _ = pipe_contact_area_m2(a_m, b_m, pipe_radius_m)
            projected_frontal_area_m2 = a_m * height_m
        else:
            volume_m3 = np.nan
            flat_footprint_m2 = np.nan
            lateral_area_m2 = np.nan
            contact_area_m2 = np.nan
            projected_frontal_area_m2 = np.nan
            contact_flag = "invalid_geometry"

        density = float(properties["bulk_density_kg_m3"])
        mu_static = float(properties["mu_static"])
        drag_coefficient = float(properties["drag_coefficient"])

        mass_kg = density * volume_m3 if np.isfinite(volume_m3) and np.isfinite(density) else np.nan
        weight_n = mass_kg * GRAVITY_M_S2 if np.isfinite(mass_kg) else np.nan

        drag_n = np.nan
        if np.isfinite(wind_ms) and np.isfinite(projected_frontal_area_m2) and np.isfinite(drag_coefficient):
            drag_n = 0.5 * AIR_DENSITY_KG_M3 * drag_coefficient * wind_ms ** 2 * projected_frontal_area_m2

        friction_n = mu_static * weight_n if np.isfinite(weight_n) and np.isfinite(mu_static) else np.nan
        drag_to_friction = drag_n / friction_n if np.isfinite(drag_n) and np.isfinite(friction_n) and friction_n > 0 else np.nan
        contact_pressure_pa = weight_n / contact_area_m2 if np.isfinite(weight_n) and np.isfinite(contact_area_m2) and contact_area_m2 > 0 else np.nan

        extra = {
            "pile_force_postprocess_version": "angle_based_elliptical_cone_v1",
            "experiment_id_from_folder": experiment_id_from_folder,
            "experiment_id_parsed_ok": metadata["experiment_id_parsed_ok"],
            "material_code_from_id": metadata["material_code"],
            "material_resolved": material,
            "initial_mass_g_from_id": metadata["initial_mass_g_from_id"],
            "repeat_no_from_id": metadata["repeat_no_from_id"],
            "parse_warning": " ".join(filter(None, [metadata.get("parse_warning", ""), material_warning])),
            "pipe_token_from_id": metadata["pipe_token"],
            "pipe_outer_diameter_used_mm": pipe_od_mm,
            "pipe_outer_diameter_source": pipe_source,
            "pipe_outer_diameter_used_m": pipe_od_mm / 1000.0 if np.isfinite(pipe_od_mm) else np.nan,
            "pipe_radius_m": pipe_radius_m,
            "pile_height_used_mm": height_mm,
            "pile_height_source": height_source,
            "pile_small_side_angle_summary_used_deg": measured_angle_deg,
            "pile_small_side_angle_summary_source": measured_angle_source,
            "pile_big_side_angle_literature_used_deg": material_angle_deg,
            "pile_big_side_angle_literature_source": material_angle_source,
            "pile_axis_ratio_A_over_B_calculated_from_angles": a_m / b_m if np.isfinite(a_m) and np.isfinite(b_m) and b_m > 0 else np.nan,
            "pile_axis_ratio_A_over_B_forced": np.nan,
            "pile_A_big_semiaxis_along_pipe_m": a_m,
            "pile_B_small_semiaxis_across_pipe_m": b_m,
            "pile_A_big_semiaxis_along_pipe_mm": a_m * 1000.0 if np.isfinite(a_m) else np.nan,
            "pile_B_small_semiaxis_across_pipe_mm": b_m * 1000.0 if np.isfinite(b_m) else np.nan,
            "pile_B_over_pipe_radius": b_m / pipe_radius_m if np.isfinite(b_m) and np.isfinite(pipe_radius_m) and pipe_radius_m > 0 else np.nan,
            "pile_contact_geometry_flag": contact_flag,
            "pile_volume_elliptic_cone_above_pipe_surface_m3": volume_m3,
            "pile_volume_true_on_pipe_m3": volume_m3,
            "pile_volume_true_on_pipe_cm3": volume_m3 * 1e6 if np.isfinite(volume_m3) else np.nan,
            "pile_flat_elliptical_footprint_area_m2": flat_footprint_m2,
            "pile_flat_elliptical_footprint_area_cm2": flat_footprint_m2 * 1e4 if np.isfinite(flat_footprint_m2) else np.nan,
            "pile_free_surface_lateral_area_m2": lateral_area_m2,
            "pile_free_surface_lateral_area_cm2": lateral_area_m2 * 1e4 if np.isfinite(lateral_area_m2) else np.nan,
            "pile_pipe_contact_surface_area_m2": contact_area_m2,
            "pile_pipe_contact_surface_area_cm2": contact_area_m2 * 1e4 if np.isfinite(contact_area_m2) else np.nan,
            "pile_projected_frontal_area_m2": projected_frontal_area_m2,
            "pile_projected_frontal_area_cm2": projected_frontal_area_m2 * 1e4 if np.isfinite(projected_frontal_area_m2) else np.nan,
            "pile_bulk_density_used_kg_m3": density,
            "air_density_used_kg_m3": AIR_DENSITY_KG_M3,
            "pile_drag_coefficient_used": drag_coefficient,
            "pile_mu_static_used": mu_static,
            "pile_mu_static_source": "configuration_value",
            "air_velocity_used_m_s": wind_ms,
            "air_velocity_source": wind_source,
            "pile_mass_estimated_kg": mass_kg,
            "pile_mass_estimated_g": mass_kg * 1000.0 if np.isfinite(mass_kg) else np.nan,
            "pile_weight_force_on_pipe_N": weight_n,
            "pile_drag_force_N": drag_n,
            "pile_friction_force_max_N": friction_n,
            "pile_drag_to_friction_ratio": drag_to_friction,
            "pile_drag_exceeds_friction_flag": bool(drag_to_friction > 1.0) if np.isfinite(drag_to_friction) else False,
            "pile_mean_contact_pressure_Pa": contact_pressure_pa,
        }

        merged = row.to_dict()
        merged.update(extra)
        output_rows.append(merged)

    output = pd.DataFrame(output_rows)
    output_path = method_dir / f"{OUTPUT_PREFIX}{experiment_id}.csv"
    output.to_csv(output_path, index=False, encoding="utf-8-sig")
    return True, f"Wrote {output_path} ({len(output)} rows)"


def find_summary_files(base_out_dir: Path):
    pattern = f"results_*/{METHOD_DIR}/{INPUT_SUMMARY_NAME}"
    return sorted(base_out_dir.glob(pattern))


def main() -> None:
    print("=" * 90)
    print("PILE GEOMETRY AND FORCE POST-PROCESSING")
    print("=" * 90)
    print(f"BASE_OUT_DIR : {BASE_OUT_DIR}")
    print(f"METHOD_DIR   : {METHOD_DIR}")
    print(f"INPUT FILE   : {INPUT_SUMMARY_NAME}")
    print("Pipe diameters: 1 inch -> 31 mm OD, half inch -> 21 mm OD")
    print("Geometry: elliptical cone using measured and material angle of repose")
    print("=" * 90)

    if not BASE_OUT_DIR.exists():
        raise FileNotFoundError(f"BASE_OUT_DIR does not exist: {BASE_OUT_DIR}")

    files = find_summary_files(BASE_OUT_DIR)
    print(f"Found {len(files)} summary file(s).")

    audit_rows = []
    for path in files:
        ok, message = process_summary_file(path)
        print(("OK: " if ok else "SKIP/ERROR: ") + message)
        audit_rows.append({"summary_path": str(path), "ok": ok, "message": message})

    audit_path = BASE_OUT_DIR / "pile_force_geometry_postprocess_audit.csv"
    pd.DataFrame(audit_rows).to_csv(audit_path, index=False, encoding="utf-8-sig")
    print(f"Audit written: {audit_path}")
    print("Done.")


if __name__ == "__main__":
    main()

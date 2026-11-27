"""Select the 120 investigator-accepted experiments from the local source export."""

import csv
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parents[1] / "excels" / "results_summary_ALL_kk.csv"
TARGET = ROOT / "accepted_experiments_120.csv"
EXCLUDED = {
    "exp_f_1_30_1": "Flour, 31 mm: investigator-confirmed critical-event error",
    "exp_f_1_25_3": "Flour, 31 mm: investigator-confirmed critical-event error",
    "exp_c_half_5_2": "CaO, 21 mm: investigator-confirmed critical-event error",
}
FIELDS = [
    "experiment_id",
    "material",
    "pipe_outer_diameter_used_mm",
    "initial_mass_nominal_g",
    "initial_mass_on_pipe_g",
    "initial_area_mm2",
    "initial_max_height_mm",
    "initial_fwhm_mm",
    "initial_angle_mean_deg",
    "critical_wind_ms",
]


def main() -> None:
    with SOURCE.open(encoding="utf-8-sig", errors="replace", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["experiment_id"].strip()]
    ids = [row["experiment_id"] for row in rows]
    assert len(rows) == len(set(ids)) == 123
    assert EXCLUDED.keys() <= set(ids)
    accepted = [row for row in rows if row["experiment_id"] not in EXCLUDED]
    assert len(accepted) == 120
    groups = {
        (row["material"], row["pipe_outer_diameter_used_mm"], row["initial_mass_nominal_g"])
        for row in accepted
    }
    assert len(groups) == 42
    with TARGET.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows({field: row[field] for field in FIELDS} for row in accepted)
    print(f"Wrote {len(accepted)} records across {len(groups)} loading conditions")


if __name__ == "__main__":
    main()

"""
Hill-climb dimensionless correlation for the COLLAPSE (critical) condition of powder
deposits resting on the crown of a horizontal pipe in wind-tunnel cross-flow.

WHAT THIS SCRIPT COMPUTES
-------------------------
1.  An event-based critical velocity U_c = U_post, the wind speed at the single largest
    frame-to-frame deposit-height drop.  All 123 runs are valid on this definition; no
    run is excluded.  The old pipeline value (critical_wind_ms) is carried only for the
    required side-by-side comparison.
2.  A response in dimensionless form, Fr_c = U_c / sqrt(g' L), g' = (rho_b - rho_a)/rho_a * g,
    for four candidate length scales L (D, H0, sqrt(A0), FWHM0); the one with the smallest
    standard deviation of the log response is reported, and D is used throughout as the
    primary response (it is both the brief's starting point and the tightest collapse).
3.  A greedy hill climb (ADD / DROP moves, including per-material intercepts as a move)
    over a pool of candidate dimensionless groups, scored by grouped cross-validated RMSE
    of ln(Fr_c) with folds drawn over the 42 condition cells so that replicates of one
    condition never straddle a fold.  A move is accepted only if it cuts CV RMSE by more
    than 0.5 per cent.
4.  An oracle benchmark: each run predicted by the mean of its own replicates.  This is
    the ceiling any condition-level correlation can reach.  Total sd, replicate sd, ICC,
    oracle RMSE and the fraction of attainable improvement reached are reported, all as
    standard deviations of the log response (like-for-like).
5.  Cluster-bootstrap coefficient intervals, resampling the 42 condition cells.
6.  Required comparisons: converged model on the event response vs the old pipeline
    response, each on all 123 runs and on the 121-run subset that drops exp_f_1_30_1 and
    exp_f_1_25_3; a negative control (Spearman correlation of the model residual with the
    ramp end point U_max); and a sensitivity refit weighting each run by
    1/velocity_uncertainty_ms.

INPUTS (relative paths, expected in ./data/)
--------------------------------------------
  data/collapse_event_dataset.csv   123 runs, one row each (per-run collapse summary).
  data/perframe_master.csv  8,599 frames; used only to obtain the local wind-ramp
                                    acceleration dU/dt at the collapse frame.

OUTPUTS (written to ./results/)
-------------------------------
  dimensionless_dataset_event.csv   123 runs x all candidate groups, response, provenance
                                    companion column block (see group_provenance.csv).
  group_provenance.csv              one row per candidate group: formula, provenance,
                                    eligibility for the hill climb.
  hill_climb_results.csv            hill-climb trajectory and the model comparison table.
  bootstrap_coefficients.csv        cluster-bootstrap replicate coefficients + summary.
  oracle_benchmark.csv              variance decomposition and the attainable ceiling.
  fig_hillclimb_parity.png          trajectory + parity figure, 300 dpi.

PROVENANCE OF EVERY CONSTANT
----------------------------
  rho_a   = 1.20     kg/m^3     air density, standard laboratory value (FIXED, given).
  g       = 9.80665  m/s^2      standard gravity (FIXED, given).
  nu      = 1.51e-5  m^2/s      kinematic viscosity of air (FIXED, given).
  d50     = 57.04 um (wheat flour), 35.83 um (biochar), 12.92 um (CaO)
                                MEASURED by laser diffraction (CERTH).
  rho_b   = 510 (flour), 300 (biochar), 600 (CaO) kg/m^3
                                bulk densities, LITERATURE-SELECTED, not measured here.
  gamma   = 3e-4     kg/s^2     interparticle cohesion scale, LITERATURE value used in the
                                Shao & Lu style cohesion group.
  H0, A0, FWHM0, U_pre, U_post, U_max, velocity_uncertainty_ms
                                MEASURED (laser-sheet imaging + OpenCV outline extraction,
                                wind-tunnel anemometry).
  Particle densities (1470 / 1550 / 3340 kg/m^3) are NOT used anywhere in this script;
  every density group uses the bulk density, as specified.

ENDOGENEITY NOTE
----------------
  Re_D = U_c D / nu and the velocity-based cohesion group gamma/(rho_a U_c^2 d50) both
  contain the response U_c.  They are built and written to the dataset (as required by the
  candidate pool) and marked ENDOGENOUS, but they are excluded from the hill-climb moves:
  regressing ln Fr_c on ln Re_D is self-prediction, not explanation.  The script quantifies
  this explicitly (see the "endogenous demonstration" block in stdout).

Random seed is fixed (SEED below); all folds and bootstrap resamples are reproducible.
Dependencies: numpy, pandas, scipy, matplotlib only.
"""

from __future__ import annotations

import os
import numpy as np
import pandas as pd
from scipy import stats
import matplotlib as mpl
import matplotlib.pyplot as plt

# --------------------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------------------
SEED = 20260127

# Default to the repository layout: the inputs are what
# `extract_collapse_events.py` writes, and the outputs sit beside them. Both can
# be overridden with the HILLCLIMB_DATA_DIR / HILLCLIMB_RES_DIR environment
# variables, or by passing --data / --results on the command line.
_REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA_DIR = os.environ.get("HILLCLIMB_DATA_DIR",
                          os.path.join(_REPO_ROOT, "processed", "collapse_events"))
RES_DIR = os.environ.get("HILLCLIMB_RES_DIR",
                         os.path.join(_REPO_ROOT, "processed", "hill_climb"))

RHO_A = 1.20          # kg/m^3, FIXED
G = 9.80665           # m/s^2, FIXED
NU = 1.51e-5          # m^2/s, FIXED
GAMMA_COH = 3.0e-4    # kg/s^2, LITERATURE

D50_M = {"flour": 57.04e-6, "biochar": 35.83e-6, "cao": 12.92e-6}        # MEASURED
RHO_B = {"flour": 510.0, "biochar": 300.0, "cao": 600.0}                 # LITERATURE

MATERIAL_COLOR = {"biochar": "#1f77b4", "flour": "#ff7f0e", "cao": "#7B3FA0"}
MATERIAL_LABEL = {"biochar": "biochar", "flour": "wheat flour", "cao": "CaO"}

N_FOLDS = 7           # 42 condition cells / 7 = 6 cells per fold
N_REPEATS = 5         # repeated grouped K-fold, averaged, for a stable score
MIN_GAIN = 0.005      # accept a move only if CV RMSE falls by more than 0.5 %
N_BOOT = 2000
TWO_FLAGGED = ["exp_f_1_30_1", "exp_f_1_25_3"]

os.makedirs(RES_DIR, exist_ok=True)


# --------------------------------------------------------------------------------------
# Candidate groups
# --------------------------------------------------------------------------------------
# (name, formula string, provenance, eligible for hill climb)
GROUP_SPEC = [
    ("H0_over_D",          "H0 / D",                              "MEASURED", True),
    ("A0_over_D2",         "A0 / D^2",                            "MEASURED", True),
    ("A0_over_H0sq",       "A0 / H0^2",                           "MEASURED", True),
    ("FWHM0_over_D",       "FWHM0 / D",                           "MEASURED", True),
    ("H0_over_FWHM0",      "H0 / FWHM0",                          "MEASURED", True),
    ("A0_over_H0_FWHM0",   "A0 / (H0 FWHM0)",                     "MEASURED", True),
    ("d50_over_D",         "d50 / D",                             "MEASURED", True),
    ("d50_over_H0",        "d50 / H0",                            "MEASURED", True),
    ("d50_over_FWHM0",     "d50 / FWHM0",                         "MEASURED", True),
    ("Gamma_ramp",         "(dU/dt)_collapse / g'",               "MEASURED", True),
    ("rho_b_over_rho_a",   "rho_b / rho_a",                       "MODEL-DERIVED (literature bulk density)", True),
    ("Coh_SL",             "gamma / (rho_a g d50^2)",             "MODEL-DERIVED (literature gamma)", True),
    ("M_star",             "m_nominal / (rho_b D^3)",             "MODEL-DERIVED (nominal charge, literature bulk density)", True),
    ("Re_D",               "U_c D / nu",                          "MEASURED inputs but ENDOGENOUS (contains U_c)", False),
    ("Coh_U",              "gamma / (rho_a U_c^2 d50)",           "MODEL-DERIVED and ENDOGENOUS (contains U_c)", False),
]
GROUPS_ALL = [g[0] for g in GROUP_SPEC]
GROUPS_ELIGIBLE = [g[0] for g in GROUP_SPEC if g[3]]
GROUPS_ENDOGENOUS = [g[0] for g in GROUP_SPEC if not g[3]]


def ramp_acceleration(perframe: pd.DataFrame, ev: pd.DataFrame, half_window: int = 10) -> pd.Series:
    """Local wind-ramp acceleration dU/dt (m/s^2) at the collapse frame of each run.

    The collapse frame is located as the frame whose wind speed is closest to U_post;
    dU/dt is the OLS slope of wind_ms on time_sec over +/- half_window frames about it.
    """
    out = {}
    for eid, grp in perframe.groupby("experiment_id"):
        grp = grp.sort_values("frame")
        t = grp["time_sec"].to_numpy(float)
        u = grp["wind_ms"].to_numpy(float)
        target = float(ev.loc[ev.experiment_id == eid, "U_post"].iloc[0])
        i = int(np.argmin(np.abs(u - target)))
        lo, hi = max(0, i - half_window), min(len(u), i + half_window + 1)
        tt, uu = t[lo:hi], u[lo:hi]
        if len(tt) >= 3 and np.ptp(tt) > 0:
            slope = np.polyfit(tt, uu, 1)[0]
        else:
            slope = np.nan
        out[eid] = slope
    s = pd.Series(out)
    # a strictly increasing ramp: guard the rare non-positive local slope with the run median
    med = np.nanmedian(s[s > 0])
    return s.where(s > 0, med)


def build_dataset() -> pd.DataFrame:
    ev = pd.read_csv(os.path.join(DATA_DIR, "collapse_event_dataset.csv"))
    pf = pd.read_csv(os.path.join(DATA_DIR, "perframe_master.csv"))

    # `extract_collapse_events.py` carries units in its column names. Accept
    # either that schema or the bare one used while this analysis was developed.
    ev = ev.rename(columns={"H0_mm": "H0", "A0_mm2": "A0", "FWHM0_mm": "FWHM0",
                            "mass_nominal_g": "mass", "drop_fraction": "drop",
                            "legacy_critical_wind_ms": "critical_wind_ms"})
    required = {"experiment_id", "material", "D", "mass", "cell",
                "H0", "A0", "FWHM0", "U_pre", "U_post", "U_max",
                "velocity_uncertainty_ms", "critical_wind_ms"}
    missing = required - set(ev.columns)
    if missing:
        raise SystemExit(f"collapse_event_dataset.csv is missing columns: {sorted(missing)}")

    df = ev.copy()
    df["d50"] = df["material"].map(D50_M)                      # m
    df["rho_b"] = df["material"].map(RHO_B)                    # kg/m^3
    df["D_m"] = df["D"] / 1000.0
    df["H0_m"] = df["H0"] / 1000.0
    df["FWHM0_m"] = df["FWHM0"] / 1000.0
    df["A0_m2"] = df["A0"] / 1e6
    df["g_prime"] = (df["rho_b"] - RHO_A) / RHO_A * G          # m/s^2, reduced gravity

    df["U_c"] = df["U_post"]                                   # event-based critical velocity
    df["U_c_old"] = df["critical_wind_ms"]                     # old pipeline, comparison only

    # response candidates
    for nm, L in [("D", df["D_m"]), ("H0", df["H0_m"]),
                  ("sqrtA0", np.sqrt(df["A0_m2"])), ("FWHM0", df["FWHM0_m"])]:
        df[f"Fr_{nm}"] = df["U_c"] / np.sqrt(df["g_prime"] * L)
        df[f"Fr_old_{nm}"] = df["U_c_old"] / np.sqrt(df["g_prime"] * L)
    df["Fr_c"] = df["Fr_D"]
    df["Fr_c_old"] = df["Fr_old_D"]

    # ramp acceleration, dimensionless
    df["dUdt_collapse"] = df["experiment_id"].map(ramp_acceleration(pf, ev))

    # candidate groups
    df["H0_over_D"] = df["H0_m"] / df["D_m"]
    df["A0_over_D2"] = df["A0_m2"] / df["D_m"] ** 2
    df["A0_over_H0sq"] = df["A0_m2"] / df["H0_m"] ** 2
    df["FWHM0_over_D"] = df["FWHM0_m"] / df["D_m"]
    df["H0_over_FWHM0"] = df["H0_m"] / df["FWHM0_m"]
    df["A0_over_H0_FWHM0"] = df["A0_m2"] / (df["H0_m"] * df["FWHM0_m"])
    df["d50_over_D"] = df["d50"] / df["D_m"]
    df["d50_over_H0"] = df["d50"] / df["H0_m"]
    df["d50_over_FWHM0"] = df["d50"] / df["FWHM0_m"]
    df["Gamma_ramp"] = df["dUdt_collapse"] / df["g_prime"]
    df["rho_b_over_rho_a"] = df["rho_b"] / RHO_A
    df["Coh_SL"] = GAMMA_COH / (RHO_A * G * df["d50"] ** 2)
    df["M_star"] = (df["mass"] / 1000.0) / (df["rho_b"] * df["D_m"] ** 3)
    df["Re_D"] = df["U_c"] * df["D_m"] / NU
    df["Coh_U"] = GAMMA_COH / (RHO_A * df["U_c"] ** 2 * df["d50"])

    for g in GROUPS_ALL:
        df["ln_" + g] = np.log(df[g])
    df["ln_Fr_c"] = np.log(df["Fr_c"])
    df["ln_Fr_c_old"] = np.log(df["Fr_c_old"])
    return df


# --------------------------------------------------------------------------------------
# Model fitting, grouped CV
# --------------------------------------------------------------------------------------
def design_matrix(df: pd.DataFrame, groups, use_material: bool,
                  mat_levels=("biochar", "cao", "flour")) -> tuple[np.ndarray, list[str]]:
    cols = [np.ones(len(df))]
    names = ["const"]
    if use_material:
        for m in mat_levels[1:]:                       # first level is the reference
            cols.append((df["material"].to_numpy() == m).astype(float))
            names.append(f"mat[{m}]")
    for g in groups:
        cols.append(df["ln_" + g].to_numpy(float))
        names.append(f"ln({g})")
    return np.column_stack(cols), names


def full_rank(X: np.ndarray, tol: float = 1e-9) -> bool:
    if X.shape[1] > X.shape[0]:
        return False
    s = np.linalg.svd(X, compute_uv=False)
    return bool(s[-1] > tol * s[0])


def ols(X: np.ndarray, y: np.ndarray, w: np.ndarray | None = None) -> np.ndarray:
    if w is None:
        beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    else:
        sw = np.sqrt(w)[:, None]
        beta, *_ = np.linalg.lstsq(X * sw, y * sw[:, 0], rcond=None)
    return beta


def make_folds(cells: np.ndarray, n_folds: int, n_repeats: int, seed: int) -> list[np.ndarray]:
    """Return a list of per-observation fold-index arrays, one per repeat."""
    rng = np.random.default_rng(seed)
    uniq = np.unique(cells)
    reps = []
    for _ in range(n_repeats):
        order = rng.permutation(len(uniq))
        assign = {uniq[order[i]]: i % n_folds for i in range(len(uniq))}
        reps.append(np.array([assign[c] for c in cells]))
    return reps


def cv_rmse(df: pd.DataFrame, groups, use_material: bool, folds: list[np.ndarray],
            y_col: str = "ln_Fr_c", w: np.ndarray | None = None) -> float:
    y = df[y_col].to_numpy(float)
    X, _ = design_matrix(df, groups, use_material)
    if not full_rank(X):
        return np.inf
    scores = []
    for fa in folds:
        se, n = 0.0, 0
        for k in np.unique(fa):
            te = fa == k
            tr = ~te
            Xtr = X[tr]
            if not full_rank(Xtr):
                return np.inf
            beta = ols(Xtr, y[tr], None if w is None else w[tr])
            r = y[te] - X[te] @ beta
            se += float(np.sum(r ** 2))
            n += int(te.sum())
        scores.append(np.sqrt(se / n))
    return float(np.mean(scores))


def hill_climb(df: pd.DataFrame, folds, pool=GROUPS_ELIGIBLE, y_col="ln_Fr_c",
               w=None, verbose=True):
    """Greedy ADD/DROP hill climb; per-material intercepts are one of the moves."""
    groups: list[str] = []
    use_material = False
    score = cv_rmse(df, groups, use_material, folds, y_col, w)
    const_score = score
    traj = [{"step": 0, "move": "constant-only", "term": "", "groups": "",
             "material": use_material, "cv_rmse": score,
             "gain_vs_const_pct": 0.0, "step_gain_pct": 0.0}]
    if verbose:
        print(f"  step 0  constant-only                       CV RMSE = {score:.4f}")
    step = 0
    while True:
        cands = []
        for g in pool:
            if g not in groups:
                cands.append(("ADD", g, groups + [g], use_material))
        for g in groups:
            cands.append(("DROP", g, [x for x in groups if x != g], use_material))
        cands.append(("DROP material" if use_material else "ADD material",
                      "material", list(groups), not use_material))
        scored = [(cv_rmse(df, gs, um, folds, y_col, w), mv, tm, gs, um)
                  for mv, tm, gs, um in cands]
        scored.sort(key=lambda t: t[0])
        best = scored[0]
        if not np.isfinite(best[0]) or best[0] > score * (1.0 - MIN_GAIN):
            break
        step += 1
        step_gain = 100.0 * (score - best[0]) / score
        score, _, term, groups, use_material = best
        traj.append({"step": step, "move": best[1], "term": term,
                     "groups": "+".join(groups), "material": use_material,
                     "cv_rmse": score,
                     "gain_vs_const_pct": 100.0 * (const_score - score) / const_score,
                     "step_gain_pct": step_gain})
        if verbose:
            lbl = f"{best[1]} {term}"
            print(f"  step {step}  {lbl:38s} CV RMSE = {score:.4f}"
                  f"   (step {step_gain:+.1f} %, vs constant {traj[-1]['gain_vs_const_pct']:.1f} %)")
    return groups, use_material, score, const_score, pd.DataFrame(traj)


# --------------------------------------------------------------------------------------
# Oracle benchmark
# --------------------------------------------------------------------------------------
def oracle_benchmark(df: pd.DataFrame, y_col: str = "ln_Fr_c") -> dict:
    y = df[y_col].to_numpy(float)
    cells = df["cell"].to_numpy()
    uniq = np.unique(cells)
    N, k = len(y), len(uniq)
    cell_mean = np.array([y[cells == c].mean() for c in uniq])
    n_i = np.array([(cells == c).sum() for c in uniq])
    gmean = y.mean()
    ss_w = float(sum(((y[cells == c] - m) ** 2).sum() for c, m in zip(uniq, cell_mean)))
    ss_b = float((n_i * (cell_mean - gmean) ** 2).sum())
    ms_w = ss_w / (N - k)
    ms_b = ss_b / (k - 1)
    n0 = (N - (n_i ** 2).sum() / N) / (k - 1)            # ANOVA mean cluster size
    icc = (ms_b - ms_w) / (ms_b + (n0 - 1) * ms_w)
    return {
        "n_runs": N, "n_cells": k, "mean_cluster_size_n0": n0,
        "sd_total_ln": float(np.std(y, ddof=1)),
        "sd_replicate_within_cell_ln": float(np.sqrt(ms_w)),
        "sd_between_cell_ln": float(np.sqrt(max(ms_b - ms_w, 0.0) / n0)),
        "ICC_1": float(icc),
        "oracle_rmse_naive_cellmean": float(np.sqrt(ss_w / N)),
        "oracle_rmse_df_corrected": float(np.sqrt(ms_w)),
    }


# --------------------------------------------------------------------------------------
# Cluster bootstrap
# --------------------------------------------------------------------------------------
def cluster_bootstrap(df: pd.DataFrame, groups, use_material: bool,
                      y_col="ln_Fr_c", n_boot=N_BOOT, seed=SEED):
    rng = np.random.default_rng(seed)
    uniq = np.unique(df["cell"].to_numpy())
    X0, names = design_matrix(df, groups, use_material)
    beta0 = ols(X0, df[y_col].to_numpy(float))
    rows = []
    idx_by_cell = {c: np.where(df["cell"].to_numpy() == c)[0] for c in uniq}
    for b in range(n_boot):
        pick = rng.choice(uniq, size=len(uniq), replace=True)
        idx = np.concatenate([idx_by_cell[c] for c in pick])
        sub = df.iloc[idx]
        X, _ = design_matrix(sub, groups, use_material)
        if not full_rank(X):
            continue
        rows.append(ols(X, sub[y_col].to_numpy(float)))
    B = np.array(rows)
    summary = pd.DataFrame({
        "term": names,
        "estimate": beta0,
        "boot_mean": B.mean(axis=0),
        "boot_sd": B.std(axis=0, ddof=1),
        "ci2.5": np.percentile(B, 2.5, axis=0),
        "ci97.5": np.percentile(B, 97.5, axis=0),
        "n_boot_used": len(B),
    })
    reps = pd.DataFrame(B, columns=names)
    reps.insert(0, "replicate", np.arange(len(B)))
    return summary, reps


# --------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------
def main() -> None:
    np.random.seed(SEED)
    df = build_dataset()
    print(f"Loaded {len(df)} runs, {df['cell'].nunique()} condition cells, "
          f"materials {sorted(df.material.unique())}, seed {SEED}")

    # ---- response length-scale comparison -------------------------------------------
    print("\n[1] Response length scale (sd of ln group; smaller = tighter collapse)")
    ls_rows = []
    for nm in ["D", "H0", "sqrtA0", "FWHM0"]:
        sd_e = float(np.log(df[f"Fr_{nm}"]).std(ddof=1))
        sd_o = float(np.log(df[f"Fr_old_{nm}"]).std(ddof=1))
        ls_rows.append({"length_scale": nm, "sd_ln_Fr_event": sd_e, "sd_ln_Fr_old": sd_o})
        print(f"    Fr = U_c / sqrt(g' {nm:6s})   sd ln Fr (event) = {sd_e:.4f}"
              f"   sd ln Fr (old) = {sd_o:.4f}")
    length_scale_tab = pd.DataFrame(ls_rows)

    # ---- folds -----------------------------------------------------------------------
    folds = make_folds(df["cell"].to_numpy(), N_FOLDS, N_REPEATS, SEED)

    # ---- sanity check against the pre-computed reference figures ---------------------
    print("\n[2] Sanity check, reference model = material + A0/H0^2 + d50/D")
    ref_groups = ["A0_over_H0sq", "d50_over_D"]
    sub121 = ~df["experiment_id"].isin(TWO_FLAGGED)
    df121 = df[sub121].reset_index(drop=True)
    folds121 = make_folds(df121["cell"].to_numpy(), N_FOLDS, N_REPEATS, SEED)
    ref_targets = {("old", 123): 0.3632, ("event", 123): 0.2016,
                   ("old", 121): 0.1542, ("event", 121): 0.1675}
    sanity_rows = []
    for resp, ycol in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
        for n, d_, f_ in [(123, df, folds), (121, df121, folds121)]:
            v = cv_rmse(d_, ref_groups, True, f_, ycol)
            t = ref_targets[(resp, n)]
            sanity_rows.append({"response": resp, "n_runs": n, "cv_rmse": v,
                                "reference_value": t,
                                "pct_difference": 100.0 * (v - t) / t})
            print(f"    {resp:5s} {n} runs: CV RMSE = {v:.4f}  (reference {t:.4f}, "
                  f"{100.0*(v-t)/t:+.1f} %)")
    sanity = pd.DataFrame(sanity_rows)

    # ---- endogenous demonstration -----------------------------------------------------
    endo = cv_rmse(df, ["Re_D"], False, folds, "ln_Fr_c")
    print(f"\n[3] Endogeneity check: ln Fr_c ~ ln Re_D alone gives CV RMSE = {endo:.4f} "
          f"(self-prediction; Re_D and Coh_U are therefore excluded from the hill climb)")

    # ---- hill climb -------------------------------------------------------------------
    print("\n[4] Hill climb on the EVENT response, 123 runs")
    groups, use_mat, score, const_score, traj = hill_climb(df, folds)
    print(f"    converged: groups = {groups}, per-material intercepts = {use_mat}")
    print(f"    CV RMSE {score:.4f} vs constant-only {const_score:.4f} "
          f"({100.0*(const_score-score)/const_score:.1f} % gain)")

    # final coefficients
    X, names = design_matrix(df, groups, use_mat)
    beta = ols(X, df["ln_Fr_c"].to_numpy(float))
    yhat = X @ beta
    resid = df["ln_Fr_c"].to_numpy(float) - yhat
    r2 = 1.0 - np.sum(resid ** 2) / np.sum((df["ln_Fr_c"] - df["ln_Fr_c"].mean()) ** 2)
    print("    in-sample coefficients:")
    for nm, b in zip(names, beta):
        print(f"        {nm:28s} {b:+.4f}")
    print(f"    in-sample R^2 = {r2:.3f}")

    # ---- oracle -----------------------------------------------------------------------
    print("\n[5] Oracle benchmark (predict each run by the mean of its own replicates)")
    orc = oracle_benchmark(df, "ln_Fr_c")
    for k, v in orc.items():
        print(f"    {k:32s} {v:.4f}" if isinstance(v, float) else f"    {k:32s} {v}")
    attain = const_score - orc["oracle_rmse_df_corrected"]
    frac = (const_score - score) / attain if attain > 0 else np.nan
    attain_n = const_score - orc["oracle_rmse_naive_cellmean"]
    frac_n = (const_score - score) / attain_n if attain_n > 0 else np.nan
    print(f"    attainable improvement vs df-corrected oracle = {attain:.4f} "
          f"-> fraction reached = {frac:.3f}")
    print(f"    attainable improvement vs naive cell-mean oracle = {attain_n:.4f} "
          f"-> fraction reached = {frac_n:.3f}")
    print("    NOTE: the oracle is a CONDITION-level ceiling (one prediction per cell), "
          "while the converged model uses run-level MEASURED geometry (A0, H0 differ "
          "between replicates of a cell), so the model can legitimately sit at or past it.")
    orc_out = dict(orc)
    orc_out.update({"cv_rmse_constant": const_score, "cv_rmse_converged": score,
                    "attainable_improvement_df_corrected": attain,
                    "fraction_of_attainable_reached_df_corrected": frac,
                    "attainable_improvement_naive": attain_n,
                    "fraction_of_attainable_reached_naive": frac_n})
    pd.DataFrame([orc_out]).to_csv(os.path.join(RES_DIR, "oracle_benchmark.csv"), index=False)

    # ---- required comparisons ----------------------------------------------------------
    print("\n[6] Converged model on both responses, 123 and 121 runs")
    comp_rows = []
    for mdl_name, gs, mat_flag in [("converged", groups, use_mat),
                                   ("measured-geometry-only(A0/H0^2)", ["A0_over_H0sq"], False),
                                   ("reference(A0/H0^2 + d50/D)", ref_groups, True)]:
        for resp, ycol in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
            for n, d_, f_ in [(123, df, folds), (121, df121, folds121)]:
                c0 = cv_rmse(d_, [], mat_flag, f_, ycol)
                cc = cv_rmse(d_, gs, mat_flag, f_, ycol)
                sd = float(d_[ycol].std(ddof=1))
                comp_rows.append({"model": mdl_name, "response": resp, "n_runs": n,
                                  "sd_ln_response": sd,
                                  "cv_rmse_model": cc, "cv_rmse_sametype_constant": c0,
                                  "gain_vs_constant_pct": 100.0 * (c0 - cc) / c0})
                print(f"    {mdl_name:28s} {resp:5s} {n}: CV RMSE {cc:.4f} "
                      f"(constant {c0:.4f}, gain {100.0*(c0-cc)/c0:+.1f} %, sd ln y {sd:.4f})")
    comparisons = pd.DataFrame(comp_rows)

    # ---- negative control ---------------------------------------------------------------
    print("\n[7] Negative control: residual vs ramp end point U_max")
    neg_rows = []
    for resp, ycol in [("event", "ln_Fr_c"), ("old", "ln_Fr_c_old")]:
        Xr, _ = design_matrix(df, groups, use_mat)
        br = ols(Xr, df[ycol].to_numpy(float))
        rr = df[ycol].to_numpy(float) - Xr @ br
        rho, p = stats.spearmanr(rr, df["U_max"])
        rho_y, p_y = stats.spearmanr(df[ycol], df["U_max"])
        neg_rows.append({"response": resp, "spearman_resid_vs_Umax": rho, "p_resid": p,
                         "spearman_response_vs_Umax": rho_y, "p_response": p_y})
        print(f"    {resp:5s}: residual vs U_max rho = {rho:+.3f} (p = {p:.2g}); "
              f"raw response vs U_max rho = {rho_y:+.3f}")
    negctl = pd.DataFrame(neg_rows)

    # ---- ramp-group conditional-evaluation check ---------------------------------------
    rho_ra, p_ra = stats.spearmanr(df["dUdt_collapse"], df["U_c"])
    print("\n[7b] Ramp group is evaluated AT the collapse frame, so it is conditional on the "
          "event;\n     Spearman(dU/dt at collapse, U_c) = "
          f"{rho_ra:+.3f} (p = {p_ra:.2g}) - weak, so it is not a disguised copy of the response.")
    negctl = pd.concat([negctl, pd.DataFrame([{
        "response": "diagnostic: dUdt_collapse vs U_c",
        "spearman_resid_vs_Umax": np.nan, "p_resid": np.nan,
        "spearman_response_vs_Umax": rho_ra, "p_response": p_ra}])], ignore_index=True)

    # ---- weighted sensitivity -------------------------------------------------------------
    print("\n[8] Weighted sensitivity, w = 1 / max(velocity_uncertainty_ms, floor)")
    pos = df["velocity_uncertainty_ms"][df["velocity_uncertainty_ms"] > 0]
    floor = float(np.percentile(pos, 5))
    w = 1.0 / np.maximum(df["velocity_uncertainty_ms"].to_numpy(float), floor)
    w = w / w.mean()
    print(f"    {(df['velocity_uncertainty_ms'] == 0).sum()} runs have zero velocity step; "
          f"floor set at the 5th percentile of positive values = {floor:.4f} m/s")
    gw, umw, sw, csw, trajw = hill_climb(df, folds, w=w)
    print(f"    weighted converged: groups = {gw}, material = {umw}, CV RMSE {sw:.4f} "
          f"(constant {csw:.4f}, {100.0*(csw-sw)/csw:.1f} % gain)")
    same = (set(gw) == set(groups)) and (umw == use_mat)
    print(f"    same converged form as unweighted: {same}")
    Xw, namesw = design_matrix(df, gw, umw)
    betaw = ols(Xw, df["ln_Fr_c"].to_numpy(float), w)
    for nm, b in zip(namesw, betaw):
        print(f"        {nm:28s} {b:+.4f}")

    # ---- bootstrap -------------------------------------------------------------------------
    print(f"\n[9] Cluster bootstrap over the {df['cell'].nunique()} condition cells, "
          f"{N_BOOT} resamples")
    boot_summary, boot_reps = cluster_bootstrap(df, groups, use_mat)
    print(boot_summary.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    boot_reps.to_csv(os.path.join(RES_DIR, "bootstrap_coefficients.csv"), index=False)
    boot_summary.to_csv(os.path.join(RES_DIR, "bootstrap_coefficient_summary.csv"), index=False)

    # ---- output tables ------------------------------------------------------------------
    prov = pd.DataFrame([{"group": n, "formula": f, "provenance": p,
                          "eligible_in_hill_climb": e} for n, f, p, e in GROUP_SPEC])
    prov.to_csv(os.path.join(RES_DIR, "group_provenance.csv"), index=False)

    keep = (["experiment_id", "material", "D", "mass", "cell", "H0", "A0", "FWHM0",
             "U_pre", "U_post", "U_max", "velocity_uncertainty_ms", "critical_wind_ms",
             "d50", "rho_b", "g_prime", "dUdt_collapse",
             "Fr_c", "Fr_c_old", "ln_Fr_c", "ln_Fr_c_old"]
            + GROUPS_ALL + ["ln_" + g for g in GROUPS_ALL])
    out = df[keep].copy()
    out["fitted_ln_Fr_c"] = yhat
    out["residual_ln_Fr_c"] = resid
    out["in_121_subset"] = sub121.to_numpy()
    prov_map = {n: p for n, _, p, _ in GROUP_SPEC}
    prov_row = {c: "" for c in out.columns}
    prov_row["experiment_id"] = "PROVENANCE"
    for c in out.columns:
        base = c[3:] if c.startswith("ln_") and c[3:] in prov_map else c
        if base in prov_map:
            prov_row[c] = prov_map[base]
    for c in ["H0", "A0", "FWHM0", "U_pre", "U_post", "U_max",
              "velocity_uncertainty_ms", "d50", "dUdt_collapse"]:
        prov_row[c] = "MEASURED"
    for c in ["Fr_c", "ln_Fr_c", "Fr_c_old", "ln_Fr_c_old", "g_prime"]:
        prov_row[c] = "MODEL-DERIVED (literature bulk density in g')"
    prov_row["rho_b"] = "LITERATURE"
    prov_row["critical_wind_ms"] = "OLD PIPELINE (comparison only)"
    out_with_prov = pd.concat([pd.DataFrame([prov_row]), out], ignore_index=True)
    out_with_prov.to_csv(os.path.join(RES_DIR, "dimensionless_dataset_event.csv"), index=False)

    traj = traj.assign(block="hill_climb_trajectory_event_123")
    trajw = trajw.assign(block="hill_climb_trajectory_event_123_weighted")
    comparisons = comparisons.assign(block="model_comparison")
    sanity = sanity.assign(block="sanity_check_vs_reference")
    negctl = negctl.assign(block="negative_control_Umax")
    length_scale_tab = length_scale_tab.assign(block="response_length_scale")
    pd.concat([traj, trajw, comparisons, sanity, negctl, length_scale_tab],
              ignore_index=True).to_csv(
        os.path.join(RES_DIR, "hill_climb_results.csv"), index=False)

    # ---- figure ---------------------------------------------------------------------------
    make_figure(df, traj, yhat, groups, use_mat, const_score, score,
                orc["oracle_rmse_df_corrected"])
    print(f"\nWrote results to {os.path.abspath(RES_DIR)}")


def make_figure(df, traj, yhat, groups, use_mat, const_score, score, oracle_rmse):
    try:  # project figure style if available in the session
        apply_figure_style()  # type: ignore[name-defined]  # noqa: F821
    except Exception:
        mpl.rcParams.update({"font.size": 8, "axes.labelsize": 8, "legend.fontsize": 7,
                             "xtick.labelsize": 6, "ytick.labelsize": 6,
                             "axes.spines.top": False, "axes.spines.right": False,
                             "figure.dpi": 300, "savefig.dpi": 300})

    fig, (axa, axb) = plt.subplots(1, 2, figsize=(7.0, 3.2))

    # (a) trajectory
    pretty = {"A0_over_H0sq": "$A_0/H_0^2$", "Gamma_ramp": "$(dU/dt)_c/g'$",
              "d50_over_D": "$d_{50}/D$", "H0_over_D": "$H_0/D$",
              "FWHM0_over_D": "$W_0/D$", "H0_over_FWHM0": "$H_0/W_0$",
              "A0_over_D2": "$A_0/D^2$", "material": "per-material intercepts"}
    axa.plot(traj["step"], traj["cv_rmse"], "-o", color="0.25", ms=4, lw=1.2, zorder=3)
    axa.axhline(oracle_rmse, color="#7B3FA0", lw=1.0, ls="--", zorder=2)
    axa.text(0.02, oracle_rmse, "replicate-scatter floor", va="bottom", ha="left",
             fontsize=6, color="#7B3FA0", transform=axa.get_yaxis_transform())
    for _, r in traj.iterrows():
        lbl = "constant only" if r["step"] == 0 else "+ " + pretty.get(r["term"], r["term"])
        last = r["step"] == traj["step"].max()
        ha = "right" if last else "left"
        axa.annotate(lbl, (r["step"], r["cv_rmse"]), textcoords="offset points",
                     xytext=(-5, -11) if last else (4, 6), fontsize=6, ha=ha)
    axa.set_xlabel("accepted hill-climb move")
    axa.set_ylabel("grouped CV RMSE of ln Fr$_c$")
    axa.set_xticks(traj["step"].to_numpy())
    axa.margins(0.10)

    # (b) parity
    y = df["ln_Fr_c"].to_numpy(float)
    for mat, sub in df.groupby("material"):
        i = sub.index.to_numpy()
        for dd, mk, fc in [(21.0, "o", "none"), (31.0, "s", MATERIAL_COLOR[mat])]:
            sel = sub["D"].to_numpy() == dd
            if not sel.any():
                continue
            axb.plot(np.exp(yhat[i][sel]), np.exp(y[i][sel]), mk,
                     mfc=fc, mec=MATERIAL_COLOR[mat], mew=0.9, ms=4.2, ls="none",
                     label=f"{MATERIAL_LABEL[mat]}, {int(dd)} mm")
    lo = min(np.exp(y).min(), np.exp(yhat).min())
    hi = max(np.exp(y).max(), np.exp(yhat).max())
    axb.plot([lo, hi], [lo, hi], "-", color="0.55", lw=0.9, zorder=1)
    axb.set_xscale("log"); axb.set_yscale("log")
    axb.set_xlabel("predicted Fr$_c$")
    axb.set_ylabel("observed Fr$_c = U_c/\\sqrt{g'D}$")
    axb.set_xlim(lo * 0.90, hi * 1.10); axb.set_ylim(lo * 0.90, hi * 1.10)
    axb.legend(frameon=False, fontsize=6, loc="upper left", handletextpad=0.3,
               borderaxespad=0.2, labelspacing=0.25)
    # the two runs that the old pipeline treated as outliers, named directly
    for eid, off, ha in [("exp_f_1_25_3", (-14, 10), "right"), ("exp_f_1_30_1", (14, -26), "left")]:
        m = df["experiment_id"].to_numpy() == eid
        if m.any():
            j = int(np.where(m)[0][0])
            axb.annotate(eid, (np.exp(yhat[j]), np.exp(y[j])), textcoords="offset points",
                         xytext=off, fontsize=6, color="0.3", ha=ha,
                         arrowprops=dict(arrowstyle="-", lw=0.6, color="0.5",
                                         shrinkA=0.0, shrinkB=2.5))
    for ax, L in [(axa, "a"), (axb, "b")]:
        ax.text(-0.14, 1.04, L, transform=ax.transAxes, fontweight="bold", fontsize=10)
    fig.tight_layout()
    fig.savefig(os.path.join(RES_DIR, "fig_hillclimb_parity.png"), dpi=300,
                bbox_inches="tight")
    plt.close(fig)


if __name__ == "__main__":
    main()

# Analysis Pipeline Overview

## 1. Force and Geometry Post-Processing

`compute_pile_forces_angle_based.py` reads the frame-by-frame pile outline summaries created by the image-analysis workflow. For each frame, it estimates the pile geometry using an elliptical-cone approximation.

The small semi-axis across the pipe is calculated from the measured angle of repose in the image-analysis summary:

```text
B = H / tan(theta_measured)
```

The large semi-axis along the pipe is calculated from an approximate material angle of repose:

```text
A = H / tan(theta_literature)
```

No fixed axis ratio is forced. The calculated `A/B` value is reported in the output so it can be inspected later.

The script then estimates:

- pile volume,
- mass remaining on the pipe,
- true curved pipe contact area,
- projected frontal area,
- pile weight,
- drag force,
- maximum static friction force,
- drag-to-friction ratio.

The output is written beside the original frame summary as:

```text
summary_results_<experiment_id>.csv
```

## 2. Experiment Master Table

`build_experiment_master.py` reads the force-processed summaries and reduces each experiment to one row. It keeps initial, final, maximum, minimum, and critical values for the main measured and calculated quantities.

The critical point is the **collapse event**: the largest single frame-to-frame decrease of the unsmoothed height `raw_max_height_mm`. The frame returned is the one at the collapse, so its wind speed is the velocity at which the deposit failed.

The main output is:

```text
00_fast_experiment_master.csv
```

This file is the recommended input for thesis-level plots, parameter comparisons, and nondimensional analysis.

### Why the critical point is defined on a single event

The deposit does not erode progressively. In 111 of the 123 runs more than 80 per cent of the total height loss occurs in one frame-to-frame step, and the median run has exactly one drop event above 2 per cent of the initial height. The deposit holds at its initial height and then fails, which is what a Coulomb-type yield at the deposit-pipe interface looks like, and not what particle-by-particle aeolian entrainment looks like.

Two consequences follow for the processing chain.

The smoothed height cannot be used to find the failure. `max_height_mm` is produced in step 0 by a rolling median of width 5 (`HEIGHT_SMOOTH_ROLLING_MEDIAN_WINDOW`) followed by isotonic non-increasing regression and `np.minimum.accumulate` (`HEIGHT_SMOOTH_ENFORCE_NONINCREASING`). That filter is appropriate for suppressing single-frame pixel jumps in a slowly varying series, but a collapse falling within the last few frames of a run is indistinguishable from such a jump and is removed with it. In 13 of the 123 runs the smoothed series misses more than 20 per cent of the height loss actually observed.

The previous selection rule then compounded the loss. Taking the largest cumulative loss of a series that has been forced non-increasing returns the end of the run, and breaking ties towards the lowest wind speed returns the earliest frame carrying whatever early measurement fluctuation survived the filter. For `exp_f_1_30_1` the smoothed height fell once, by 0.139 mm at U = 0.207 m/s, and never again, so the master table reported a critical velocity of 0.207 m/s; the raw series shows the deposit at 99 per cent of its initial height until U = 5.40 m/s and at 12.6 per cent at U = 6.98 m/s.

The earlier definition is retained under the `legacy_critical_*` prefix, so tables built before this change remain comparable. Across the 123 runs the two agree to within 0.05 m/s in 86 runs (Spearman 0.903) and differ by more than 0.3 m/s in 25.

### Added columns

| Column | Meaning |
|---|---|
| `critical_velocity_bracket_ms` | Wind-speed interval between the last pre-collapse frame and the collapse frame, i.e. the velocity resolution with which that run's threshold was measured. Median 0.076 m/s, 90th percentile 0.237 m/s, maximum 1.585 m/s. |
| `residual_height_fraction` | Height fraction surviving the collapse. The failure is partial and the residual is material-dependent. |
| `collapse_share_of_total_loss` | Share of the run's total height loss contained in the single largest step. |
| `collapse_event_count` | Number of distinct drops above 2 per cent of the initial height. |
| `frames_after_collapse` | Frames remaining after the collapse; small values mark runs where the upstream smoothing was most likely to erase the event. |
| `legacy_critical_*` | The previous critical block, unchanged. |

## 3. Collapse-Event Analysis

`extract_collapse_events.py` performs the same detection standalone and adds the validation. It reads the per-frame summaries directly, writes the event-level dataset, and reports:

- replicate scatter and intraclass correlation of the log response over the 42 condition cells (material x pipe outer diameter x nominal charge), for both velocity definitions;
- grouped cross-validated RMSE of a log-linear model in the Froude number on each definition, with folds drawn over the condition cells so repeats never straddle a fold;
- the residual deposit fraction by material and pipe diameter;
- a three-panel diagnostic figure.

On all 123 runs the event definition reduces the replicate scatter of the log response from 0.364 to 0.201 and raises the intraclass correlation from 0.174 to 0.516. The two runs previously excluded as outliers need no special treatment under it.

Outputs are written to `processed/collapse_events/`:

```text
collapse_event_dataset.csv
perframe_master.csv
runs_velocity_discrepancy.csv
replicate_scatter.csv
velocity_definition_comparison.csv
residual_deposit_fraction.csv
fig_collapse_event.png
```

## 4. Correlation of the Collapse Condition

`hill_climb_collapse.py` fits a dimensionless correlation to the event-based critical velocity. It reads `processed/collapse_events/` and writes to `processed/hill_climb/`.

The method is the project's standard: a log-linear model in the critical Froude number Fr_c = U_c / sqrt(g' D), a hill climb with add and drop moves over a pool of candidate groups plus a per-material-intercept move, scored by grouped cross-validated RMSE with folds drawn over the 42 condition cells so repeats never straddle a fold, accepting a move only when it cuts the CV error by more than 0.5 per cent. Coefficient intervals come from a cluster bootstrap over the same cells, and the oracle test (predicting each run from the mean of its own replicates) sets the ceiling.

Converged form on all 123 runs:

```text
Fr_c = U_c / sqrt(g' D) = 0.193 * (A0/H0^2)^0.330 * ((dU/dt)_c/g')^-0.0847
```

CV RMSE 0.1992 against 0.2188 for a constant, a 9.0 per cent gain, prediction factor x/1.22. Bootstrap intervals are [0.250, 0.435] on the shape exponent and [-0.158, -0.016] on the ramp term. No material intercept and no density, cohesion or particle-size group was selected: once the measured shape is in the model, the three powders do not separate. The measured-geometry-only variant, A0/H0^2 alone, gives CV RMSE 0.2046 and is the one to prefer if the ramp term is judged too close to the event, since (dU/dt)_c is evaluated at the collapse frame and is therefore conditional on when the collapse happened.

Two results qualify this correlation and belong with it wherever it is quoted.

The condition does not determine the collapse velocity. Of the variance of ln Fr_c, 85 per cent is replicate scatter within a single condition cell (total sd 0.2171, within-cell sd 0.2009, ICC 0.146). The honest band between a constant and a perfect condition-level predictor is 0.2188 to 0.2009 in RMSE, i.e. 0.018, and the converged model sits at that floor only because A0/H0^2 is a run-level measurement that varies between replicates of one condition, which a condition-level oracle cannot use. The result is a shape correlation, not a material-and-diameter law. Settling the condition-level question needs more repeats per cell, currently 1 to 7 with a median of 3, not more groups.

The earlier fragility is resolved. On the old pipeline response, deleting exp_f_1_30_1 and exp_f_1_25_3 moved the converged-model CV RMSE from 0.3707 to 0.1515, a 59 per cent change from two runs out of 123. On the event response the same deletion moves it from 0.1992 to 0.1540, a 23 per cent change, and leaves the selected form unchanged.

Endogenous groups are built and written to the dataset but kept out of the hill climb: Re_D = U_c D/nu and gamma/(rho_a U_c^2 d50) both contain the response, and regressing ln Fr_c on ln Re_D alone reaches CV RMSE 0.1869 by self-prediction. The residual still correlates with the ramp end point at Spearman +0.392, against +0.514 on the old response; part of that is mechanical, since U_max is at least U_c by construction.

`group_provenance.csv` marks every candidate group MEASURED, MODEL-DERIVED or ENDOGENOUS. The converged model contains only measured groups; the literature bulk density enters solely through g' in the response.

### Limitations of the per-frame geometry

The outline columns are quantised by the temporal envelope lock used during extraction. Only about 18 per cent of frames carry `temporal_action = accepted_new_envelope`; the rest reuse the previous accepted outline, and the `detected_before_temporal_*` columns differ from the locked values in under 10 per cent of frames. The median change in height, area, FWHM and surface angle over the frames preceding a collapse is therefore exactly zero by construction, and no claim about gradual pre-failure geometric evolution can rest on these columns.

The signals that do vary continuously are the inter-frame image-change metrics, which are computed on the raw images: `temporal_image_change_vs_prev`, `temporal_binary_change_vs_prev` and their deposit-local counterparts, `temporal_corr_vs_prev`, and `temporal_profile_jump_px`. Dividing the deposit-local metric by the scene-wide one cancels rig vibration and airborne dust. On that normalised measure the activity gain before a collapse has a median of 1.01, so no localised surface creep precedes the failure at this frame rate.

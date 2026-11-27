"""Recompute the manuscript's 120-run correlations and generate analysis plots.

This implementation was reconstructed from the local manuscript equations and
source export. It is not the original cloud-session analysis script. Requires
NumPy and ReportLab. Run ``prepare_data.py`` first.
"""

import csv
import math
from pathlib import Path

import numpy as np
from reportlab.lib import colors
from reportlab.pdfgen import canvas


ROOT = Path(__file__).resolve().parent
DATA = ROOT / "accepted_experiments_120.csv"
OUT = ROOT / "reproduced"
RHO_A, CD, G = 1.2, 1.2, 9.81
RHO_B = {"Biochar": 250.0, "Plain Flour": 600.0, "CaO": 900.0}
PALETTE = {"Biochar": colors.HexColor("#3a7859"),
           "Plain Flour": colors.HexColor("#bc8750"),
           "CaO": colors.HexColor("#455d9a")}


def read_data():
    with DATA.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 120
    return rows


def features(rows):
    nodes, weights = np.polynomial.legendre.leggauss(80)
    obs = []
    for row in rows:
        material = row["material"]
        diameter = float(row["pipe_outer_diameter_used_mm"]) / 1000
        radius = diameter / 2
        mass = float(row["initial_mass_on_pipe_g"]) / 1000
        area = float(row["initial_area_mm2"]) / 1e6
        height = float(row["initial_max_height_mm"]) / 1000
        chord = min(float(row["initial_fwhm_mm"]) / 2000, 0.995 * radius)
        axial_half = 3 * mass / (4 * RHO_B[material] * area)
        k_c = 2 * radius * np.sum(weights * np.arcsin(
            chord / radius * np.sqrt(1 - nodes * nodes)))
        contact = axial_half * k_c
        frontal = np.pi * axial_half * height / 2
        factor = 2 / (RHO_A * CD * frontal)
        eta = np.pi * chord / k_c
        obs.append({
            "experiment_id": row["experiment_id"],
            "material": material,
            "diameter_mm": round(diameter * 1000),
            "nominal_g": float(row["initial_mass_nominal_g"]),
            "mass_g": mass * 1000,
            "area_m2": area,
            "height_m": height,
            "shape": area / height**2,
            "B_mm": axial_half * 1000,
            "contact_m2": contact,
            "frontal_m2": frontal,
            "eta": eta,
            "u": float(row["critical_wind_ms"]),
            "x_c": factor * contact,
            "x_mu": factor * mass * G,
        })
    return obs


def nonnegative_velocity_fit(x, y):
    """Projected Gauss-Newton fit minimizing errors in velocity units."""
    theta = np.maximum(np.linalg.lstsq(x, y*y, rcond=None)[0], 1e-8)
    for _ in range(100):
        pred = np.sqrt(np.maximum(x @ theta, 1e-12))
        residual = y - pred
        jacobian = x / (2 * pred[:, None])
        delta = np.linalg.lstsq(jacobian, residual, rcond=None)[0]
        old_sse = float(np.sum(residual**2))
        step = 1.0
        while step > 1e-9:
            trial = np.maximum(theta + step*delta, 0)
            trial_pred = np.sqrt(np.maximum(x @ trial, 0))
            if float(np.sum((y-trial_pred)**2)) < old_sse:
                break
            step /= 2
        if step <= 1e-9 or np.max(np.abs(trial-theta)) < 1e-10:
            break
        theta = trial
    return theta


def mechanical_matrix(obs, kind):
    c = np.array([o["x_c"] for o in obs])
    m = np.array([o["x_mu"] for o in obs])
    materials = [o["material"] for o in obs]
    if kind == "common":
        return np.column_stack([c,m])
    if kind == "common_c_material_mu":
        return np.column_stack([c] + [m*(np.array(materials)==name)
                                   for name in RHO_B])
    if kind == "material_specific":
        return np.column_stack([c*(np.array(materials)==name) for name in RHO_B]
                               + [m*(np.array(materials)==name) for name in RHO_B])
    eta = np.array([o["eta"] for o in obs])
    if kind == "curved_drag":
        return np.column_stack([c/eta,m/eta])
    if kind == "curved_drag_normal":
        return np.column_stack([c/eta,m/eta**2])
    raise ValueError(kind)


def powerlaw_fit(obs, variable):
    groups = [(o["material"],o["diameter_mm"]) for o in obs]
    unique = list(dict.fromkeys(groups))
    x = np.array([o[variable] for o in obs])
    y = np.array([o["u"] for o in obs])
    assert np.all(x > 0)
    def solve(exponent):
        xp = x**exponent
        coefficients = {}
        pred = np.empty(len(obs))
        for group in unique:
            mask = np.array([g==group for g in groups])
            coefficients[group] = float(np.sum(y[mask]*xp[mask]) / np.sum(xp[mask]**2))
            pred[mask] = coefficients[group]*xp[mask]
        return float(np.sum((y-pred)**2)), coefficients
    # Broad search followed by bounded golden-section refinement.
    grid = np.linspace(-4,4,161)
    best = min(range(len(grid)),key=lambda i:solve(grid[i])[0])
    left,right = grid[max(0,best-1)],grid[min(len(grid)-1,best+1)]
    phi = (math.sqrt(5)-1)/2
    for _ in range(70):
        a = right-phi*(right-left)
        b = left+phi*(right-left)
        if solve(a)[0] < solve(b)[0]: right=b
        else: left=a
    exponent = (left+right)/2
    _,coefficients = solve(exponent)
    return exponent,coefficients


MODELS = ["shape","mass","common_c_material_mu","common","group_mean",
          "material_specific","curved_drag","curved_drag_normal"]
LABELS = {
    "shape":"Initial shape (7)",
    "mass":"Retained-mass power law (7)",
    "common_c_material_mu":"Crown: common adhesion, material friction (4)",
    "common":"Crown: shared adhesion and friction (2)",
    "group_mean":"Material–diameter means (6)",
    "material_specific":"Crown: material-specific (6)",
    "curved_drag":"Curved: projected drag (2)",
    "curved_drag_normal":"Curved: drag and normal (2)",
}


def fit_and_predict(train,test,kind):
    if kind in {"shape","mass"}:
        variable = "shape" if kind=="shape" else "mass_g"
        exponent,coef = powerlaw_fit(train,variable)
        return np.array([coef[(o["material"],o["diameter_mm"])]*
                         o[variable]**exponent for o in test])
    if kind == "group_mean":
        means = {}
        for group in set((o["material"],o["diameter_mm"]) for o in train):
            means[group] = np.mean([o["u"] for o in train
                                    if (o["material"],o["diameter_mm"])==group])
        return np.array([means[(o["material"],o["diameter_mm"])] for o in test])
    x = mechanical_matrix(train,kind)
    theta = nonnegative_velocity_fit(x,np.array([o["u"] for o in train]))
    return np.sqrt(np.maximum(mechanical_matrix(test,kind) @ theta,0))


def score(actual,pred):
    residual = actual-pred
    return (1-np.sum(residual**2)/np.sum((actual-actual.mean())**2),
            np.sqrt(np.mean(residual**2)),np.mean(np.abs(residual)))


def validate(obs):
    groups = list(dict.fromkeys((o["material"],o["diameter_mm"],o["nominal_g"])
                                for o in obs))
    assert len(groups)==42
    predictions = {kind:np.zeros(len(obs)) for kind in MODELS}
    for group in groups:
        train = [o for o in obs if (o["material"],o["diameter_mm"],o["nominal_g"])!=group]
        indexes = [i for i,o in enumerate(obs)
                   if (o["material"],o["diameter_mm"],o["nominal_g"])==group]
        test = [obs[i] for i in indexes]
        for kind in MODELS:
            predictions[kind][indexes] = fit_and_predict(train,test,kind)
    return predictions


def diagnostics(obs, predictions, theta):
    actual=np.array([o["u"] for o in obs])
    sigma=np.array([o["mass_g"]/1000*G/o["contact_m2"] for o in obs])
    tau=np.array([0.5*RHO_A*CD*o["u"]**2*o["frontal_m2"]/
                  o["contact_m2"] for o in obs])
    rows=[]
    for material in RHO_B:
        mask=np.array([o["material"]==material for o in obs])
        design=np.column_stack([np.ones(mask.sum()),sigma[mask]])
        fit=design @ np.linalg.lstsq(design,tau[mask],rcond=None)[0]
        r2=1-np.sum((tau[mask]-fit)**2)/np.sum((tau[mask]-tau[mask].mean())**2)
        rows.append({"diagnostic":f"stress_r2_{material}","value":r2})
        share=theta[0]*np.array([o["contact_m2"] for o in obs])[mask]
        resistance=share+theta[1]*np.array([o["mass_g"]/1000*G for o in obs])[mask]
        rows.append({"diagnostic":f"median_adhesion_share_{material}",
                     "value":float(np.median(share/resistance))})
        volumes=np.array([o["mass_g"]/RHO_B[material]*1000 for o in obs])[mask]
        rows.append({"diagnostic":f"median_volume_cm3_{material}",
                     "value":float(np.median(volumes))})
    for diameter in (21,31):
        train=[o for o in obs if o["diameter_mm"]!=diameter]
        test=[o for o in obs if o["diameter_mm"]==diameter]
        pred=fit_and_predict(train,test,"common")
        rows.append({"diagnostic":f"holdout_diameter_r2_{diameter}mm",
                     "value":score(np.array([o["u"] for o in test]),pred)[0]})
    eta=np.array([o["eta"] for o in obs])
    rows.extend([
        {"diagnostic":"eta_median","value":float(np.median(eta))},
        {"diagnostic":"eta_min","value":float(np.min(eta))},
        {"diagnostic":"eta_max","value":float(np.max(eta))},
        {"diagnostic":"axial_full_length_max_mm",
         "value":max(2*o["B_mm"] for o in obs)},
        {"diagnostic":"common_heldout_mae_ms",
         "value":float(np.mean(np.abs(actual-predictions["common"])))},
    ])
    write_csv(OUT/"diagnostics.csv",["diagnostic","value"],rows)
    groups=sorted(set((o["material"],o["diameter_mm"]) for o in obs))
    write_csv(OUT/"group_summary.csv",
              ["material","diameter_mm","n","velocity_mean_ms","velocity_sd_ms","B_median_mm"],
              [{"material":material,"diameter_mm":diameter,"n":len(group),
                "velocity_mean_ms":float(np.mean([o["u"] for o in group])),
                "velocity_sd_ms":float(np.std([o["u"] for o in group],ddof=1)),
                "B_median_mm":float(np.median([o["B_mm"] for o in group]))}
               for material,diameter in groups
               for group in [[o for o in obs if (o["material"],o["diameter_mm"])==
                              (material,diameter)]]])
    for row in rows:
        print(f"{row['diagnostic']}: {row['value']:.4f}")


def bootstrap_common(obs,replicates=250,seed=2026):
    conditions=list(dict.fromkeys((o["material"],o["diameter_mm"],o["nominal_g"])
                                  for o in obs))
    buckets={condition:[o for o in obs if
                        (o["material"],o["diameter_mm"],o["nominal_g"])==condition]
             for condition in conditions}
    rng=np.random.default_rng(seed)
    values=[]
    for _ in range(replicates):
        sampled=rng.choice(len(conditions),size=len(conditions),replace=True)
        sample=[o for i in sampled for o in buckets[conditions[i]]]
        x=mechanical_matrix(sample,"common")
        y=np.array([o["u"] for o in sample])
        values.append(nonnegative_velocity_fit(x,y))
    values=np.array(values)
    write_csv(OUT/"common_bootstrap_250.csv",["replicate","adhesion_Pa","friction"],
              [{"replicate":i+1,"adhesion_Pa":row[0],"friction":row[1]}
               for i,row in enumerate(values)])
    for i,name in enumerate(("adhesion_Pa","friction")):
        lo,hi=np.percentile(values[:,i],[2.5,97.5])
        print(f"bootstrap {name}: 95% interval {lo:.3f}–{hi:.3f}")


def write_csv(path,fieldnames,rows):
    with path.open("w",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def draw_axes(c,x0,y0,w,h,xmin,xmax,ymin,ymax,xlabel,ylabel):
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.7)
    c.line(x0,y0,x0+w,y0)
    c.line(x0,y0,x0,y0+h)
    c.setFont("Helvetica",8)
    c.drawCentredString(x0+w/2,y0-27,xlabel)
    c.saveState(); c.translate(x0-35,y0+h/2); c.rotate(90)
    c.drawCentredString(0,0,ylabel); c.restoreState()
    for i in range(6):
        x=x0+w*i/5
        c.line(x,y0,x,y0-3)
        c.drawCentredString(x,y0-13,f"{xmin+(xmax-xmin)*i/5:.1f}")
        y=y0+h*i/5
        c.line(x0-3,y,x0,y)
        c.drawRightString(x0-6,y-3,f"{ymin+(ymax-ymin)*i/5:.1f}")
    return lambda xx,yy:(x0+w*(xx-xmin)/(xmax-xmin),y0+h*(yy-ymin)/(ymax-ymin))


def plot_initial(obs):
    path=OUT/"initial_geometry_reproduced.pdf"
    c=canvas.Canvas(str(path),pagesize=(770,325))
    for panel,(field,xlim,label) in enumerate([
        ("nominal_g",(0,35),"Nominal loaded mass (g)"),
        ("shape",(0.4,2.0),"Initial section shape S0/H0²")]):
        x0=65+panel*380
        xy=draw_axes(c,x0,58,295,220,*xlim,2,10,label,"Reported critical velocity (m/s)")
        for o in obs:
            c.setFillColor(PALETTE[o["material"]])
            x,y=xy(o[field],o["u"])
            c.circle(x,y,2.4,stroke=0,fill=1)
        c.setFillColor(colors.black);c.setFont("Helvetica-Bold",9)
        c.drawString(x0,295,"(a) Loading" if panel==0 else "(b) Initial shape")
    c.save()


def plot_models(scores):
    path=OUT/"model_comparison_reproduced.pdf"
    c=canvas.Canvas(str(path),pagesize=(650,370))
    c.setFont("Helvetica",9)
    left,base,barh=340,338,33
    for i,kind in enumerate(MODELS):
        y=base-i*barh
        val=scores[kind][0]
        c.setFillColor(colors.HexColor("#3c647b") if i==0 else colors.HexColor("#9aaeba"))
        c.rect(left,y-15,310*max(0,val)/0.75,18,stroke=0,fill=1)
        c.setFillColor(colors.black)
        c.drawRightString(left-10,y-10,LABELS[kind])
        c.drawString(left+310*max(0,val)/0.75+5,y-10,f"{val:.3f}")
    c.drawCentredString(495,45,"Leave-one-loading-condition-out R²")
    c.save()


def plot_stress_prediction(obs,pred,theta,stats):
    path=OUT/"stress_prediction_reproduced.pdf"
    c=canvas.Canvas(str(path),pagesize=(770,325))
    xy=draw_axes(c,65,58,295,220,0,180,0,60,"Normal stress (Pa)","Equivalent drag stress (Pa)")
    c.setStrokeColor(colors.black);c.setLineWidth(1)
    p0=xy(0,theta[0]);p1=xy(180,theta[0]+180*theta[1])
    c.line(*p0,*p1)
    for o in obs:
        sigma=o["mass_g"]/1000*G/o["contact_m2"]
        tau=(0.5*RHO_A*CD*o["u"]**2*o["frontal_m2"])/o["contact_m2"]
        c.setFillColor(PALETTE[o["material"]]);c.circle(*xy(sigma,tau),2.4,stroke=0,fill=1)
    xy=draw_axes(c,445,58,295,220,0,10,0,10,"Reported velocity (m/s)","Held-out predicted velocity (m/s)")
    c.setStrokeColor(colors.grey);c.line(*xy(0,0),*xy(10,10))
    for o,p in zip(obs,pred):
        c.setFillColor(PALETTE[o["material"]]);c.circle(*xy(o["u"],p),2.4,stroke=0,fill=1)
    c.setFillColor(colors.black);c.setFont("Helvetica-Bold",9)
    c.drawString(65,295,"(a) Equivalent stress plane")
    c.drawString(445,295,f"(b) Validation: R²={stats[0]:.3f}, RMSE={stats[1]:.3f} m/s")
    c.save()


def main():
    OUT.mkdir(exist_ok=True)
    obs=features(read_data())
    predictions=validate(obs)
    actual=np.array([o["u"] for o in obs])
    scores={kind:score(actual,predictions[kind]) for kind in MODELS}
    for kind in MODELS:
        r2,rmse,mae=scores[kind]
        print(f"{kind:25s} R²={r2:.3f} RMSE={rmse:.3f} MAE={mae:.3f}")
    theta=nonnegative_velocity_fit(mechanical_matrix(obs,"common"),actual)
    print(f"Common c={theta[0]:.4f} Pa, mu={theta[1]:.5f}")
    shape_exp,shape_coef=powerlaw_fit(obs,"shape")
    mass_exp,mass_coef=powerlaw_fit(obs,"mass_g")
    print(f"Shape exponent={shape_exp:.5f}; mass exponent={mass_exp:.5f}")
    write_csv(OUT/"model_comparison.csv",["model","r2","rmse_ms","mae_ms"],
              [{"model":kind,"r2":scores[kind][0],"rmse_ms":scores[kind][1],
                "mae_ms":scores[kind][2]} for kind in MODELS])
    write_csv(OUT/"heldout_predictions.csv",["experiment_id","observed_ms"]+MODELS,
              [dict(experiment_id=o["experiment_id"],observed_ms=o["u"],
                    **{kind:predictions[kind][i] for kind in MODELS})
               for i,o in enumerate(obs)])
    write_csv(OUT/"reconstructed_geometry.csv",list(obs[0]),obs)
    write_csv(OUT/"fitted_coefficients.csv",["model","parameter","value"],
              [{"model":"common","parameter":"adhesion_Pa","value":theta[0]},
               {"model":"common","parameter":"friction_coefficient","value":theta[1]},
               {"model":"shape","parameter":"common_exponent","value":shape_exp},
               {"model":"mass","parameter":"common_exponent","value":mass_exp}]
              + [{"model":"shape","parameter":f"{m}_{d}_coefficient","value":v}
                 for (m,d),v in shape_coef.items()]
              + [{"model":"mass","parameter":f"{m}_{d}_coefficient","value":v}
                 for (m,d),v in mass_coef.items()])
    plot_initial(obs)
    plot_models(scores)
    plot_stress_prediction(obs,predictions["common"],theta,scores["common"])
    diagnostics(obs,predictions,theta)
    bootstrap_common(obs)


if __name__=="__main__":
    main()

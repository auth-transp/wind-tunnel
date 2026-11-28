import pandas as pd,numpy as np,itertools,warnings
warnings.filterwarnings('ignore')
from scipy.optimize import least_squares
G=pd.read_csv('dimensionless_groups.csv'); P=pd.read_csv('runs_with_properties.csv')
d=G.merge(P[['experiment_id','M_weighed_g','A_front_mm2','A_contact_mm2','raw_max_height_mm','area_mm2','rho_b','d50','angle_mean_deg']],on='experiment_id')
d=d[d.U_c.notna()].reset_index(drop=True)
d['cond']=d.material+'_'+d.D.astype(int).astype(str)+'_'+d.mass_nominal_g.astype(int).astype(str)
y=np.log(d.U_c.values); g=9.81; rho_a=1.16
conds=d.cond.values; uc=np.unique(conds)
# noise ceiling on ln U
rep=d[d.groupby('cond').U_c.transform('size')>=2]; l=np.log(rep.U_c); gm=l.groupby(rep.cond)
s_w=np.sqrt(((l-gm.transform('mean'))**2).sum()/(gm.size()-1).sum())
ceil=1-s_w**2/np.var(y,ddof=1)
print(f'N={len(d)}, sd lnU={np.std(y,ddof=1):.3f}, repeat sd={s_w:.3f}, ceiling R2~{ceil:.3f}')
mats=['biochar','cao','flour']
def X_from(cols,matdum):
    X=[np.ones(len(d))]
    if matdum: X+= [(d.material==m).astype(float).values for m in mats[1:]]
    for c in cols: X.append(np.log(d[c].values))
    return np.column_stack(X)
def cv_linear(target_fn,cols,matdum):
    # target_fn: ln(group) = X b ; ln U = (ln group - offset)/expo  → we fit ln U directly via ln group regression
    X=X_from(cols,matdum); pred=np.empty(len(d))
    for c in uc:
        te=conds==c; b=np.linalg.lstsq(X[~te],target_fn['t'][~te],rcond=None)[0]
        pred[te]=target_fn['inv'](X[te]@b,te)
    bfull=np.linalg.lstsq(X,target_fn['t'],rcond=None)[0]
    return pred,bfull
def score(pred):
    r=y-pred; R2=1-np.sum(r**2)/np.sum((y-y.mean())**2)
    U=d.U_c.values; Up=np.exp(pred)
    return dict(R2_lnU=round(R2,3),RMSE_ms=round(np.sqrt(np.mean((U-Up)**2)),3),within20=round(np.mean(np.abs(Up/U-1)<=0.2),3),sd_res=round(np.std(r,ddof=1),3))
res=[]
# Response forms: ln U = ln(Group) + ln(scale). define scale per run
scales={'Fr_D':np.sqrt(g*d.D*1e-3),'Fr_D_dens':d.U_c/d.Fr_D_dens,'Fr_H_dens':d.U_c/d.Fr_H_dens,
        'S_pile':np.sqrt(d.U_c**2/d.S_pile),'S_section':np.sqrt(d.U_c**2/d.S_section)}
expo={'Fr_D':1,'Fr_D_dens':1,'Fr_H_dens':1,'S_pile':2,'S_section':2}
geo=['H_D','L_D','A_D2','A_H2','L_W','Af_Ac','M_star','tan_theta','d_D']
for resp in scales:
    sc=np.log(scales[resp].values); e=expo[resp]
    t=np.log(d[resp].values)
    tf={'t':t,'inv':lambda z,te,sc=sc,e=e: z/e+sc[te]}
    for matdum in [False,True]:
        for k in [0,1,2]:
            for cols in itertools.combinations(geo,k):
                pred,b=cv_linear(tf,list(cols),matdum)
                s=score(pred); s.update(resp=resp,material=matdum,groups='+'.join(cols) or '-',k=k+(2 if matdum else 0),coef=np.round(b,3).tolist())
                res.append(s)
R=pd.DataFrame(res).sort_values('R2_lnU',ascending=False)
R.to_csv('correlation_search.csv',index=False)
print(R.head(25).to_string(index=False))
print('\nBest per response (k<=3):'); print(R[R.k<=3].groupby('resp').head(1).to_string(index=False))
print('\nBaselines:'); print(R[R.groups=='-'].to_string(index=False))

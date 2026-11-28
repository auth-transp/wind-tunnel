import pandas as pd,numpy as np,warnings
warnings.filterwarnings('ignore')
exec(open('correlations.py').read().split("res=[]")[0])
R=pd.read_csv('correlation_search.csv')
print('Best universal (no material term):'); print(R[~R.material].head(8).to_string(index=False))
# Coulomb balance: rho_a U^2/2 = a*(M g/A_f) + c*(A_c/A_f)   (a=mu_w/C_D, c=c_w/C_D)
Mg=d.M_weighed_g.values*1e-3*9.81; Af=d.A_front_mm2.values*1e-6; Ac=d.A_contact_mm2.values*1e-6
q=rho_a*d.U_c.values**2/2
def fitpred(tr,te,mode):
    if mode=='friction':   X=np.c_[Mg/Af]
    elif mode=='fric+coh': X=np.c_[Mg/Af,Ac/Af]
    elif mode=='fric_mat':
        X=np.column_stack([(d.material==m).values*Mg/Af for m in mats])
    elif mode=='fric_mat+coh':
        X=np.column_stack([(d.material==m).values*Mg/Af for m in mats]+[Ac/Af])
    # fit in log space: minimise ln q - ln(Xb)
    f=lambda b: np.log(np.maximum(X[tr]@b,1e-9))-np.log(q[tr])
    b=least_squares(f,np.full(X.shape[1],0.3),bounds=(0,np.inf)).x
    return 0.5*(np.log(np.maximum(X[te]@b,1e-9))-np.log(rho_a/2)),b
for mode in ['friction','fric+coh','fric_mat','fric_mat+coh']:
    pred=np.empty(len(d))
    for c in uc:
        te=conds==c; pred[te]=fitpred(~te,te,mode)[0]
    b=fitpred(np.ones(len(d),bool),np.ones(len(d),bool),mode)[1]
    print(mode,score(pred),'coef',np.round(b,3))

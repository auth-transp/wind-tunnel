import pandas as pd,numpy as np,matplotlib,warnings
warnings.filterwarnings('ignore'); matplotlib.use('Agg'); import matplotlib.pyplot as plt
exec(open('correlations.py').read().split("res=[]")[0])
col={'biochar':'#1f77b4','cao':'#7B3FA0','flour':'#ff7f0e'}
def loco(resp,cols,md):
    sc={'Fr_D':np.sqrt(9.81*d.D*1e-3),'S_pile':np.sqrt(d.U_c**2/d.S_pile),'Fr_D_dens':d.U_c/d.Fr_D_dens}[resp].values; e={'Fr_D':1,'S_pile':2,'Fr_D_dens':1}[resp]
    X=X_from(cols,md); t=np.log(d[resp].values); p=np.empty(len(d))
    for c in uc:
        te=conds==c; b=np.linalg.lstsq(X[~te],t[~te],rcond=None)[0]; p[te]=(X[te]@b)/e+np.log(sc[te])
    b=np.linalg.lstsq(X,t,rcond=None)[0]; return np.exp(p),b
fig,ax=plt.subplots(1,3,figsize=(13,4.3))
for a,(resp,cols,md,title) in zip(ax,[('Fr_D',[],True,'Baseline: Fr_D = C_m'),('S_pile',['H_D'],True,'S_c = C_m (H/D)^b'),('Fr_D_dens',['A_H2','d_D'],False,'Universal: Fr* = C (A/H²)^a (d/D)^b')]):
    p,b=loco(resp,cols,md); s=score(np.log(p))
    for m in mats:
        k=(d.material==m).values; a.scatter(d.U_c[k],p[k],s=14,c=col[m],label=m,marker='o')
    a.plot([1,10],[1,10],'k-',lw=.8); a.plot([1,10],[1.2,12],'k:',lw=.6); a.plot([1,10],[0.8,8],'k:',lw=.6)
    a.set_xlim(1.5,10);a.set_ylim(1.5,10);a.set_xlabel('Measured U_c (m/s)');a.set_ylabel('Predicted, leave-one-condition-out (m/s)')
    a.set_title(f"{title}\nR²(lnU)={s['R2_lnU']}, ±20%: {s['within20']*100:.0f}%",fontsize=9); a.grid(alpha=.3)
ax[0].legend(fontsize=8)
plt.tight_layout(); plt.savefig('correlations_parity.png',dpi=150)
for resp,cols,md in [('S_pile',['H_D'],True),('Fr_D',['A_H2'],True),('Fr_D_dens',['A_H2','d_D'],False)]:
    p,b=loco(resp,cols,md); print(resp,cols,md,'exp(b0)=',np.round(np.exp(b[0]),4),'b=',np.round(b,3), 'C_m:',np.round(np.exp(b[0]+np.r_[0,b[1:3]]),4) if md else '')

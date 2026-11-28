import pandas as pd,numpy as np,warnings
warnings.filterwarnings('ignore')
src=open('correlations.py').read().split("res=[]")[0]
exec(src)
def fit_eval(resp,cols,matdum,dd,groups_key):
    yy=np.log(dd.U_c.values)
    sc={'Fr_D':np.sqrt(9.81*dd.D*1e-3),'Fr_D_dens':dd.U_c/dd.Fr_D_dens,'S_pile':np.sqrt(dd.U_c**2/dd.S_pile)}[resp].values
    e={'Fr_D':1,'Fr_D_dens':1,'S_pile':2}[resp]
    X=[np.ones(len(dd))]
    if matdum: X+=[(dd.material==m).astype(float).values for m in mats[1:]]
    X+=[np.log(dd[c].values) for c in cols]; X=np.column_stack(X)
    t=np.log(dd[resp].values); pred=np.empty(len(dd)); keys=dd[groups_key].values
    for k in np.unique(keys):
        te=keys==k; b=np.linalg.lstsq(X[~te],t[~te],rcond=None)[0]; pred[te]=(X[te]@b)/e+np.log(sc[te])
    r=yy-pred; return round(1-np.sum(r**2)/np.sum((yy-yy.mean())**2),3), round(np.mean(np.abs(np.exp(pred)/dd.U_c-1)<=0.2),3)
cands=[('Fr_D',[],True),('S_pile',[],True),('S_pile',['H_D'],True),('Fr_D',['A_H2'],True),
       ('Fr_D_dens',['A_H2','d_D'],False),('S_pile',['A_D2','d_D'],False),('S_pile',[],False),('Fr_D',[],False)]
print('model | LOCO R2,w20 | leave-one-material-out | excl ramp-end (LOCO) | response=U_post (LOCO)')
alt=d.copy()
# U_post variant: rescale groups by (U_post/U_c)^e
for resp,cols,md in cands:
    a=fit_eval(resp,cols,md,d,'cond')
    b=fit_eval(resp,cols,False,d,'material') if not md else ('n/a',)
    e=d[~d.at_ramp_end.astype(bool)]; c=fit_eval(resp,cols,md,e,'cond')
    u=d.copy(); ex={'Fr_D':1,'Fr_D_dens':1,'S_pile':2}[resp]; u[resp]=u[resp]*(u.U_post/u.U_c)**ex; u['U_c']=u.U_post; f=fit_eval(resp,cols,md,u,'cond')
    print(f"{resp}{'+mat' if md else ''} [{'+'.join(cols)}] | {a} | {b} | {c} n={len(e)} | {f}")

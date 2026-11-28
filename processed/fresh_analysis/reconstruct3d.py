import pandas as pd,numpy as np,sys
up='/mnt/user-data/uploads/wind-tunnel/'
pf=pd.read_csv(up+'processed/collapse_events/perframe_master.csv')
f0=pf.sort_values('frame').groupby('experiment_id').first()[['area_mm2','raw_max_height_mm','full_width_mm','fwhm_mm','angle_mean_deg']]
x=pd.read_excel(up+'excels/allexp.xlsx').drop_duplicates('experiment_id')[['experiment_id','initial_mass_g']].rename(columns={'initial_mass_g':'M_weighed_g'})
d=pd.read_csv('dataset_first_event.csv').merge(f0,left_on='experiment_id',right_index=True).merge(x,on='experiment_id')
RHO={'biochar':(315.85,61.81),'cao':(368.42,45.34),'flour':(519.41,25.37)}
A=d.area_mm2.values; H=d.raw_max_height_mm.values; W=d.full_width_mm.values; b=W/2; R=d.D.values/2
r=A/(W*H); n=r/(1-r)                       # superellipse-type profile h=H(1-|x/b|^n)
d['profile_n']=n
d['fwhm_pred_mm']=W*0.5**(1/n)
Vrev=np.pi*b**2*H*n/(n+2)                  # solid of revolution of measured section
s_arc=np.where(b<R,2*R*np.arcsin(np.minimum(b/R,1)),np.pi*R)  # arc width across crown
def recon(rho):
    V=d.M_weighed_g.values/1000/rho*1e9      # mm3
    Lc=(V-Vrev)/A
    ridge=Lc>=0
    a=np.where(ridge,b,b*V/Vrev)            # axial semi-axis of the end region
    Lc=np.where(ridge,Lc,0)
    Ltot=Lc+2*a
    Afront=Lc*H+A*a/b                       # projected on plane normal to the wind
    Aplan=Lc*W+np.pi*a*b
    Acont=Aplan*s_arc/W                      # on the curved pipe surface
    return dict(V_mm3=V,ridge=ridge,Lc_mm=Lc,a_mm=a,L_total_mm=Ltot,L_prism_mm=V/A,A_front_mm2=Afront,A_front_prism_mm2=V/A*H,A_plan_mm2=Aplan,A_contact_mm2=Acont,V_rev_mm3=Vrev)
rho=d.material.map(lambda m:RHO[m][0]).values
for k,v in recon(rho).items(): d[k]=v
# Monte Carlo on bulk density
rng=np.random.default_rng(0); sims=[]
sd=d.material.map(lambda m:RHO[m][1]).values
for i in range(2000):
    rr=np.clip(rng.normal(rho,sd),0.5*rho,None); o=recon(rr); sims.append(np.c_[o['L_total_mm'],o['A_front_mm2'],o['A_contact_mm2'],o['ridge']])
S=np.array(sims)
for j,nm in enumerate(['L_total_mm','A_front_mm2','A_contact_mm2']):
    d[nm+'_p16']=np.percentile(S[:,:,j],16,axis=0); d[nm+'_p84']=np.percentile(S[:,:,j],84,axis=0)
d['P_ridge']=S[:,:,3].mean(0)
d['shape_class']=np.where(d.ridge,'ridge (stadium)','short (ellipse, a<b)')
d.to_csv('reconstruction_3d.csv',index=False)

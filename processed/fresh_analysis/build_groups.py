import pandas as pd,numpy as np
up='/mnt/user-data/uploads/wind-tunnel/'
d=pd.read_csv('reconstruction_3d.csv')
pf=pd.read_csv(up+'processed/collapse_events/perframe_master.csv',usecols=['experiment_id','frame','time_sec','wind_ms'])
# ramp rate at collapse (first-10% event): linear fit of wind vs time over +-60 s before the event
rr={}
for eid,r in pf.groupby('experiment_id'):
    r=r.sort_values('frame')
    row=d[d.experiment_id==eid]
    if row.empty or np.isnan(row.U_first_10.iloc[0]): continue
    i=np.argmin(np.abs(r.wind_ms.values-row.U_first_10.iloc[0]))
    t=r.time_sec.values; w=r.wind_ms.values; m=(t>t[i]-60)&(t<=t[i])
    rr[eid]=np.polyfit(t[m],w[m],1)[0] if m.sum()>=3 else np.nan
d['dUdt']=d.experiment_id.map(rr)
mat={'biochar':dict(d50=35.83e-6,dm=66.94e-6,rho_p=1550,HR=1.436),
     'cao':dict(d50=12.92e-6,dm=22.90e-6,rho_p=3340,HR=1.292),
     'flour':dict(d50=57.04e-6,dm=77.76e-6,rho_p=1470,HR=1.420)}
RHOB={'biochar':315.85,'cao':368.42,'flour':519.41}
for k in ['d50','dm','rho_p','HR']: d[k]=d.material.map(lambda m:mat[m][k])
d['rho_b']=d.material.map(RHOB)
g=9.81; rho_a=1.16; nu=1.6e-5   # air at ~32 C
d['rho_a']=rho_a
mm=1e-3
Dm=d.D*mm; H=d.raw_max_height_mm*mm; W=d.full_width_mm*mm; A=d.area_mm2*mm**2; L=d.L_total_mm*mm
Af=d.A_front_mm2*mm**2; Ac=d.A_contact_mm2*mm**2; M=d.M_weighed_g*1e-3
d['U_c']=d.U_first_10
U=d.U_c
gp=g*(d.rho_b-rho_a)/rho_a
# per-unit-length quantities (ridge section)
d['w_per_len_Npm']=d.rho_b*g*A            # weight per unit length at the measured section
d['p_contact_Pa']=M*g/Ac                   # mean normal (weight) pressure on contact area
# ---- dimensionless groups
G=pd.DataFrame({'experiment_id':d.experiment_id})
G['Fr_D']=U/np.sqrt(g*Dm)
G['Fr_D_dens']=U/np.sqrt(gp*Dm)
G['Fr_H_dens']=U/np.sqrt(gp*H)
G['S_pile']=rho_a*U**2*Af/(M*g)            # aerodynamic load on frontal area / weight
G['S_section']=rho_a*U**2*H/(d.rho_b*g*A)  # same, per unit length at mid-section
G['Re_D']=U*Dm/nu
G['Re_p']=U*d.d50/nu
G['H_D']=H/Dm; G['W_D']=W/Dm; G['L_D']=L/Dm; G['A_D2']=A/Dm**2; G['A_H2']=A/H**2
G['Af_Ac']=Af/Ac; G['M_star']=M/(d.rho_b*Dm**3); G['L_W']=L/W
G['d_D']=d.d50/Dm; G['d_H']=d.d50/H
G['rho_ratio']=d.rho_b/rho_a; G['phi']=d.rho_b/d.rho_p; G['HR']=d.HR
G['tan_theta']=np.tan(np.radians(d.angle_mean_deg))
G['Bo_SL']=3e-4/(d.rho_p*g*d.d50**2)       # particle-scale adhesion / weight (gamma=3e-4 kg/s2, Shao & Lu)
G['Gamma_ramp']=d.dUdt*Dm/U**2              # acceleration number
G['Gamma_g']=d.dUdt/g
G['p_star']=d.p_contact_Pa/(rho_a*g*Dm)     # contact stress scale (endog-free)
d.to_csv('runs_with_properties.csv',index=False)
G.merge(d[['experiment_id','material','D','mass_nominal_g','cond' if 'cond' in d else 'material','U_c','U_post','at_ramp_end']],on='experiment_id').to_csv('dimensionless_groups.csv',index=False)
print(d[['A_front_mm2','A_front_mm2_p16','A_front_mm2_p84','A_contact_mm2','A_contact_mm2_p16','A_contact_mm2_p84','w_per_len_Npm','p_contact_Pa','dUdt']].describe().round(3).T)
print(G.describe().T.round(4))

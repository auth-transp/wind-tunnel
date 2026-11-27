Holistic model fitted on valid rows with critical_wind_ms > 1.0 m/s
Model form:
ln(Uc) = b0 + b_CaO*I(CaO) + b_Flour*I(Plain Flour) + b_half*I(half inch)
         + b_m*ln(initial_mass_on_pipe_g) + b_H*ln(initial_H_over_D)
         + b_W*ln(initial_fwhm_mm / pipe_outer_diameter_used_mm)
         + b_A*((initial_angle_mean_deg - mean_angle)/10)

R2 on Uc scale = 0.588; RMSE = 0.927 m/s

                term  coefficient_log_space
           intercept               3.121111
        material_CaO               0.535185
material_Plain_Flour               0.125533
      pipe_half_inch              -0.734080
    log_mass_on_pipe              -0.543794
        log_H_over_D               1.264935
     log_fwhm_over_D               0.185203
        angle_scaled              -0.307744
 R2_original_U_space               0.587706
        RMSE_m_per_s               0.927237
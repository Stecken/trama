create_clock -name interface -period 50
set_input_delay -clock interface 0 [all_inputs]
set_output_delay -clock interface 0 [all_outputs]
set_max_delay 0.8 -from [get_ports {c0_ext_data[*]}] -to [get_ports {c6_ext_data[*]}]
set_min_delay 1.0 -from [get_ports c0_ext_req] -to [get_ports c6_ext_req]

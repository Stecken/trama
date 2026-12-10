create_clock -name interface -period 50
set_input_delay -clock interface 0 [all_inputs]
set_output_delay -clock interface 0 [all_outputs]

create_clock -name source -period 50 [get_ports clk]
create_clock -name loader -period 50 [get_ports program_write_clock]
# Programs are loaded while reset is asserted. The final write completes
# before reset release and the first active source-clock edge.
set_clock_groups -asynchronous -group [get_clocks source] -group [get_clocks loader]
set_input_delay -clock source -max 4 [get_ports {issue_enable program_length[*] reset_n}]
set_input_delay -clock source -min 1 [get_ports {issue_enable program_length[*] reset_n}]
set_input_delay -clock loader -max 4 [get_ports {program_write_enable program_write_address[*] program_write_data[*]}]
set_input_delay -clock loader -min 1 [get_ports {program_write_enable program_write_address[*] program_write_data[*]}]
set_output_delay -clock source -max 4 [all_outputs]
set_output_delay -clock source -min 1 [all_outputs]

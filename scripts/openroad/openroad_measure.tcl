set orfs /OpenROAD-flow-scripts/flow
set liberty $orfs/platforms/nangate45/lib/NangateOpenCellLibrary_typical.lib
if {[info exists ::env(TRAMA_LIBERTY)]} {
    set liberty $::env(TRAMA_LIBERTY)
}
set results $::env(TRAMA_RESULTS)
set report $::env(TRAMA_REPORT)

read_liberty $liberty
read_db $results/6_final.odb
set sdc $results/6_final.sdc
if {[info exists ::env(TRAMA_SIGNOFF_SDC)]} {
    set sdc $::env(TRAMA_SIGNOFF_SDC)
}
if {[info exists ::env(TRAMA_PERIOD_NS)]} {
    set period $::env(TRAMA_PERIOD_NS)
    if {![string is double -strict $period] || $period <= 0} {
        error "positive TRAMA_PERIOD_NS required"
    }
    set original [open $sdc r]
    set text [read $original]
    close $original
    if {[regsub -all -line {^(create_clock -name source -period )[0-9.]+} $text "\\1$period" text] != 1} {
        error "expected one source clock in the routed constraints"
    }
    set sdc $report/period_${period}.sdc
    set adjusted [open $sdc w]
    puts -nonewline $adjusted $text
    close $adjusted
}
read_sdc $sdc
read_spef $results/6_final.spef
set_propagated_clock [all_clocks]

if {[info exists ::env(TRAMA_PERIOD_NS)]} {
    report_worst_slack -max > $report/period_${period}_setup.txt
    report_worst_slack -min > $report/period_${period}_hold.txt
} elseif {[info exists ::env(TRAMA_ACTIVITY)]} {
    set scope tb_asic_issue/dut
    if {[info exists ::env(TRAMA_ACTIVITY_SCOPE)]} {
        set scope $::env(TRAMA_ACTIVITY_SCOPE)
    }
    read_vcd -scope $scope $::env(TRAMA_ACTIVITY)
    report_activity_annotation > $report/activity_annotation.txt
    report_power -digits 9 > $report/power.txt
} elseif {[info exists ::env(TRAMA_PC_TIMING)]} {
    set pcs [get_ports -quiet {debug_pc[*]}]
    if {[llength $pcs] != 8} { error "expected eight observable programmable PC bits" }
    foreach port $pcs {
        set name [get_full_name $port]
        if {![regexp {^debug_pc\[([0-7])\]$} $name _ bit]} { error "unexpected PC port $name" }
        foreach delay {min max} {
            report_checks -from [all_registers -output_pins] -to $port -path_delay $delay \
                -format json > "$report/pc_${bit}_${delay}.json"
        }
    }
} elseif {[info exists ::env(TRAMA_SDF_ONLY)]} {
    write_sdf $report/routed.sdf
} elseif {[info exists ::env(TRAMA_BUNDLED)]} {
    set data_input [get_ports -quiet {c0_ext_data[*]}]
    set data_output [get_ports -quiet {c6_ext_data[*]}]
    set req_input [get_ports -quiet c0_ext_req]
    set req_output [get_ports -quiet c6_ext_req]
    if {[llength $data_input] != 8 || [llength $data_output] != 16 ||
        [llength $req_input] != 1 || [llength $req_output] != 1} {
        error "bundled-data root ports are missing from the routed design"
    }
    report_checks -path_delay max -from $data_input -to $data_output -format json > $report/data_max.json
    report_checks -path_delay min -from $req_input -to $req_output -format json > $report/request_min.json
    write_sdf $report/routed.sdf
} else {
    set data_ports [get_ports -quiet {instr_data[*]}]
    set reset_port [get_ports -quiet reset_n]
    if {[llength $data_ports] != 59 || [llength $reset_port] != 1} {
        error "the mapped data and reset interfaces do not match the TestCPU port contract"
    }
    report_checks -path_delay max -from $data_ports -format json > $report/data_setup.json
    report_checks -path_delay min -from $data_ports -format json > $report/data_hold.json
    report_checks -path_delay max -from $reset_port -format json > $report/reset_recovery.json
    report_checks -path_delay min -from $reset_port -format json > $report/reset_removal.json
    report_check_types -max_delay -min_delay -recovery -removal > $report/timing_checks.txt
    report_clock_skew -setup > $report/clock_skew.txt
    write_sdf $report/routed.sdf
}
exit

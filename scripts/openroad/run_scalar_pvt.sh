#!/usr/bin/env bash
set -euo pipefail

out=/work/measurements/scalar_sky130_pvt
base=sky130A/libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__
openroad=/OpenROAD-flow-scripts/tools/install/OpenROAD/bin/openroad
mkdir -p "$out"
corners=(ff_n40C_1v95 tt_025C_1v80 ss_100C_1v60)
cd "$out"
sha256sum -c <<CHECKSUMS
fb61d91c55a7f85b1989e8149d040b13ba5e7f5478f5bf0c3c16c5da30720139  ${base}ff_n40C_1v95.lib
8e78e14442062dba34d414fca6490b2f6b96038d4510d1438ca44fee31487135  ${base}tt_025C_1v80.lib
9b24f0db3967ac67b4cae1f74bb480fd47922d18d0ed577e3c121739b412c361  ${base}ss_100C_1v60.lib
CHECKSUMS
for design in scalar_sky130 scalar_sky130_guardband; do
  for corner in "${corners[@]}"; do
    report="$out/$design/$corner"
    mkdir -p "$report"
    TRAMA_BUNDLED=1 TRAMA_RESULTS="/work/results/sky130hd/$design/base" TRAMA_LIBERTY="$out/${base}$corner.lib" \
      TRAMA_SIGNOFF_SDC=/workspace/constraints/scalar_dataflow_sky130.sdc TRAMA_REPORT="$report" \
      "$openroad" -exit /workspace/scripts/openroad/openroad_measure.tcl > "$report/openroad.log" 2>&1
  done
done

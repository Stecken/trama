#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path


RTL = [
    "testcpu_alu.sv", "testcpu_step.sv", "testcpu_memory.sv",
    "testcpu_arch_state.sv", "testcpu_control.sv", "testcpu_program_core.sv",
]
UTILIZATION = re.compile(r"^Info:\s+(\w+):\s+(\d+)\s*/\s*(\d+)\s+\d+%\s*$", re.MULTILINE)


def measure(output: Path) -> dict[str, object]:
    netlist = output / "core.json"
    placement_log = output / "nextpnr.log"
    synthesis_log = output / "yosys.log"
    sources = " ".join(f"trama/rtl/{source}" for source in RTL)
    commands = [
        ["yosys", "-ql", str(synthesis_log), "-p",
         f"read_verilog -sv {sources}; synth_ice40 -top testcpu_program_core -json {netlist.as_posix()}"],
        ["nextpnr-ice40", "--hx8k", "--package", "ct256", "--json", str(netlist),
         "--asc", str(output / "core.asc"), "--pcf", "/dev/null", "--pcf-allow-unconstrained",
         "--freq", "12", "--seed", "1", "--report", str(output / "nextpnr.json")],
    ]
    report: dict[str, object] = {
        "claim": "implementation_fit_of_the_programmable_core_on_one_fpga_device",
        "target": "iCE40 HX8K CT256",
        "constraint_mhz": 12,
        "commands": commands,
        "synthesis_log": str(synthesis_log),
        "placement_log": str(placement_log),
    }
    try:
        synthesis = subprocess.run(commands[0], check=False, capture_output=True, text=True)
        if synthesis.returncode != 0:
            return report | {"status": "failed", "stage": "synthesis", "stderr": synthesis.stderr}
        with placement_log.open("w", encoding="utf-8") as log:
            placement = subprocess.run(commands[1], check=False, stdout=log, stderr=subprocess.STDOUT)
    except OSError as exc:
        return report | {"status": "failed", "stage": "tool_execution", "reason": str(exc)}

    utilization = {
        name: {"used": int(used), "available": int(available)}
        for name, used, available in UTILIZATION.findall(placement_log.read_text(encoding="utf-8"))
    }
    exceeded = [resource for resource, count in utilization.items() if count["used"] > count["available"]]
    status = "routed" if placement.returncode == 0 else "does_not_fit" if exceeded else "failed"
    return report | {
        "status": status, "utilization": utilization, "over_capacity": exceeded,
        "placement_exit_code": placement.returncode,
    }


def main() -> int:
    output = Path("build/testcpu_program_fpga")
    output.mkdir(parents=True, exist_ok=True)
    report = measure(output)
    result_path = output / "fit.json"
    result_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"Program-driven iCE40 fit: {report['status']} -> {result_path}")
    return 0 if report["status"] in {"routed", "does_not_fit"} else 1


if __name__ == "__main__":
    raise SystemExit(main())

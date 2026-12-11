#!/usr/bin/env python3
"""Measure request-to-offer latency of the routed two-slot FIFO."""
import argparse
import json
import math
import re
import subprocess
from pathlib import Path

from add_sdf_paths import add_paths
from collect_openroad_evidence import SDF_DIAGNOSTIC


def simple_instance_names(netlist: str, sdf: str) -> tuple[str, str]:
    # Icarus resolves SDF interconnect endpoints by hierarchical name. Give
    # escaped generate-block cell instances simple names in both artifacts.
    cells = {}

    def rename(match: re.Match[str]) -> str:
        new = f"trama_sdf_cell_{len(cells)}"
        old = match[2]
        if new in netlist or old in cells:
            raise ValueError(f"ambiguous cell alias {old}")
        cells[old] = new
        return f"{match[1]}{new} ("

    netlist = re.sub(r"(?m)^(\s*\w+\s+)\\(\S+)\s+\(", rename, netlist)
    for old, new in cells.items():
        escaped = "".join(c if c.isalnum() or c == "_" else "\\" + c for c in old)
        if sdf.count(f"(INSTANCE {escaped})") != 1:
            raise ValueError(f"missing or repeated SDF cell {old}")
        sdf = re.sub(r"(?<=[ (])" + re.escape(escaped) + r"(?=[/) ])", new, sdf)
    return netlist, sdf


def measure_fifo(design: str) -> int:
    root = Path(__file__).resolve().parents[1]
    work = root / "build/openroad"
    directory = work / "measurements" / design
    report = directory / "latency.json"
    report.unlink(missing_ok=True)
    raw_sdf = (directory / "routed.sdf").read_text(encoding="utf-8")
    source = work / "results/nangate45" / design / "base/6_final.v"
    netlist, sdf = simple_instance_names(source.read_text(encoding="utf-8"), raw_sdf)
    (directory / "annotated.sdf").write_bytes(sdf.encode("ascii"))
    (directory / "cells.v").write_text(netlist, encoding="utf-8")
    models = (work / "nangate_models.v").read_text(encoding="utf-8")
    (directory / "model_paths.v").write_text(add_paths(models, sdf), encoding="utf-8")
    bench = root / "tests/rtl/fifo_routed_timing_tb.sv"
    cases = []
    for delay in ("min", "max"):
        image = f"timed_{delay}.vvp"
        subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", f"-T{delay}",
                        "-s", "fifo_routed_timing_tb", "-o", image, "model_paths.v", "cells.v", bench],
                       cwd=directory, check=True)
        for stall in (1, 8, 24):
            run = subprocess.run(["vvp", image, f"+STALL_NS={stall}"], cwd=directory,
                                 stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
            log = f"{delay}_stall_{stall}.log"
            (directory / log).write_text(run.stdout, encoding="utf-8")
            samples = re.findall(r"^FIFO_LATENCY (\d+) ([\d.]+)$", run.stdout, re.M)
            # Icarus supports SDF delay paths but omits sequential timing
            # checks. Retain every diagnostic in the log and report this scope.
            diagnostics, unsupported = re.subn(r"(?m)^SDF WARNING: [^\n]*: TIMINGCHECK not supported\.$", "", run.stdout)
            passed = (run.returncode == 0 and unsupported == sdf.count("(TIMINGCHECK")
                      and not re.search(SDF_DIAGNOSTIC, diagnostics, re.I)
                      and f"FIFO_ROUTED_TIMED_PASS words=256 stall_ns={stall}" in run.stdout.splitlines()
                      and [int(i) for i, _ in samples] == list(range(256)))
            case = {"sdf_delay": delay, "receiver_stall_ns": stall, "passed": passed, "log": log,
                    "unsupported_timingcheck_blocks": unsupported}
            if passed:
                latency = sorted(float(value) for _, value in samples)
                case.update(samples=len(latency), minimum_ns=latency[0], maximum_ns=latency[-1],
                            p99_ns=latency[math.ceil(0.99 * len(latency)) - 1])
            cases.append(case)
            print(case, flush=True)
    report.write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    return 0 if all(case["passed"] for case in cases) else 1


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("design", nargs="?", choices=("elastic_depth_2_sr", "elastic_depth_2_compact"),
                        default="elastic_depth_2_sr")
    raise SystemExit(measure_fifo(parser.parse_args().design))

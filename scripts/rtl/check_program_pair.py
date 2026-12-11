#!/usr/bin/env python3
"""Compare both mapped programmable TestCPUs against the same reference trace."""
import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from trama.testcpu_layout import pack_testcpu_instruction
from trama.testcpu_reference import (
    decode_testcpu_instruction, execute_testcpu_fixture_state, execute_testcpu_operands,
    parse_testcpu_fixture_state, read_testcpu_operands, write_testcpu_result,
)


PROFILES = ("dense", "sparse", "burst")


def bench(fixture: dict, period_ns: int = 84) -> str:
    # Initialize the complete data memory through ordinary instructions.
    boot = [{"op": "MovImm", "rd": 3, "imm": 1024},
            {"op": "Store", "rs": 0, "base": 1, "offset": 0},
            {"op": "AddImm", "rd": 1, "rs1": 1, "imm": 4},
            {"op": "Bne", "rs1": 1, "rs2": 3, "target": 1}]
    for addr, value in fixture["services"]["mem0"]["memory"].items():
        boot += [{"op": "MovImm", "rd": 31, "imm": value},
                 {"op": "Store", "rs": 31, "base": 0, "offset": int(addr)}]
    program = fixture["instrs"] + [{"op": "Load", "rd": 3, "base": 0, "offset": 4},
                                   {"op": "Load", "rd": 1, "base": 0, "offset": 0}]
    reference = execute_testcpu_fixture_state(fixture | {"instrs": program})
    _, registers, memory = parse_testcpu_fixture_state(fixture)
    visible_trace = []
    for instruction in reference["executed_instructions"]:
        operands = read_testcpu_operands(decode_testcpu_instruction(instruction), registers)
        result = execute_testcpu_operands(operands, memory)
        write_testcpu_result(registers, result)
        if result["op"] == "Store":
            memory[str(result["address"])] = result["store_value"]
        visible_trace.append(sum(registers.get(str(reg), 0) << (32 * (3 - reg)) for reg in (1, 2, 3)))
    lines = ["""`timescale 1ns/1ps
module program_pair_tb;
  reg clk=1, reset_n=1, issue_enable=0, program_write_clock=0, program_write_enable=0;
  reg [8:0] program_length=0;
  reg [7:0] program_write_address=0;
  reg [58:0] program_write_data=0;
  wire [120:0] request_state, baseline_state;
  string profile;
  time previous_retirement;
"""]
    for variant in ("request", "baseline"):
        state = f"{variant}_state"
        lines.append(f"""  mapped_{variant} {variant}(.done({state}[120]), .debug_pc({state}[119:112]),
    .debug_flush_count({state}[111:96]), .debug_r1({state}[95:64]), .debug_r2({state}[63:32]),
    .debug_r3({state}[31:0]), .*);""")
    lines.append("""
  task write_word(input [7:0] address, input [58:0] word);
    begin
      program_write_address=address; program_write_data=word;
      #42; program_write_clock=1; #42; program_write_clock=0;
    end
  endtask
  task cycle(input bit enable);
    reg [120:0] previous;
    begin
      previous=request_state; issue_enable=enable;
      #(HALF_PERIOD-1); clk=0; #HALF_PERIOD; clk=1; #1;
      if ((^request_state === 1'bx) || request_state !== baseline_state)
        $fatal(1, "mapped cores diverged at PC %0d", request_state[119:112]);
      if (!enable && request_state !== previous) $fatal(1, "retired during stall");
    end
  endtask
  initial begin
    if (!$value$plusargs("profile=%s", profile)) profile="all";
    #1; reset_n=0; program_write_enable=1;
    for (integer addr=0; addr<256; addr=addr+1) write_word(addr[7:0], 59'd0);
    program_write_enable=0;""".replace("HALF_PERIOD", str(period_ns // 2)))

    def load(words: list[dict]) -> None:
        lines.append(f"    reset_n=0; issue_enable=0; program_length=9'd{len(words)}; program_write_enable=1; #5;")
        for index, word in enumerate(words):
            lines.append(f"    write_word(8'd{index}, 59'h{pack_testcpu_instruction(word):015x});")
        lines.append("    program_write_enable=0; #5; reset_n=1; #5;")

    for profile in PROFILES:
        lines.append(f'    if (profile == "all" || profile == "{profile}") begin')
        load(boot)
        lines.append("    while (!request_state[120]) cycle(1);")
        load(program)
        lines.append("    previous_retirement = $time;")
        lines.append('    if ($test$plusargs("capture")) begin $dumpfile("activity.vcd"); $dumpvars(1, request, baseline); end')
        redirects = 0
        cycles = 0
        for index, event in enumerate(reference["pc_trace"]):
            idle = 7 if profile == "sparse" else 12 if profile == "burst" and index and index % 4 == 0 else 0
            redirects += event["next_pc"] != event["pc"] + 1
            cycles += idle + 1
            lines.append(f"    repeat ({idle}) cycle(0); cycle(1);")
            lines.append(f"    if (request_state[119:112] !== 8'd{event['next_pc']} || "
                         f"request_state[111:96] !== 16'd{redirects} || "
                         f"request_state[95:0] !== 96'h{visible_trace[index]:024x}) $fatal(1, \"retirement {index}\");")
            lines.append(f'    if ($test$plusargs("latency")) $display("RETIRE_NS {profile} {index} %0d", $time - previous_retirement);')
            lines.append("    previous_retirement = $time;")
        lines.append('    if ($test$plusargs("capture")) $dumpoff;')
        regs = reference["registers"]
        expected = (regs["1"] << 64) | (regs["2"] << 32) | regs["3"]
        lines.append(f"    if (!request_state[120] || request_state[95:0] !== 96'h{expected:024x}) "
                     '$fatal(1, "final state or memory readback");')
        lines.append(f'    $display("PROGRAM_PAIR_PASS {profile} retirements={len(reference["pc_trace"])} cycles={cycles} period_ns={period_ns}"); end')
    lines += ["    $finish; end", '  initial begin #1000000; $fatal(1, "program pair watchdog"); end', "endmodule"]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--nangate", type=Path, help="OpenROAD work directory containing the final netlists")
    parser.add_argument("--latency-workload", action="store_true",
                        help="run the 64-iteration load/store loop and record every retirement interval")
    args = parser.parse_args()
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = out / "report.json"
    report.unlink(missing_ok=True)
    root = Path(__file__).resolve().parents[2]
    fixture_name = "testcpu_latency.inputs.json" if args.latency_workload else "testcpu_mixed.inputs.json"
    fixture = json.loads((root / "examples" / fixture_name).read_text())
    period = 50 if args.nangate else 84
    (out / "tb.sv").write_text(bench(fixture, period), encoding="utf-8")
    if args.nangate:
        physical = args.nangate.resolve()
        sources = [physical / "nangate_models.v"]
        for variant in ("request", "baseline"):
            routed = physical / "results/nangate45" / f"program_{variant}" / "base/6_final.v"
            renamed, count = re.subn(r"(?m)^module testcpu_program_pair\s*\(", f"module mapped_{variant}(", routed.read_text())
            if count != 1:
                raise ValueError(f"expected one top in {routed}, found {count}")
            gate = out / f"{variant}.v"
            gate.write_text(renamed)
            sources.append(gate)
        summary = {"device": "Nangate45 typical", "models": "routed netlist, zero delay"}
    else:
        cells = Path(subprocess.check_output(["yosys-config", "--datdir"], text=True).strip()) / "ecp5"
        sources = ["-I", cells, "request/gate.v", "baseline/gate.v", cells / "common_sim.vh", cells / "ccu2c_sim.vh"]
        routes = {v: json.loads((out / v / "route.json").read_text()) for v in ("request", "baseline")}
        summary = {"device": "ECP5-85K CABGA381 -6", "seed": 1, "constraint_mhz": 12,
                   "variants": {v: {k: r[k] for k in ("utilization", "fmax")} for v, r in routes.items()}}
    subprocess.run(["iverilog", "-g2012", "-s", "program_pair_tb", "-o", "pair.vvp", *sources, "tb.sv"],
                   cwd=out, check=True)
    observations = {}
    for profile in PROFILES if args.nangate else ("all",):
        directory = out / profile if args.nangate else out
        directory.mkdir(exist_ok=True)
        arguments = [f"+profile={profile}"]
        if args.latency_workload:
            arguments.append("+latency")
        elif args.nangate:
            arguments.append("+capture")
        run = subprocess.run(["vvp", out / "pair.vvp", *arguments], cwd=directory, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        (directory / "comparison.log").write_text(run.stdout, encoding="utf-8")
        print("\n".join(line for line in run.stdout.splitlines() if not line.startswith("RETIRE_NS ")), flush=True)
        if run.returncode:
            return 1
        for name, retired, cycles, clock in re.findall(
            r"(?m)^PROGRAM_PAIR_PASS (\w+) retirements=(\d+) cycles=(\d+) period_ns=(\d+)$", run.stdout
        ):
            observations[name] = {"retirements": int(retired), "cycles": int(cycles), "period_ns": int(clock)}
            if args.latency_workload:
                samples = [(int(index), int(ns)) for index, ns in re.findall(
                    rf"(?m)^RETIRE_NS {name} (\d+) (\d+)$", run.stdout
                )]
                intervals = [ns for _, ns in samples]
                if ([index for index, _ in samples] != list(range(int(retired))) or min(intervals, default=0) <= 0
                        or sum(intervals) != int(cycles) * int(clock)):
                    raise ValueError(f"{name}: retirement intervals do not cover the verified run")
                ordered = sorted(intervals)
                observations[name]["retirement_latency_ns"] = {
                    "intervals": intervals, "p50": ordered[math.ceil(0.50 * len(ordered)) - 1],
                    "p99": ordered[math.ceil(0.99 * len(ordered)) - 1], "max": ordered[-1],
                }
        if args.nangate and not args.latency_workload:
            with (directory / "activity.vcd").open("rb") as vcd, (directory / "activity_normalized.vcd").open("wb") as normalized:
                subprocess.run([sys.executable, root / "scripts/openroad/normalize_vcd_time.py"], stdin=vcd, stdout=normalized, check=True)
    retired = 260 if args.latency_workload else 9
    passed = set(observations) == set(PROFILES) and all(o["retirements"] == retired and o["period_ns"] == period for o in observations.values())
    summary.update(passed=passed, fixture=fixture_name, profiles=observations)
    report.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

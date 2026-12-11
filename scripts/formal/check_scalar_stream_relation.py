"""Prove a stateless unsigned TNet pipeline against its generated RTL and Yosys netlist."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from trama.components import emit_component_library
from trama.emit import emit_systemverilog, external_channels, rtl_unsupported_nodes
from trama.lower import lower_program
from trama.simulator import simulate_tnet
from trama.source_parser import parse_source_program
from trama.source_types import typecheck_source_program
from trama.stream_backends import linear_stream_path


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", nargs="?", type=Path, default=ROOT / "examples/scalar_composition.trama")
    parser.add_argument("--entry")
    parser.add_argument("--out", type=Path, default=ROOT / "build/scalar_stream_relation")
    args = parser.parse_args()
    directory = args.out
    directory.mkdir(parents=True, exist_ok=True)
    report = directory / "proof.json"
    report.unlink(missing_ok=True)
    program = parse_source_program(args.source.read_text(encoding="utf-8"), filename=str(args.source))
    typecheck_source_program(program, entry=args.entry)
    graph = lower_program(program.legacy_program, entry=args.entry)
    _, width, path = linear_stream_path(graph)
    if width > 8 or rtl_unsupported_nodes(graph) or any(node.kind not in {"Map", "Filter", "Output"} for _, node in path):
        parser.error("requires a stateless supported unsigned map/filter pipeline of width 1 through 8")
    inputs, outputs = external_channels(graph)
    entry, exit_port = inputs[0].source.node, outputs[0].target.node
    cases = []
    retained = 0
    for word in range(1 << width):
        run = simulate_tnet(graph, {entry: [word]}, max_steps=2 * len(graph.nodes) + 2)
        words = run.outputs[exit_port]
        if not run.quiesced or run.consumed_input_counts[entry] != 1 or len(words) > 1:
            raise ValueError(f"TNet did not finish one transaction for {word}")
        if words:
            retained += 1
            cases.append(f"      {width}'d{word}: begin keep=1; value={width}'d{words[0]}; end")
    top = f"{graph.name}_async"
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", top):
        parser.error("expected a Verilog module identifier")
    (directory / "components.sv").write_text(emit_component_library())
    (directory / "top.sv").write_text(emit_systemverilog(graph))
    harness = f"""module stream_relation(input [{width-1}:0] data, input req, ack);
  wire [{width-1}:0] out_data;
  wire in_ack, out_req;
  {top} dut(data, req, in_ack, out_data, out_req, ack);
  reg keep;
  reg [{width-1}:0] value;
  always @* begin
    keep=0; value=0;
    case (data)
{chr(10).join(cases)}
      default: begin end
    endcase
    assert(out_req == (req && keep));
    assert(in_ack == (keep ? ack : req));
    if (out_req) assert(out_data == value);
  end
endmodule
"""
    (directory / "relation.sv").write_text(harness)

    def yosys(label: str, commands: str) -> None:
        with (directory / f"{label}.log").open("w") as log:
            subprocess.run(["yosys", "-p", commands], cwd=directory, stdout=log, stderr=subprocess.STDOUT, check=True)

    read_rtl = "read_verilog -sv components.sv top.sv"
    yosys("synthesis", f"{read_rtl}; synth -flatten -top {top}; write_verilog -noattr netlist.v")
    for label, design in (("rtl", read_rtl), ("netlist", "read_verilog netlist.v")):
        yosys(label, f"{design}; read_verilog -formal -sv relation.sv; prep -flatten -top stream_relation; "
              "memory_map; opt; chformal -lower; sat -verify -prove-asserts")
    result = {"function": graph.function, "width": width, "input_words": 1 << width, "retained_words": retained,
              "control_combinations_per_word": 4, "scope": "settled digital ports of this stateless pipeline",
              "rtl": "proved", "netlist": "proved"}
    report.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()

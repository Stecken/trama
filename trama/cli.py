from __future__ import annotations

import argparse
import json
from pathlib import Path

from .analysis import analyze_graph
from .emit import emit_dot, emit_json, emit_report, emit_sva, emit_systemverilog, emit_testbench
from .lower import lower_program
from .parser import parse_program
from .simulator import simulate_tnet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trama", description="TRAMA prototype compiler")
    parser.add_argument("source", help="Path to a .trama source file")
    parser.add_argument("--entry", help="Entry function to compile")
    parser.add_argument("--simulate", help="Path to a JSON input fixture for abstract TNet simulation")
    parser.add_argument("--trace", action="store_true", help="Include abstract simulation trace entries")
    parser.add_argument("--max-steps", type=int, default=1000, help="Maximum abstract simulation steps")
    parser.add_argument("-o", "--out", default="build/trama", help="Output directory")
    args = parser.parse_args(argv)

    source_path = Path(args.source)
    out_dir = Path(args.out)

    source = source_path.read_text(encoding="utf-8")
    program = parse_program(source, filename=str(source_path))
    graph = lower_program(program, entry=args.entry)
    report = analyze_graph(graph)
    simulation = None

    if args.simulate:
        fixture_path = Path(args.simulate)
        inputs = json.loads(fixture_path.read_text(encoding="utf-8"))
        simulation = simulate_tnet(graph, inputs, max_steps=args.max_steps, trace=args.trace)
        report.simulation = simulation

    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "tnet.json").write_text(emit_json(graph), encoding="utf-8")
    (out_dir / "graph.dot").write_text(emit_dot(graph), encoding="utf-8")
    (out_dir / "report.txt").write_text(emit_report(graph, report), encoding="utf-8")
    (out_dir / "top.sv").write_text(emit_systemverilog(graph), encoding="utf-8")
    (out_dir / "properties.sv").write_text(emit_sva(graph), encoding="utf-8")
    (out_dir / "tb.sv").write_text(emit_testbench(graph), encoding="utf-8")
    if simulation is not None:
        (out_dir / "simulation.json").write_text(simulation.to_json(), encoding="utf-8")

    print(f"compiled {graph.name} -> {out_dir}")
    print(f"nodes: {len(graph.nodes)}, channels: {len(graph.channels)}")
    print(f"deadlock structural check: {report.structural_deadlock_status}")
    if simulation is not None:
        print(
            "simulation: "
            f"steps={simulation.step_count}, "
            f"quiesced={simulation.quiesced}, stuck={simulation.stuck}"
        )
    return 0

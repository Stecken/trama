from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from . import __version__
from .activity import ActivityError, evaluate_activity, write_activity_json
from .analysis import analyze_graph
from .asic_flow import run_asic_flow, write_asic_flow_json
from .components import emit_component_library, emit_component_testbench_templates
from .contracts import contracts_for_graph, write_contracts_json
from .energy_model import estimate_energy, load_energy_model, write_energy_json
from .emit import emit_dot, emit_json, emit_report, emit_sva, emit_systemverilog
from .formal import run_formal_checks, write_formal_json
from .graph_invariants import (
    check_graph_invariants,
    write_graph_invariants_json,
    write_graph_invariants_markdown,
)
from .hdl_sim import run_hdl_equivalence, write_equivalence_json
from .lower import lower_program
from .parser import parse_program
from .rtl_simbench import emit_testbench
from .simulator import simulate_tnet
from .source_parser import parse_source_program
from .stream_backends import emit_act_chp, emit_sync_stream
from .source_types import source_report, typecheck_source_program, write_source_report_json
from .synthesis import (
    run_synthesis_validation,
    write_post_synth_equivalence_json,
    write_synthesis_json,
)
from .synchronous_baseline import evaluate_synchronous_baseline, emit_synchronous_fpga_wrapper, emit_synchronous_testcpu_rtl, emit_synchronous_testcpu_tb, emit_synchronous_yosys_script, write_synchronous_baseline_json
from .testcpu_rtl import emit_testcpu_program_testbench, emit_testcpu_request_testbench
from .testcpu_order_proof import prove as prove_commit_window
from .token_accounting import token_accounting_for_graph, write_token_accounting_json
from .traceability import build_traceability_matrix, write_traceability_matrix
from .toolchain import discover_toolchain, render_toolchain_summary, write_toolchain_report


def main(argv: list[str] | None = None) -> int:
    if argv is None:
        argv = sys.argv[1:]
    if argv and argv[0] == "doctor":
        argv = ["--doctor", *argv[1:]]
    compile_source_mode = False
    if argv and argv[0] == "compile":
        compile_source_mode = True
        argv = argv[1:]
    parser = argparse.ArgumentParser(prog="trama", description="TRAMA prototype compiler")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("source", nargs="?", help="Path to a .trama source file")
    parser.add_argument("--entry", help="Entry function to compile")
    parser.add_argument("--doctor", action="store_true", help="Inspect the local EDA toolchain and exit")
    parser.add_argument("--compile-source", action="store_true", help="Use the v1.7 source parser/typechecker pipeline")
    parser.add_argument(
        "--toolchain-report",
        nargs="?",
        const="build/toolchain",
        help="Write a toolchain doctor JSON report and exit when no source is provided",
    )
    parser.add_argument(
        "--eda-backend",
        choices=["native", "wsl", "auto"],
        default=None,
        help="EDA execution backend selection",
    )
    parser.add_argument("--simulate", help="Path to a JSON input fixture for abstract TNet simulation")
    parser.add_argument("--hdl-sim", action="store_true", help="Run generated HDL simulation when a simulator is available")
    parser.add_argument("--equivalence", action="store_true", help="Write HDL/TNet observable equivalence report")
    parser.add_argument("--require-hdl-sim", action="store_true", help="Require the observed HDL equivalence comparison to pass")
    parser.add_argument("--formal", action="store_true", help="Generate and run formal checks when a supported tool is available")
    parser.add_argument("--require-formal", action="store_true", help="Fail if formal checks cannot run")
    parser.add_argument("--formal-depth", type=int, default=20, help="Bounded formal check depth")
    parser.add_argument("--formal-timeout", type=int, default=120, help="Formal command timeout in seconds")
    parser.add_argument("--asic-flow", action="store_true", help="Generate ASIC-flow project artifacts and run a supported flow when available")
    parser.add_argument("--require-asic-flow", action="store_true", help="Fail if ASIC flow cannot run successfully")
    parser.add_argument(
        "--asic-flow-tool",
        default="auto",
        choices=["auto", "openlane", "yosys-only", "none"],
        help="ASIC flow tool selection",
    )
    parser.add_argument("--asic-top", help="Override ASIC top module name")
    parser.add_argument(
        "--asic-clockless",
        default="true",
        choices=["true", "false"],
        help="Whether the ASIC package should be marked clockless",
    )
    parser.add_argument("--synth", action="store_true", help="Run syntax/synthesis validation when Yosys is available")
    parser.add_argument("--require-synth", action="store_true", help="Fail if synthesis validation cannot run successfully")
    parser.add_argument("--post-synth-sim", action="store_true", help="Run post-synthesis observable simulation when possible")
    parser.add_argument("--require-post-synth-sim", action="store_true", help="Fail if post-synthesis simulation cannot pass")
    parser.add_argument("--activity", action="store_true", help="Compute activity metrics from traced TNet simulation")
    parser.add_argument("--energy", action="store_true", help="Estimate abstract energy units from activity metrics")
    parser.add_argument("--sync-baseline", action="store_true", help="Emit a synchronous TestCPU reference baseline")
    parser.add_argument("--sync-rtl", action="store_true", help="Also emit a clocked ready/valid unsigned stream pipeline")
    parser.add_argument("--act-chp", action="store_true", help="Also emit an experimental ACT CHP unsigned stream pipeline")
    parser.add_argument("--prove-commit-order", action="store_true", help="Run the inductive executable TestCPU commit-window proof")
    parser.add_argument("--energy-model", help="Path to a JSON file overriding default abstract energy weights")
    parser.add_argument("--vcd", help="Optional VCD file to parse for basic signal toggle activity")
    parser.add_argument("--trace", action="store_true", help="Include abstract simulation trace entries")
    parser.add_argument("--max-steps", type=int, default=1000, help="Maximum abstract simulation steps")
    parser.add_argument("-o", "--out", default="build/trama", help="Output directory")
    args = parser.parse_args(argv)

    if args.doctor or (args.toolchain_report and args.source is None):
        report = discover_toolchain(backend=args.eda_backend)
        output = Path(args.toolchain_report or args.out)
        path = output if output.suffix == ".json" else output / "toolchain.json"
        write_toolchain_report(path, report)
        print(render_toolchain_summary(report), end="")
        print(f"toolchain report: {path}")
        return 0

    if args.source is None:
        parser.error("source is required unless --doctor or --toolchain-report is used")

    source_path = Path(args.source)
    out_dir = Path(args.out)

    source = source_path.read_text(encoding="utf-8")
    source_result = None
    if compile_source_mode or args.compile_source:
        source_program = parse_source_program(source, filename=str(source_path))
        typecheck = typecheck_source_program(source_program, entry=args.entry)
        program = source_program.legacy_program
        source_result = source_report(
            source_program,
            typecheck,
            source_files=[str(source_path)],
            lowering_status="pending",
            eda_backend=args.eda_backend,
            wsl_distro=os.environ.get("TRAMA_WSL_DISTRO"),
        )
    else:
        program = parse_program(source, filename=str(source_path))
    graph = lower_program(program, entry=args.entry)
    commit_proof = None
    if args.prove_commit_order:
        if not any(n.kind == "Commit" and n.metadata.get("demonstrator") == "TestCPU" for n in graph.nodes):
            print("--prove-commit-order requires a TestCPU commit window")
            return 1
        try:
            commit_proof = prove_commit_window()
        except (ValueError, OSError) as exc:
            commit_proof = {"status": "failed", "failure": str(exc)}
    sync_rtl = None
    act_chp = None
    try:
        if args.sync_rtl:
            sync_rtl = emit_sync_stream(graph)
        if args.act_chp:
            act_chp = emit_act_chp(graph)
    except ValueError as exc:
        print(str(exc))
        return 1
    if source_result is not None:
        source_result["lowering_status"] = "passed"
    report = analyze_graph(graph)
    report.source_result = source_result
    contracts_result = contracts_for_graph(
        graph,
        source_file=str(source_path),
        entry=args.entry or graph.function,
    )
    token_accounting_result = token_accounting_for_graph(
        graph,
        source_file=str(source_path),
        entry=args.entry or graph.function,
    )
    graph_invariant_result = check_graph_invariants(
        graph,
        source_file=str(source_path),
        entry=args.entry or graph.function,
    )
    report.contracts = contracts_result
    report.token_accounting = token_accounting_result
    report.graph_invariants = graph_invariant_result
    simulation = None
    inputs = None
    equivalence = None
    formal_result = None
    asic_flow = None
    synthesis_result = None
    activity_result = None
    energy_result = None
    sync_baseline_result = None

    if (args.activity or args.energy or args.sync_baseline) and not args.simulate:
        print("activity/energy evaluation requires --simulate with an input fixture")
        return 1

    if args.simulate:
        fixture_path = Path(args.simulate)
        inputs = json.loads(fixture_path.read_text(encoding="utf-8"))
        simulation = simulate_tnet(
            graph,
            inputs,
            max_steps=args.max_steps,
            trace=args.trace or args.activity or args.energy,
        )
        report.simulation = simulation

    if args.sync_baseline:
        sync_baseline_result = evaluate_synchronous_baseline(
            inputs, simulation.to_dict() if simulation is not None else None,
            str(source_path), args.entry or graph.function,
        )

    out_dir.mkdir(parents=True, exist_ok=True)
    if sync_rtl is not None:
        (out_dir / "sync_top.sv").write_text(sync_rtl, encoding="utf-8")
    if act_chp is not None:
        (out_dir / "stream.act").write_text(act_chp, encoding="utf-8")
    if commit_proof is not None:
        (out_dir / "commit_order_proof.json").write_text(json.dumps(commit_proof, indent=2) + "\n", encoding="utf-8")
    (out_dir / "tnet.json").write_text(emit_json(graph), encoding="utf-8")
    (out_dir / "graph.dot").write_text(emit_dot(graph), encoding="utf-8")
    (out_dir / "top.sv").write_text(emit_systemverilog(graph), encoding="utf-8")
    (out_dir / "async_components.sv").write_text(emit_component_library(), encoding="utf-8")
    (out_dir / "component_testbenches.sv").write_text(
        emit_component_testbench_templates(),
        encoding="utf-8",
    )
    (out_dir / "properties.sv").write_text(emit_sva(graph), encoding="utf-8")
    write_contracts_json(out_dir / "contracts.json", contracts_result)
    write_token_accounting_json(out_dir / "token_accounting.json", token_accounting_result)
    write_graph_invariants_json(out_dir / "graph_invariants.json", graph_invariant_result)
    write_graph_invariants_markdown(out_dir / "graph_invariants.md", graph_invariant_result)
    if source_result is not None:
        write_source_report_json(out_dir / "source_report.json", source_result)
    testbench, testbench_error = emit_testbench(graph, inputs if simulation is not None else None)
    (out_dir / "tb.sv").write_text(testbench, encoding="utf-8")
    if simulation is not None and graph.function == "testcpu":
        (out_dir / "testcpu_request_tb.sv").write_text(
            emit_testcpu_request_testbench(inputs), encoding="utf-8"
        )
        (out_dir / "testcpu_program_tb.sv").write_text(
            emit_testcpu_program_testbench(inputs), encoding="utf-8"
        )
    if simulation is not None:
        (out_dir / "simulation.json").write_text(simulation.to_json(), encoding="utf-8")
    if sync_baseline_result is not None:
        write_synchronous_baseline_json(out_dir / "sync_baseline.json", sync_baseline_result)
        (out_dir / "sync_baseline.sv").write_text(emit_synchronous_testcpu_rtl(inputs), encoding="utf-8")
        (out_dir / "sync_baseline_tb.sv").write_text(emit_synchronous_testcpu_tb(inputs), encoding="utf-8")
        (out_dir / "sync_baseline_synth.ys").write_text(emit_synchronous_yosys_script(), encoding="utf-8")
        (out_dir / "sync_baseline_fpga.sv").write_text(emit_synchronous_fpga_wrapper(), encoding="utf-8")

    if args.activity or args.energy:
        try:
            activity_result = evaluate_activity(
                graph=graph,
                simulation=simulation,
                source_file=str(source_path),
                entry=args.entry or graph.function,
                vcd_path=Path(args.vcd) if args.vcd else None,
            )
        except ActivityError as exc:
            print(str(exc))
            return 1
        report.activity_result = activity_result
        write_activity_json(out_dir / "activity.json", activity_result)
        (out_dir / "vcd_activity.json").write_text(
            json.dumps(activity_result.get("vcd_activity", {}), indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
        )

    if args.energy:
        energy_model = load_energy_model(Path(args.energy_model)) if args.energy_model else None
        if activity_result is None:
            print("energy evaluation requires activity metrics; pass --activity or --energy with --simulate")
            return 1
        energy_result = estimate_energy(
            graph=graph,
            activity=activity_result,
            source_file=str(source_path),
            entry=args.entry or graph.function,
            model=energy_model,
        )
        report.energy_result = energy_result
        write_energy_json(out_dir / "energy.json", energy_result)

    should_run_equivalence = args.hdl_sim or args.equivalence or args.require_hdl_sim
    if should_run_equivalence:
        equivalence = run_hdl_equivalence(
            graph=graph,
            simulation=simulation,
            out_dir=out_dir,
            source_file=str(source_path),
            entry=args.entry or graph.function,
            eda_backend=args.eda_backend,
            testbench_error=testbench_error,
            fixture=inputs,
        )
        report.hdl_equivalence = equivalence
        write_equivalence_json(out_dir / "equivalence.json", equivalence)

    should_run_formal = args.formal or args.require_formal
    if should_run_formal:
        formal_result = run_formal_checks(
            graph=graph,
            out_dir=out_dir,
            source_file=str(source_path),
            entry=args.entry or graph.function,
            depth=args.formal_depth,
            require_formal=args.require_formal,
            eda_backend=args.eda_backend,
            timeout=args.formal_timeout,
        )
        report.formal_result = formal_result
        write_formal_json(out_dir / "formal.json", formal_result)

    should_run_asic_flow = (
        args.asic_flow
        or args.require_asic_flow
        or args.synth
        or args.require_synth
        or args.post_synth_sim
        or args.require_post_synth_sim
    )
    if should_run_asic_flow:
        asic_flow = run_asic_flow(
            graph=graph,
            out_dir=out_dir,
            source_file=str(source_path),
            entry=args.entry or graph.function,
            requested_tool=args.asic_flow_tool,
            top_name=args.asic_top,
            clockless=args.asic_clockless == "true",
            require_asic_flow=args.require_asic_flow,
            eda_backend=args.eda_backend,
        )
        report.asic_flow = asic_flow
        write_asic_flow_json(out_dir / "asic" / "reports" / "asic_flow.json", asic_flow)

    should_run_synthesis = (
        args.synth
        or args.require_synth
        or args.post_synth_sim
        or args.require_post_synth_sim
    )
    if should_run_synthesis:
        synthesis_result = run_synthesis_validation(
            graph=graph,
            out_dir=out_dir,
            source_file=str(source_path),
            entry=args.entry or graph.function,
            simulation=simulation,
            require_synth=args.require_synth,
            post_synth_sim=args.post_synth_sim,
            require_post_synth_sim=args.require_post_synth_sim,
            eda_backend=args.eda_backend,
            testbench_error=testbench_error,
            fixture=inputs,
        )
        report.synthesis_result = synthesis_result
        write_synthesis_json(
            out_dir / "asic" / "reports" / "synthesis.json",
            synthesis_result,
        )
        post_synth_equivalence = synthesis_result.get("post_synth_equivalence")
        if post_synth_equivalence is not None:
            write_post_synth_equivalence_json(
                out_dir / "asic" / "reports" / "post_synth_equivalence.json",
                post_synth_equivalence,
            )

    report_text = emit_report(graph, report)
    (out_dir / "report.txt").write_text(report_text, encoding="utf-8")
    traceability = build_traceability_matrix(
        graph,
        report_text,
        emit_sva(graph),
        simulation.to_dict() if simulation is not None else None,
        formal_result,
        commit_proof=commit_proof,
    )
    write_traceability_matrix(out_dir / "traceability.json", traceability)
    if commit_proof is not None and commit_proof["status"] != "passed":
        print(f"TestCPU commit proof failed: {commit_proof.get('failure', commit_proof)}")
        return 1

    print(f"compiled {graph.name} -> {out_dir}")
    print(f"nodes: {len(graph.nodes)}, channels: {len(graph.channels)}")
    print(f"deadlock structural check: {report.structural_deadlock_status}")
    if simulation is not None:
        print(
            "simulation: "
            f"steps={simulation.step_count}, "
            f"quiesced={simulation.quiesced}, stuck={simulation.stuck}"
        )
    if equivalence is not None:
        print(
            "hdl equivalence: "
            f"status={equivalence.get('status')}, match={equivalence.get('match')}"
        )
        if args.require_hdl_sim and equivalence.get("status") != "passed":
            print(f"required HDL simulation did not pass: {equivalence.get('reason')}")
            return 1
    if formal_result is not None:
        print(
            "formal: "
            f"status={formal_result.get('status')}, tool={formal_result.get('selected_tool')}"
        )
        if args.require_formal and formal_result.get("status") in {
            "skipped",
            "skipped_tool_missing",
            "skipped_tool_incompatible",
            "failed",
            "incomplete",
            "inconclusive",
            "timeout",
        }:
            print(f"required formal check did not pass: {formal_result.get('reason')}")
            return 1
    if asic_flow is not None:
        print(
            "asic flow: "
            f"status={asic_flow.get('status')}, tool={asic_flow.get('selected_tool')}"
        )
        if args.require_asic_flow and asic_flow.get("status") != "passed":
            print(f"required ASIC flow did not pass: {asic_flow.get('reason')}")
            return 1
    if synthesis_result is not None:
        print(
            "synthesis: "
            f"status={synthesis_result.get('status')}, tool={synthesis_result.get('selected_tool')}"
        )
        synth_ok = synthesis_result.get("status") in {
            "syntax_passed",
            "synthesis_passed",
            "post_synth_sim_passed",
        }
        if args.require_synth and not synth_ok:
            print(f"required synthesis did not pass: {synthesis_result.get('reason')}")
            return 1
        post = synthesis_result.get("post_synth_equivalence")
        if args.require_post_synth_sim and (
            post is None or post.get("status") != "post_synth_sim_passed"
        ):
            reason = post.get("reason") if post else "post-synthesis simulation was not run"
            print(f"required post-synthesis simulation did not pass: {reason}")
            return 1
    if activity_result is not None:
        print(
            "activity: "
            f"node_firings={activity_result.get('total_node_firings')}, "
            f"channel_transactions={activity_result.get('total_channel_transactions')}"
        )
    if energy_result is not None:
        print(
            "energy: "
            f"estimated_units={energy_result.get('estimated_total_energy_units')}"
        )
    return 0

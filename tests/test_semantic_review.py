import json
from pathlib import Path
import tempfile
import unittest

from trama.analysis import analyze_graph
from trama.cli import main
from trama.diagnostics import LoweringError, ParseError
from trama.emit import emit_sva
from trama.lower import lower_program
from trama.parser import parse_program
from trama.simulator import simulate_tnet
from trama.source_parser import parse_source_program
from trama.source_types import TypeCheckError, typecheck_source_program
from trama.stream_backends import emit_act_chp, emit_sync_stream
from trama.traceability import build_traceability_matrix


ROOT = Path(__file__).resolve().parents[1]


class SemanticReviewTests(unittest.TestCase):
    def test_less_than_in_filter_cannot_swallow_the_rest_of_the_pipeline(self):
        for comparison, expected in (("<", [3]), ("<=", [3, 5])):
            source = f"fn trial(x: Stream<UInt<8>>) -> Stream<UInt<8>> {{ x |> filter(fn v => v {comparison} 4) |> map(fn v => v + 1) }}"
            typecheck_source_program(parse_source_program(source))
            graph = lower_program(parse_program(source))
            self.assertEqual([n.kind for n in graph.nodes], ["Input", "Filter", "Map", "Output"])
            self.assertEqual(simulate_tnet(graph, {"x": [2, 4, 9]}).outputs["output"], expected)

    def test_protected_payloads_are_checked_at_both_entry_points(self):
        variant = "type Choice = | None | Borrow(MemoryService)\nfn trial(x: Stream<Choice>) -> Stream<Choice> { x }"
        for parse in (parse_program, parse_source_program):
            with self.assertRaisesRegex(ParseError, "payload variants"):
                parse(variant)
        self.assertEqual(parse_program("type Choice = | A | B").types[0].cases, ["A", "B"])
        cases = [
            "type Cap = { slot: MemoryService }\nfn trial(x: Stream<Cap>) -> Stream<Cap> { x }",
            "type Ticket = Committed<UInt<32>>\nfn trial(x: Stream<Ticket>) -> Stream<Ticket> { let (a,b) = fork(x)\n drop(a)\n b }",
            "fn trial(x: Stream<(UInt<8>, Speculative<UInt<8>>)>) -> Stream<(UInt<8>, Speculative<UInt<8>>)> { let (a,b) = fork(x)\n drop(a)\n b }",
            "fn make(x: UInt<32>) -> Committed<UInt<32>> pure { x }\nfn trial(x: Stream<UInt<32>>) -> Stream<Ack> { x |> map(make) |> map_effect(fn v => regs0.write(1,v)) }",
            "fn strip(x: Speculative<UInt<8>>) -> UInt<8> pure { x }\nfn trial(x: Stream<Speculative<UInt<8>>>) -> Stream<UInt<8>> { x |> map(strip) }",
            "fn trial(x: Stream<Committed<UInt<32>>>) -> Stream<Ack> { x |> delay(init=0) |> map_effect(fn v => mem0.write(0,v)) }",
            "fn trial(x: Stream<Speculative<UInt<32>>>, c: Counter) -> Stream<UInt<32>> { x |> map_effect(fn v => c.inc(v)) }",
        ]
        for source in cases:
            with self.subTest(source=source):
                with self.assertRaises(TypeCheckError):
                    typecheck_source_program(parse_source_program(source), entry="trial")
                with self.assertRaises(LoweringError):
                    lower_program(parse_program(source), entry="trial")

    def test_fixture_exposes_stuck_acyclic_zip_and_balanced_fork(self):
        source = (ROOT / "examples/unbalanced_zip.trama").read_text()
        graph = lower_program(parse_program(source))
        report = analyze_graph(graph)
        self.assertEqual(report.cycles, [])
        self.assertEqual(report.join_rates[0]["status"], "requires_input_balance")
        words = [0] * 8
        result = simulate_tnet(graph, {"input": words})
        self.assertTrue(result.stuck)
        self.assertLess(result.consumed_input_counts["input"], len(words))
        self.assertEqual(result.outputs["output"], [])
        self.assertTrue(simulate_tnet(graph, {"input": [1, 2, 3]}).quiesced)
        balanced = lower_program(parse_program(source.replace("filter(fn x => x != 0)", "map(fn x => x + 1)")))
        self.assertEqual(analyze_graph(balanced).join_rates[0]["status"], "equal_by_construction")
        self.assertEqual(simulate_tnet(balanced, {"input": [255]}).outputs["output"], [[0, 255]])

    def test_per_node_monitors_and_assumptions(self):
        graph = lower_program(parse_program("fn trial(x: Stream<UInt<8>>) -> Stream<UInt<8>> { x |> buffer(depth=1) |> buffer(depth=1) }"))
        original = emit_sva(graph)
        # Leave a matching property for the second node and the first node's other monitors.
        altered = original.replace("// TRAMA_OBLIGATION: BUFFER_OCCUPANCY_BOUNDED", "// missing", 1)
        report = "Property Obligations By Node:\n  buffer_1: BUFFER_OCCUPANCY_BOUNDED\n\n"
        rows = build_traceability_matrix(graph, report, altered, None, None)["rows"]
        matched = [row for row in rows if row["obligation_id"] == "BUFFER_OCCUPANCY_BOUNDED"]
        self.assertEqual([row["sva_present"] for row in matched], [False, True])
        self.assertEqual([row["report_present"] for row in matched], [False, True])
        self.assertEqual([row["guarantee"] for row in matched], ["Unknown", "Generated"])
        merge = lower_program(parse_program((ROOT / "examples/merge.trama").read_text().replace("PriorityLeft", "Fair")))
        rows = build_traceability_matrix(merge, "", emit_sva(merge), None, None)["rows"]
        self.assertEqual(next(row for row in rows if row["obligation_id"] == "MERGE_FAIRNESS_ASSUMPTION")["guarantee"], "Assumed")

    def test_bounded_evidence_keeps_its_scope(self):
        graph = lower_program(parse_program((ROOT / "examples/testcpu.trama").read_text()))
        key = "DECODE_PRODUCES_ONE_DECODED_INSTR"
        harness = {"checked_properties": [key], "pipeline_nodes": ["decode_0"],
                   "sby_file": "pipeline.sby", "status": "passed", "bounded_model": {"width": 8}}
        result = {"formal_depth": 7, "pipeline_harnesses": [harness],
                  "checked_properties": [{"node_id": "decode_0", "obligation_id": key}]}
        row = next(r for r in build_traceability_matrix(graph, "", emit_sva(graph), None, result)["rows"] if r["obligation_id"] == key)
        self.assertEqual(row["formal_result_category"], "checked_properties")
        self.assertEqual(row["guarantee"], "Generated")
        self.assertEqual(row["bounded_harnesses"][0]["depth"], 7)
        harness["status"] = "failed"
        row = next(r for r in build_traceability_matrix(graph, "", emit_sva(graph), None, result)["rows"] if r["obligation_id"] == key)
        self.assertEqual(row["guarantee"], "Unknown")
        self.assertEqual(row["bounded_harnesses"][0]["status"], "failed")

    def test_commit_proof_is_linked_only_when_executed(self):
        source = str(ROOT / "examples/testcpu.trama")
        with tempfile.TemporaryDirectory() as tmp:
            for flags, expected in (([], "Unknown"), (["--prove-commit-order"], "Proved"), ([], "Unknown")):
                self.assertEqual(main(["compile", source, *flags, "-o", tmp]), 0)
                matrix = json.loads((Path(tmp) / "traceability.json").read_text())
                claim = next(x for x in matrix["graph_guarantees"] if x.get("node") == "commit_in_order_0")
                self.assertEqual(claim["guarantee"], expected)
                if expected == "Proved":
                    proof = json.loads((Path(tmp) / claim["evidence"]).read_text())
                    self.assertEqual(sum(proof["transition_checks"].values()), 247644)
                else:
                    self.assertIsNone(claim["evidence"])

    def test_alternative_backends_reject_unsupported_graphs_and_use_resolved_functions(self):
        graph = lower_program(parse_program((ROOT / "examples/merge.trama").read_text()))
        for emit in (emit_act_chp, emit_sync_stream):
            with self.assertRaises(ValueError):
                emit(graph)
        fixture = ROOT / "examples/clocked_stream.inputs.json"
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(main(["compile", str(ROOT / "examples/clocked_stream.trama"), "--sync-rtl", "--act-chp",
                                   "--simulate", str(fixture), "-o", tmp]), 0)
            out = Path(tmp)
            self.assertTrue((out / "sync_top.sv").is_file() and (out / "stream.act").is_file())
            self.assertEqual(json.loads((out / "simulation.json").read_text())["outputs"]["output"],
                             [0, 10, 11, 13, 29, 47, 45, 50, 114, 131])

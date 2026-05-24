from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from trama.cli import main
from trama.graph_invariants import check_graph_invariants
from trama.lower import lower_program
from trama.model import Channel, Graph, Node, PortRef
from trama.parser import parse_program


ROOT = Path(__file__).resolve().parents[1]


def _node(node_id: str, kind: str, inputs: list[str], outputs: list[str], **metadata: object) -> Node:
    return Node(
        id=node_id,
        kind=kind,
        label=node_id,
        inputs=inputs,
        outputs=outputs,
        metadata=metadata,
    )


def _channel(channel_id: str, source: tuple[str, str], target: tuple[str, str]) -> Channel:
    return Channel(
        id=channel_id,
        source=PortRef(*source),
        target=PortRef(*target),
        payload_type="Token",
        protocol="Bundled4Phase",
        capacity=1,
    )


def _simple_graph(nodes: list[Node], channels: list[Channel]) -> Graph:
    return Graph(
        name="malformed",
        function="malformed",
        type_defs=[],
        nodes=nodes,
        channels=channels,
        service_instances={},
    )


def _failed_check_ids(result: dict[str, object]) -> set[str]:
    return {
        str(check["id"])
        for check in result["checks"]  # type: ignore[index]
        if check["status"] == "failed"
    }


class GraphInvariantTests(unittest.TestCase):
    def test_valid_testcpu_graph_passes(self) -> None:
        graph = lower_program(
            parse_program((ROOT / "examples" / "testcpu.trama").read_text(encoding="utf-8")),
            entry="testcpu",
        )

        result = check_graph_invariants(graph, source_file="examples/testcpu.trama")

        self.assertEqual(result["status"], "passed")
        self.assertEqual(result["summary"]["failed"], 0)
        self.assertIn("GRAPH", result["invariant_version"].upper())

    def test_cli_generates_graph_invariant_artifacts_and_report_section(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "testcpu"
            code = main([str(ROOT / "examples" / "testcpu.trama"), "-o", str(out_dir)])

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "graph_invariants.json").read_text(encoding="utf-8"))
            markdown = (out_dir / "graph_invariants.md").read_text(encoding="utf-8")
            report = (out_dir / "report.txt").read_text(encoding="utf-8")

        self.assertEqual(data["status"], "passed")
        self.assertIn("NO_IMPLICIT_FANOUT", {check["id"] for check in data["checks"]})
        self.assertIn("# TRAMA Graph Invariants", markdown)
        self.assertIn("Graph Invariants:", report)
        self.assertIn("graph_invariants.json: generated", report)

    def test_implicit_fanout_fails_with_diagnostic(self) -> None:
        graph = _simple_graph(
            [
                _node("src", "Input", [], ["out"], external_input=True),
                _node("a", "Map", ["in"], ["out"]),
                _node("b", "Map", ["in"], ["out"]),
            ],
            [
                _channel("c0", ("src", "out"), ("a", "in")),
                _channel("c1", ("src", "out"), ("b", "in")),
            ],
        )

        result = check_graph_invariants(graph)

        self.assertEqual(result["status"], "failed")
        self.assertIn("NO_IMPLICIT_FANOUT", _failed_check_ids(result))
        self.assertTrue(
            any("hidden fanout" in item["message"] for item in result["diagnostics"])
        )

    def test_implicit_merge_fails_with_diagnostic(self) -> None:
        graph = _simple_graph(
            [
                _node("a", "Input", [], ["out"], external_input=True),
                _node("b", "Input", [], ["out"], external_input=True),
                _node("sink", "Output", ["in"], [], external_output=True),
            ],
            [
                _channel("c0", ("a", "out"), ("sink", "in")),
                _channel("c1", ("b", "out"), ("sink", "in")),
            ],
        )

        result = check_graph_invariants(graph)

        self.assertEqual(result["status"], "failed")
        self.assertIn("NO_IMPLICIT_MERGE", _failed_check_ids(result))
        self.assertIn("EXPLICIT_ARBITRATION_POINTS", _failed_check_ids(result))

    def test_unbuffered_cycle_fails(self) -> None:
        graph = _simple_graph(
            [
                _node("a", "Map", ["in"], ["out"]),
                _node("b", "Map", ["in"], ["out"]),
            ],
            [
                _channel("c0", ("a", "out"), ("b", "in")),
                _channel("c1", ("b", "out"), ("a", "in")),
            ],
        )

        result = check_graph_invariants(graph)

        self.assertEqual(result["status"], "failed")
        self.assertIn("NO_UNBUFFERED_CYCLE", _failed_check_ids(result))

    def test_service_call_without_ordering_domain_fails(self) -> None:
        graph = Graph(
            name="effect_missing_domain",
            function="effect_missing_domain",
            type_defs=[],
            service_instances={"regs0": "RegFile"},
            nodes=[
                _node("src", "Input", [], ["out"], external_input=True),
                _node(
                    "write",
                    "ServiceCall",
                    ["in"],
                    ["out"],
                    service_id="regs0",
                    service_type="RegFile",
                    method="write",
                    effect_type="Effect<Ack>",
                    input_value_state="committed",
                    requires_value_state="committed",
                    architectural_state=True,
                ),
                _node("out", "Output", ["in"], [], external_output=True),
            ],
            channels=[
                _channel("c0", ("src", "out"), ("write", "in")),
                _channel("c1", ("write", "out"), ("out", "in")),
            ],
        )

        result = check_graph_invariants(graph)

        self.assertEqual(result["status"], "failed")
        self.assertIn("EFFECT_ORDERING_DOMAINS", _failed_check_ids(result))
        self.assertTrue(
            any("ordering_domain" in item["message"] for item in result["diagnostics"])
        )

    def test_speculative_architectural_write_fails(self) -> None:
        graph = Graph(
            name="speculative_write",
            function="speculative_write",
            type_defs=[],
            service_instances={"regs0": "RegFile"},
            nodes=[
                _node("src", "Input", [], ["out"], external_input=True),
                _node(
                    "write",
                    "ServiceCall",
                    ["in"],
                    ["out"],
                    service_id="regs0",
                    service_type="RegFile",
                    method="write",
                    effect_type="Effect<Ack>",
                    ordering_domain="service:regs0",
                    input_value_state="speculative",
                    requires_value_state="committed",
                    architectural_state=True,
                ),
                _node("out", "Output", ["in"], [], external_output=True),
            ],
            channels=[
                _channel("c0", ("src", "out"), ("write", "in")),
                _channel("c1", ("write", "out"), ("out", "in")),
            ],
        )

        result = check_graph_invariants(graph)

        self.assertEqual(result["status"], "failed")
        self.assertIn("SPECULATIVE_TO_COMMITTED_BOUNDARY", _failed_check_ids(result))
        self.assertIn("ARCH_STATE_WRITE_CONSTRAINTS", _failed_check_ids(result))

    def test_artifact_summary_includes_graph_invariants(self) -> None:
        import importlib.util

        path = ROOT / "scripts" / "collect_artifact_summary.py"
        spec = importlib.util.spec_from_file_location("collect_artifact_summary", path)
        self.assertIsNotNone(spec)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        with tempfile.TemporaryDirectory() as tmp:
            build = Path(tmp)
            (build / "testcpu").mkdir(parents=True)
            (build / "testcpu" / "graph_invariants.json").write_text(
                json.dumps(
                    {
                        "status": "passed",
                        "summary": {"total": 10, "passed": 10, "failed": 0},
                    }
                ),
                encoding="utf-8",
            )

            summary = module.collect_summary(build)

        self.assertEqual(summary["graph_invariants"]["status"], "passed")
        self.assertEqual(summary["graph_invariants"]["failed_checks"], 0)


if __name__ == "__main__":
    unittest.main()

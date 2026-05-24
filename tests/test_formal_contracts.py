from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from trama import __version__
from trama.cli import main
from trama.contracts import PRIMITIVE_CONTRACTS, contracts_for_graph
from trama.lower import lower_program
from trama.parser import parse_program
from trama.token_accounting import token_accounting_for_graph


ROOT = Path(__file__).resolve().parents[1]


def _graph(example: str, entry: str | None = None):
    path = ROOT / "examples" / example
    return lower_program(
        parse_program(path.read_text(encoding="utf-8"), filename=str(path)),
        entry=entry,
    )


class FormalContractTests(unittest.TestCase):
    def test_registry_contains_v16_primitives(self) -> None:
        required = {
            "map",
            "filter",
            "fork2",
            "join2",
            "join3",
            "merge2",
            "fifo",
            "buffer",
            "delay",
            "route",
            "arbiter",
            "source",
            "sink",
        }

        self.assertTrue(required.issubset(PRIMITIVE_CONTRACTS))
        for primitive in required:
            contract = PRIMITIVE_CONTRACTS[primitive]
            self.assertTrue(contract.token_rule)
            self.assertTrue(contract.safety)

    def test_contract_generation_for_current_graph(self) -> None:
        graph = _graph("minipipe.trama")

        data = contracts_for_graph(graph, source_file="examples/minipipe.trama")

        self.assertEqual(data["trama_version"], __version__)
        self.assertEqual(data["summary"]["instance_count"], len(graph.nodes))
        primitives = set(data["summary"]["primitives_used"])
        self.assertIn("source", primitives)
        self.assertIn("sink", primitives)
        self.assertIn("function_unit", primitives)
        for instance in data["instances"]:
            self.assertIn("contract", instance)
            self.assertIn("token_rule", instance["contract"])
            self.assertIn("safety", instance["contract"])

    def test_token_accounting_covers_resource_shapes(self) -> None:
        event = token_accounting_for_graph(_graph("event_pipeline.trama"))
        fork = token_accounting_for_graph(_graph("fork.trama"))
        merge = token_accounting_for_graph(_graph("merge.trama"))
        alu = token_accounting_for_graph(_graph("alu.trama", "execute"))

        self.assertGreater(event["summary"]["filtering_instances"], 0)
        self.assertGreater(fork["summary"]["duplicating_instances"], 0)
        self.assertGreater(merge["summary"]["merging_instances"], 0)
        self.assertGreater(alu["summary"]["joining_instances"], 0)

    def test_cli_emits_contract_and_token_accounting_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "event"
            code = main(
                [
                    str(ROOT / "examples" / "event_pipeline.trama"),
                    "-o",
                    str(out_dir),
                ]
            )

            self.assertEqual(code, 0)
            contracts = json.loads((out_dir / "contracts.json").read_text(encoding="utf-8"))
            accounting = json.loads(
                (out_dir / "token_accounting.json").read_text(encoding="utf-8")
            )
            self.assertEqual(contracts["trama_version"], __version__)
            self.assertEqual(accounting["trama_version"], __version__)
            report = (out_dir / "report.txt").read_text(encoding="utf-8")
            self.assertIn("Primitive Formal Contracts:", report)
            self.assertIn("Token Accounting:", report)

    def test_formal_artifacts_are_generated_even_when_sby_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "fork"
            with patch("trama.formal.discover_formal_tools", return_value={}):
                code = main(
                    [
                        str(ROOT / "examples" / "fork.trama"),
                        "--formal",
                        "-o",
                        str(out_dir),
                    ]
                )

            self.assertEqual(code, 0)
            data = json.loads((out_dir / "formal.json").read_text(encoding="utf-8"))
            self.assertEqual(data["status"], "skipped_tool_missing")
            self.assertTrue(data["generated_property_files"])
            self.assertTrue(data["generated_sby_files"])
            self.assertTrue(data["generated_contract_files"])
            self.assertTrue(data["skipped_properties"])
            self.assertTrue(data["unsupported_properties"])
            self.assertTrue((out_dir / "formal" / "fork2_safety.sv").exists())
            self.assertTrue((out_dir / "formal" / "join2_safety.sv").exists())
            self.assertTrue((out_dir / "formal" / "map_safety.sv").exists())
            self.assertNotEqual(data["status"], "passed")


if __name__ == "__main__":
    unittest.main()

from __future__ import annotations

import unittest

from trama.lower import lower_program
from trama.lowering_certificate import certify_linear_lowering
from trama.source_parser import parse_source_program


class LoweringCertificateTests(unittest.TestCase):
    def test_structural_induction_certificate_covers_composed_pipeline(self) -> None:
        source = "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> map(fn x => x + 1) |> filter(fn x => x > 0) |> iterate(count=3, fn=fn x => x + 2) }"
        program = parse_source_program(source)
        certificate = certify_linear_lowering(program, "pipeline")
        self.assertEqual(certificate["status"], "passed")
        self.assertEqual(len(certificate["inductive_steps"]), 3)
        self.assertEqual([rule["node_kind"] for rule in certificate["lowering_rules"]], ["Map", "Filter", "Map", "Map", "Map"])

    def test_certificate_detects_a_mutated_lowering_node(self) -> None:
        source = "fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> { input |> map(fn x => x + 1) }"
        program = parse_source_program(source)
        graph = lower_program(program.legacy_program, entry="pipeline")
        map_node = next(node for node in graph.nodes if node.kind == "Map")
        map_node.kind = "Filter"
        certificate = certify_linear_lowering(program, "pipeline", graph)
        self.assertEqual(certificate["status"], "failed")
        self.assertEqual(certificate["mismatches"][0]["kind"], "node_kind")

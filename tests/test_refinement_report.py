from __future__ import annotations

import unittest

from trama.refinement import check_source_tnet_refinement


class RefinementReportTests(unittest.TestCase):
    def test_randomized_source_tnet_refinement_is_reproducible(self) -> None:
        first = check_source_tnet_refinement(seed=31, cases=30)
        second = check_source_tnet_refinement(seed=31, cases=30)
        self.assertEqual(first, second)
        self.assertEqual(first["status"], "passed")
        self.assertEqual(set(first["operator_histogram"]), {"buffer", "filter", "iterate", "map"})

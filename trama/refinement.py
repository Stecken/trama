from __future__ import annotations

import json
import random
from collections import Counter
from pathlib import Path
from typing import Any

from .lower import lower_program
from .simulator import simulate_tnet
from .source_parser import parse_source_program
from .source_reference import evaluate_source_pipeline


def check_source_tnet_refinement(seed: int = 20260831, cases: int = 200) -> dict[str, Any]:
    rng = random.Random(seed)
    failures: list[dict[str, Any]] = []
    operators: Counter[str] = Counter()
    for case_index in range(cases):
        steps: list[str] = []
        for _ in range(rng.randint(1, 7)):
            choice = rng.choice(("map", "filter", "buffer", "iterate"))
            operators[choice] += 1
            if choice == "map":
                steps.append(f"map(fn x => x + {rng.randint(0, 20)})")
            elif choice == "filter":
                steps.append(f"filter(fn x => x >= {rng.randint(0, 40)})")
            elif choice == "buffer":
                steps.append(f"buffer(depth={rng.randint(1, 4)})")
            else:
                steps.append(f"iterate(count={rng.randint(0, 5)}, fn=fn x => x + {rng.randint(0, 4)})")
        body = "input |> " + " |> ".join(steps)
        source = f"fn pipeline(input: Stream<UInt<32>>) -> Stream<UInt<32>> {{ {body} }}"
        values = [rng.randint(0, 50) for _ in range(rng.randint(0, 16))]
        source_program = parse_source_program(source)
        expected = evaluate_source_pipeline(source_program, "pipeline", values)
        graph = lower_program(source_program.legacy_program, entry="pipeline")
        actual = simulate_tnet(graph, {"input": values}).outputs["output"]
        if actual != expected:
            failures.append({"case": case_index, "source": source, "inputs": values, "source_result": expected, "tnet_result": actual})
    return {
        "status": "passed" if not failures else "failed",
        "claim": "bounded_differential_source_to_tnet_for_pure_linear_core",
        "seed": seed,
        "cases": cases,
        "operator_histogram": dict(sorted(operators.items())),
        "failures": failures,
        "limitations": ["finite randomized evidence is not an unbounded mechanized refinement theorem", "resource statements with fork/route/merge are covered by dedicated deterministic tests rather than this linear generator"],
    }


def write_refinement_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")

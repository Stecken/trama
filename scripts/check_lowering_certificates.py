#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.lowering_certificate import certify_linear_lowering
from trama.source_parser import parse_source_program


PIPELINES = {
    "map_filter_buffer": "input |> map(fn x => x + 1) |> filter(fn x => x > 0) |> buffer(depth=2)",
    "delay": "input |> delay(init=0)",
    "scan": "input |> scan(init=0, fn=fn (s, x) => s + x)",
    "feedback": "input |> feedback(init=0, limit=4, fn=fn (s, x) => s + x)",
    "reduce": "input |> reduce(size=2, fn=fn (a, b) => a + b)",
    "window": "input |> window(size=2)",
    "iterate": "input |> iterate(count=4, fn=fn x => x + 1)",
}


def main() -> int:
    certificates = {}
    for name, body in PIPELINES.items():
        return_type = "Stream<(UInt<32>, UInt<32>)>" if name == "window" else "Stream<UInt<32>>"
        source = f"fn pipeline(input: Stream<UInt<32>>) -> {return_type} {{ {body} }}"
        program = parse_source_program(source)
        certificates[name] = certify_linear_lowering(program, "pipeline")
    status = "passed" if all(item["status"] == "passed" for item in certificates.values()) else "failed"
    report = {
        "schema": 1,
        "status": status,
        "claim": "mechanically_checked_structural_induction_certificates_for_all_linear_finite_lowering_rules",
        "certificates": certificates,
    }
    path = Path("build/lowering_certificates.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(f"lowering certificates: {status} -> {path}")
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

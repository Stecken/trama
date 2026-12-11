#!/usr/bin/env python3
"""Sweep the arrival skew of two requests at each extracted 32-bit merge."""
import argparse
import json
import math
import re
import subprocess
from pathlib import Path

from add_sdf_paths import prepare_routed_models
from collect_openroad_evidence import SDF_DIAGNOSTIC


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--matched", action="store_true", help="use the Nangate45 offer-delay layouts")
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    work = root / "build/openroad"
    cases = []
    suffix = "_matched" if args.matched else ""
    report = work / f"measurements/merge_contention{suffix}.json"
    report.unlink(missing_ok=True)
    designs = ("merge_left_delay", "merge_right_delay", "merge_fair_delay") if args.matched else ("transactional_merge_0", "transactional_merge_1")
    for design in designs:
        directory, sdf = prepare_routed_models(work, design)
        for delay in ("min", "max"):
            image = f"{delay}.vvp"
            subprocess.run(["iverilog", "-g2012", "-gspecify", "-ginterconnect", f"-T{delay}",
                            "-s", "merge_routed_contention_tb", "-o", image, "model_paths.v", "cells.v",
                            root / "tests/rtl/merge_routed_contention_tb.sv"], cwd=directory, check=True)
            for skew in (-2000, -500, -100, -25, 0, 25, 100, 500, 2000):
                run = subprocess.run(["vvp", image, f"+SKEW_PS={skew}"], cwd=directory, text=True,
                                     stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=60)
                log = f"{delay}_skew_{skew}.log"
                (directory / log).write_text(run.stdout, encoding="utf-8")
                diagnostics, omitted = re.subn(r"(?m)^SDF WARNING: [^\n]*: TIMINGCHECK not supported\.$", "", run.stdout)
                if omitted != sdf.count("(TIMINGCHECK") or re.search(SDF_DIAGNOSTIC, diagnostics, re.I):
                    raise ValueError(f"incomplete delay annotation in {directory / log}")
                samples = [tuple(map(int, item)) for item in re.findall(
                    r"(?m)^MERGE_OFFER (\d+) (\d+) ([01]) (\d+)$", run.stdout)]
                passed = (run.returncode == 0 and "MERGE_CONTENTION_PASS" in run.stdout.splitlines()
                          and [(r, i) for r, i, _, _ in samples] == [(r, i) for r in range(32) for i in range(2)])
                case = {"design": design, "sdf_delay": delay, "right_minus_left_ps": skew, "passed": passed,
                        "offers_before_stop": len(samples), "log": log, "unsupported_timingcheck_blocks": omitted}
                if passed:
                    latency = sorted(row[3] for row in samples)
                    case["first_left"] = sum(i == 0 and w == 0 for _, i, w, _ in samples)
                    case["p99_request_to_offer_ps"] = latency[math.ceil(0.99 * len(samples)) - 1]
                else:
                    failure = re.search(r"(?m)^FATAL: .*?:\d+: (.+)$", run.stdout)
                    case["failure"] = failure[1] if failure else "run incomplete"
                cases.append(case)
    report.write_text(json.dumps(cases, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(c['passed'] for c in cases)}/{len(cases)} passed -> {report}")
    return 0 if all(c["passed"] for c in cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())

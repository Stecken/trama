#!/usr/bin/env python3
"""Measure placement-seed variation on the same two synthesized ECP5 netlists."""
import json
import statistics
import subprocess
from pathlib import Path


def main() -> None:
    root = Path("build/program_pair_ecp5")
    report = root / "seed_sweep.json"
    report.unlink(missing_ok=True)
    if not json.loads((root / "report.json").read_text())["passed"]:
        raise ValueError("the mapped pair must match the workload before measuring placement")
    samples = {}
    for variant in ("request", "baseline"):
        directory = root / variant
        points = []
        for seed in range(1, 6):
            route = directory / "route.json"
            if seed != 1:
                route = directory / f"seed_{seed}.json"
                subprocess.run(["nextpnr-ecp5", "--85k", "--package", "CABGA381", "--speed", "6",
                                "--freq", "12", "--seed", str(seed), "--lpf-allow-unconstrained",
                                "--json", str(directory / "core.json"), "--report", str(route),
                                "--log", str(directory / f"seed_{seed}.log"), "--quiet"], check=True)
            clocks = json.loads(route.read_text())["fmax"]
            if len(clocks) != 1:
                raise ValueError(f"expected one reported execution clock in {route}: {clocks}")
            clock, timing = next(iter(clocks.items()))
            if timing["constraint"] != 12 or timing["achieved"] < 12:
                raise ValueError(f"12 MHz requirement failed in {route}")
            points.append({"seed": seed, "clock": clock, "achieved_mhz": timing["achieved"]})
        rates = [p["achieved_mhz"] for p in points]
        samples[variant] = {"runs": points, "median_mhz": statistics.median(rates),
                            "min_mhz": min(rates), "max_mhz": max(rates)}
    report.write_text(json.dumps(samples, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    main()

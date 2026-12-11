#!/usr/bin/env python3
"""Check the generated fork/merge circuits by exact BDD reachability."""
import json
import re
import subprocess
from pathlib import Path


def main() -> int:
    report = Path("build/fork_merge_reachability.json")
    report.unlink(missing_ok=True)
    subprocess.run(["sby", "-f", "--prefix", "build/fork_merge", "formal/fork_merge.sby"], check=True)
    results = {}
    for policy in ("fair", "left", "right"):
        directory = Path(f"build/fork_merge_model_{policy}")
        model = directory / "model/design_aiger.aig"
        with model.open("rb") as stream:
            header = stream.readline().decode("ascii").split()
        # Only bad-state outputs may enter the error miter. There are five
        # assertions, no environmental constraints and no liveness outputs.
        if header[0] != "aig" or int(header[4]) != 0 or list(map(int, header[6:])) != [5, 0, 0, 0]:
            raise ValueError(f"unexpected AIGER properties for {policy}: {header}")
        command = ["yosys-abc", "-c", "read_aiger model/design_aiger.aig; orpos; reach -B 1000000 -T 120"]
        run = subprocess.run(command, cwd=directory, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        (directory / "reach.log").write_text(run.stdout, encoding="utf-8")
        proof = re.search(r"^The miter is proved unreachable after (\d+) iterations\.", run.stdout, re.M)
        results[policy] = {"passed": run.returncode == 0 and proof is not None,
                           "iterations": int(proof[1]) if proof else None, "log": str(directory / "reach.log")}
        print(policy, run.stdout, flush=True)
    report.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    return 0 if all(row["passed"] for row in results.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())

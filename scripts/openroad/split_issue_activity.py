#!/usr/bin/env python3
from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path("build/openroad/activity")
WINDOW_COUNT = 4


def split_capture(source: Path, destination: Path, duration_ps: int) -> None:
    if duration_ps % WINDOW_COUNT:
        raise ValueError("capture duration must divide evenly among the power windows")
    width = duration_ps // WINDOW_COUNT
    with source.open(encoding="ascii") as stream:
        header = []
        for line in stream:
            header.append(line)
            if line.startswith("$enddefinitions"):
                break
        declaration = "".join(header)
        if not header or not header[-1].startswith("$enddefinitions") or not re.search(r"\$timescale\s+1ps\s+\$end", declaration):
            raise ValueError(f"unexpected VCD declaration in {source}")

        state: dict[str, str] = {}
        index, time = 0, -1
        destination.mkdir(parents=True, exist_ok=True)
        output = (destination / f"window_{index}.vcd").open("w", encoding="ascii", newline="\n")
        try:
            output.write(declaration)
            for line in stream:
                if line.startswith("#"):
                    time = int(line[1:])
                    if time > duration_ps:
                        raise ValueError(f"capture exceeds the declared duration in {source}")
                    while index + 1 < WINDOW_COUNT and time >= width * (index + 1):
                        output.write(f"#{width}\n")
                        output.close()
                        index += 1
                        output = (destination / f"window_{index}.vcd").open("w", encoding="ascii", newline="\n")
                        output.write(declaration)
                        output.write("#0\n$dumpvars\n")
                        output.writelines(state.values())
                        output.write("$end\n")
                    output.write(f"#{time - index * width}\n")
                else:
                    if line[0] in "01xXzZ":
                        state[line[1:].strip()] = line
                    elif line[0] in "bBrR":
                        state[line.split()[-1]] = line
                    output.write(line)
            if index != WINDOW_COUNT - 1 or time != duration_ps:
                raise ValueError(f"capture was incomplete in {source}")
        finally:
            output.close()
    (destination / "capture.json").write_text(
        json.dumps({"windows": WINDOW_COUNT, "duration_ns": width / 1000}) + "\n", encoding="utf-8",
    )


def main() -> int:
    for variant in ("request", "baseline"):
        for profile in ("dense", "sparse", "burst"):
            directory = ROOT / variant / profile
            simulation = (directory / "simulation.log").read_text(encoding="utf-8")
            match = re.search(r"(?m)^ASIC_ISSUE_PASS retired=\d+ cycles=(\d+) period_ns=(\d+)", simulation)
            if match is None:
                raise ValueError(f"successful workload capture required in {directory}")
            split_capture(
                directory / "activity_normalized.vcd", directory / "windows", int(match[1]) * int(match[2]) * 1000,
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

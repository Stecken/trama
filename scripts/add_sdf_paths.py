#!/usr/bin/env python3
"""Add the combinational path declarations required by an extracted SDF."""

from __future__ import annotations

import argparse
import re
from collections import defaultdict
from pathlib import Path


def add_paths(models: str, sdf: str) -> str:
    paths = defaultdict(set)
    cell = None
    condition = ""
    for line in sdf.splitlines():
        if match := re.match(r'^\s*\(CELLTYPE "(\w+)"\)', line):
            cell, condition = match[1], ""
        elif match := re.match(r"^\s*\(COND (.+)$", line):
            condition = match[1]
        elif match := re.match(r"^\s*\(IOPATH (\w+) (\w+) ", line):
            paths[cell].add((condition, match[1], match[2]))
            condition = ""

    expected = len(re.findall(r"\(IOPATH\b", sdf))
    recognized = len(re.findall(r"(?m)^\s*\(IOPATH \w+ \w+ ", sdf))
    if expected == 0 or recognized != expected:
        raise ValueError("SDF contains unsupported or missing combinational cell path syntax")

    added = set()

    def append_specify(match: re.Match[str]) -> str:
        name, model = match.groups()
        if name not in paths:
            return match[0]
        added.add(name)
        declarations = []
        for condition, source, destination in sorted(paths[name]):
            guard = f"if ({condition}) " if condition else ""
            declarations.append(f"    {guard}({source} *> {destination}) = (0, 0);")
        return model + "  specify\n" + "\n".join(declarations) + "\n  endspecify\nendmodule"

    result = re.sub(r"(?ms)^(?=(?:module\s+(\w+)\b))(module .*?)^endmodule\b", append_specify, models)
    if added != set(paths):
        raise ValueError(f"no functional model for SDF cells {sorted(set(paths) - added)}")
    return "`timescale 1ns/1ps\n" + result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(add_paths(args.models.read_text(encoding="utf-8"), args.sdf.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()

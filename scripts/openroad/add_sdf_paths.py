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


def simple_instance_names(netlist: str, sdf: str) -> tuple[str, str]:
    # Icarus resolves SDF interconnect endpoints by hierarchical name. Give
    # escaped generate-block cell instances simple names in both artifacts.
    cells = {}

    def rename(match: re.Match[str]) -> str:
        new = f"trama_sdf_cell_{len(cells)}"
        old = match[2]
        if new in netlist or old in cells:
            raise ValueError(f"ambiguous cell alias {old}")
        cells[old] = new
        return f"{match[1]}{new} ("

    netlist = re.sub(r"(?m)^(\s*\w+\s+)\\(\S+)\s+\(", rename, netlist)
    for old, new in cells.items():
        escaped = "".join(c if c.isalnum() or c == "_" else "\\" + c for c in old)
        if sdf.count(f"(INSTANCE {escaped})") != 1:
            raise ValueError(f"missing or repeated SDF cell {old}")
        sdf = re.sub(r"(?<=[ (])" + re.escape(escaped) + r"(?=[/) ])", new, sdf)
    return netlist, sdf


def prepare_routed_models(work: Path, design: str) -> tuple[Path, str]:
    directory = work / "measurements" / design
    raw_sdf = (directory / "routed.sdf").read_text(encoding="utf-8")
    source = work / "results/nangate45" / design / "base/6_final.v"
    netlist, sdf = simple_instance_names(source.read_text(encoding="utf-8"), raw_sdf)
    (directory / "annotated.sdf").write_bytes(sdf.encode("ascii"))
    (directory / "cells.v").write_text(netlist, encoding="utf-8")
    models = (work / "nangate_models.v").read_text(encoding="utf-8")
    (directory / "model_paths.v").write_text(add_paths(models, sdf), encoding="utf-8")
    return directory, sdf


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("models", type=Path)
    parser.add_argument("sdf", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(add_paths(args.models.read_text(encoding="utf-8"), args.sdf.read_text(encoding="utf-8")), encoding="utf-8")


if __name__ == "__main__":
    main()

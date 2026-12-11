#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def parse_stats(text: str) -> dict[str, object]:
    fields = {}
    for key, label in (("wires", "wires"), ("wire_bits", "wire bits"), ("cells", "cells")):
        field = re.escape(label)
        match = re.search(rf"^[ \t]*(?:(?:Number of )?{field}:[ \t]*(\d+)|(\d+)[ \t]+{field})[ \t]*$",
                          text, re.MULTILINE | re.IGNORECASE)
        fields[key] = int(match.group(1) or match.group(2)) if match else None
    cell_types = {
        name: int(count)
        for name, count in re.findall(r"^\s*(\$\S+)\s+(\d+)\s*$", text, re.MULTILINE)
    }
    cell_types.update({
        name: int(count)
        for count, name in re.findall(r"^[ \t]*(\d+)[ \t]+(\$\S+)[ \t]*$", text, re.MULTILINE)
    })
    status = "parsed" if all(value is not None for value in fields.values()) else "incomplete"
    return {"status": status, "module": "trama_sync_testcpu", **fields, "cell_types": cell_types}


def main() -> int:
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    result = parse_stats(source.read_text(encoding="utf-8"))
    target.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0 if result["status"] == "parsed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

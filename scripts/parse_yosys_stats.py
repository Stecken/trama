#!/usr/bin/env python3
from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def parse_stats(text: str) -> dict[str, object]:
    fields = {}
    for key, label in (("wires", "wires"), ("wire_bits", "wire bits"), ("cells", "cells")):
        match = re.search(rf"^\s*(?:Number of )?{re.escape(label)}:\s*(\d+)\s*$", text, re.MULTILINE)
        fields[key] = int(match.group(1)) if match else None
    cell_types = {
        name: int(count)
        for name, count in re.findall(r"^\s*(\$\S+)\s+(\d+)\s*$", text, re.MULTILINE)
    }
    return {"status": "parsed", "module": "trama_sync_testcpu", **fields, "cell_types": cell_types}


def main() -> int:
    source = Path(sys.argv[1])
    target = Path(sys.argv[2])
    target.write_text(json.dumps(parse_stats(source.read_text(encoding="utf-8")), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

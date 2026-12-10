#!/usr/bin/env python3
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.marked_progress import certify_marked_progress
from trama.model import Channel, Graph, Node, PortRef


def main() -> int:
    graph = Graph(
        "feedback_ring", "feedback_ring", [],
        [Node("map", "Map", "map", ["in"], ["out"]),
         Node("buffer", "Buffer", "buffer", ["in"], ["out"], {"depth": 1})],
        [Channel("forward", PortRef("map", "out"), PortRef("buffer", "in"), "UInt<8>", "BundledData4Phase", 1),
         Channel("return", PortRef("buffer", "out"), PortRef("map", "in"), "UInt<8>", "BundledData4Phase", 1)],
    )
    positive = certify_marked_progress(graph, {"forward": 1})
    negative = certify_marked_progress(graph, {})
    passed = positive["status"] == "proven" and negative["status"] == "blocked"
    path = Path("build/marked_progress.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"status": "passed" if passed else "failed", "one_token_ring": positive,
                                "empty_ring": negative}, indent=2) + "\n", encoding="utf-8")
    print(f"Marked-graph progress: {'passed' if passed else 'failed'} -> {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())

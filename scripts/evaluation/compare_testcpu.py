#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from trama.evaluation_comparison import write_testcpu_comparison


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the auditable TestCPU comparison matrix")
    parser.add_argument("--build-dir", default="build")
    args = parser.parse_args()
    json_path, markdown_path = write_testcpu_comparison(Path(args.build_dir))
    print(f"comparison JSON: {json_path}")
    print(f"comparison Markdown: {markdown_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""Normalize the capture interval and omit the simulator's final unknown values."""

import sys


offset = None
for line in sys.stdin:
    if line.startswith("#"):
        tick = int(line[1:])
        if offset is None:
            offset = tick
        line = f"#{tick - offset}\n"
    if line.strip() == "$dumpoff":
        break
    sys.stdout.write(line)

if offset is None:
    sys.exit("no VCD timestamps found")

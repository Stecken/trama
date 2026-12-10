#!/usr/bin/env python3
"""Keep IceStorm's net/reg declarations using a Verilog non-ANSI port list."""

import re
import sys


def main() -> int:
    found = False
    for line in sys.stdin:
        header = re.fullmatch(r"(module\s+\w+)\s*\(([^;]+)\);\s*", line)
        if header is None:
            sys.stdout.write(line)
            continue
        module, ports = header.groups()
        declarations = [port.strip() for port in ports.split(",")]
        names = [declaration.split()[-1] for declaration in declarations]
        # Escaped identifiers end at whitespace, including inside the list.
        print(f"{module} (" + ", ".join(name + " " if name.startswith("\\") else name for name in names) + ");")
        for declaration in declarations:
            print(f"{declaration};" if "\\" not in declaration else f"{declaration} ;")
        found = True
    if not found:
        print("missing IceStorm Verilog module header", file=sys.stderr)
    return 0 if found else 1


if __name__ == "__main__":
    raise SystemExit(main())

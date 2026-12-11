from __future__ import annotations

import re

from .diagnostics import ParseError


def strip_line_comments(source: str) -> str:
    lines = []
    for line in source.splitlines():
        comment = line.find("//")
        if comment != -1:
            line = line[:comment]
        lines.append(line)
    return "\n".join(lines)


def find_matching(source: str, start: int, opener: str, closer: str) -> int:
    if start >= len(source) or source[start] != opener:
        raise ParseError(f"expected {opener!r} at offset {start}")

    depth = 0
    for pos in range(start, len(source)):
        char = source[pos]
        if char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                return pos
    raise ParseError(f"unclosed {opener!r} starting at offset {start}")


def split_top_level(text: str, delimiter: str, *, type_arguments: bool = True) -> list[str]:
    parts: list[str] = []
    start = 0
    paren = brace = bracket = angle = 0
    index = 0

    while index < len(text):
        char = text[index]
        if char == "(":
            paren += 1
        elif char == ")":
            paren -= 1
        elif char == "{":
            brace += 1
        elif char == "}":
            brace -= 1
        elif char == "[":
            bracket += 1
        elif char == "]":
            bracket -= 1
        elif type_arguments and char == "<":
            angle += 1
        elif char == ">" and angle > 0:
            angle -= 1

        if (
            text.startswith(delimiter, index)
            and paren == 0
            and brace == 0
            and bracket == 0
            and angle == 0
        ):
            parts.append(text[start:index].strip())
            index += len(delimiter)
            start = index
            continue
        index += 1

    parts.append(text[start:].strip())
    return [part for part in parts if part]


def split_pipeline(text: str) -> list[str]:
    return split_top_level(text, "|>", type_arguments=False)


def parse_call(expr: str) -> tuple[str, list[str]] | None:
    expr = expr.strip()
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)", expr, re.S)
    if not match:
        return None
    name = match.group(1)
    args_text = match.group(2)
    return name, split_top_level(args_text, ",", type_arguments=False)


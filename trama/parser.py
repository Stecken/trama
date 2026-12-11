from __future__ import annotations

import re

from .diagnostics import ParseError
from .model import FunctionDef, Param, Program, TypeDef
from .parser_utils import find_matching, split_top_level, strip_line_comments


DECL_RE = re.compile(r"(?m)^\s*(type|fn)\s+([A-Za-z_][A-Za-z0-9_]*)")


def parse_program(source: str, filename: str = "<memory>") -> Program:
    clean = strip_line_comments(source)
    types = _parse_types(clean)
    functions = _parse_functions(clean)
    return Program(filename=filename, types=types, functions={fn.name: fn for fn in functions})


def _parse_types(source: str) -> list[TypeDef]:
    types: list[TypeDef] = []
    for match in re.finditer(r"(?m)^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\s*=", source):
        name = match.group(1)
        pos = _skip_ws(source, match.end())
        if pos >= len(source):
            raise ParseError(f"type {name}: missing definition")

        if source[pos] == "{":
            end = find_matching(source, pos, "{", "}")
            raw = source[pos : end + 1]
            types.append(TypeDef(name=name, kind="record", fields=_parse_record_fields(raw), raw=raw))
            continue

        end = _next_declaration_or_eof(source, pos)
        raw = source[pos:end]
        if raw.strip().startswith("|"):
            cases = [case.strip() for case in raw.strip()[1:].split("|")]
            if any(not re.fullmatch(r"[A-Za-z_]\w*", case) for case in cases):
                raise ParseError(f"type {name}: enum cases must be bare tags; payload variants are unsupported")
            types.append(TypeDef(name=name, kind="enum", cases=cases, raw=raw.strip()))
        else:
            types.append(TypeDef(name=name, kind="alias", raw=raw.strip()))
    return types


def _parse_record_fields(raw: str) -> dict[str, str]:
    inner = raw.strip()[1:-1]
    fields: dict[str, str] = {}
    parts = split_top_level(inner.replace("\n", ","), ",")
    for part in parts:
        if not part.strip():
            continue
        if ":" not in part:
            continue
        name, type_name = part.split(":", 1)
        fields[name.strip()] = type_name.strip().rstrip(",")
    return fields


def _parse_functions(source: str) -> list[FunctionDef]:
    functions: list[FunctionDef] = []
    pos = 0
    while True:
        match = re.search(r"\bfn\s+([A-Za-z_][A-Za-z0-9_]*)\s*\(", source[pos:])
        if not match:
            break
        start = pos + match.start()
        name = match.group(1)
        params_open = pos + match.end() - 1
        params_close = find_matching(source, params_open, "(", ")")
        params_text = source[params_open + 1 : params_close]

        after_params = _skip_ws(source, params_close + 1)
        if not source.startswith("->", after_params):
            raise ParseError(f"function {name}: expected -> after parameter list")

        body_open = source.find("{", after_params)
        if body_open == -1:
            raise ParseError(f"function {name}: missing body")
        header_tail = source[after_params + 2 : body_open].strip()
        is_pure = bool(re.search(r"\bpure\b", header_tail))
        return_type = re.sub(r"\bpure\b", "", header_tail).strip()
        if not return_type:
            raise ParseError(f"function {name}: missing return type")

        body_close = find_matching(source, body_open, "{", "}")
        body = source[body_open + 1 : body_close]
        functions.append(
            FunctionDef(
                name=name,
                params=_parse_params(params_text),
                return_type=return_type,
                is_pure=is_pure,
                body=body,
                source_span=(start, body_close + 1),
            )
        )
        pos = body_close + 1
    return functions


def _parse_params(params_text: str) -> list[Param]:
    params: list[Param] = []
    if not params_text.strip():
        return params
    for part in split_top_level(params_text, ","):
        if not part.strip():
            continue
        if ":" not in part:
            raise ParseError(f"invalid parameter: {part.strip()}")
        name, type_name = part.split(":", 1)
        params.append(Param(name=name.strip(), type=type_name.strip()))
    return params


def _next_declaration_or_eof(source: str, pos: int) -> int:
    match = DECL_RE.search(source, pos)
    return match.start() if match else len(source)


def _skip_ws(source: str, pos: int) -> int:
    while pos < len(source) and source[pos].isspace():
        pos += 1
    return pos


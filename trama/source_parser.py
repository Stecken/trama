from __future__ import annotations

import re

from .ast import (
    BinaryOp,
    CallExpr,
    Expression,
    FunctionDecl,
    IfExpr,
    LambdaExpr,
    MatchExpr,
    Parameter,
    PipelineExpr,
    SourceLocation,
    SourceProgram,
    TypeDecl,
    TypeRef,
)
from .diagnostics import ParseError
from .model import FunctionDef, TypeDef
from .parser import parse_program
from .parser_utils import parse_call, split_pipeline, split_top_level


def parse_source_program(source: str, filename: str = "<memory>") -> SourceProgram:
    legacy = parse_program(source, filename=filename)
    types = [_convert_type(type_def, filename) for type_def in legacy.types]
    functions = {
        function.name: _convert_function(function, filename)
        for function in legacy.functions.values()
    }
    return SourceProgram(
        filename=filename,
        types=types,
        functions=functions,
        legacy_program=legacy,
    )


def parse_type_ref(text: str, filename: str = "<memory>") -> TypeRef:
    text = text.strip()
    if not text:
        raise ParseError("expected type reference")
    if text.startswith("(") and text.endswith(")"):
        parts = split_top_level(text[1:-1], ",")
        if not parts:
            raise ParseError(f"tuple type requires at least one element: {text}")
        rendered = ", ".join(parse_type_ref(part, filename).render() for part in parts)
        return TypeRef(f"({rendered})", location=SourceLocation(filename))
    if "<" not in text:
        return TypeRef(text, location=SourceLocation(filename))
    if not text.endswith(">"):
        raise ParseError(f"malformed type reference: {text}")
    name, rest = text.split("<", 1)
    inner = rest[:-1]
    args = tuple(parse_type_ref(part, filename) for part in split_top_level(inner, ","))
    return TypeRef(name.strip(), args=args, location=SourceLocation(filename))


def parse_expression(text: str, filename: str = "<memory>") -> Expression:
    raw = text.strip()
    if not raw:
        return Expression(raw="", kind="empty", location=SourceLocation(filename))

    pipeline_parts = split_pipeline(raw)
    if len(pipeline_parts) > 1:
        return PipelineExpr(
            raw=raw,
            kind="pipeline",
            location=SourceLocation(filename),
            source=parse_expression(pipeline_parts[0], filename),
            steps=tuple(parse_expression(part, filename) for part in pipeline_parts[1:]),
        )

    if raw.startswith("if "):
        return IfExpr(
            raw=raw,
            kind="if",
            location=SourceLocation(filename),
            condition=Expression(raw=_extract_if_condition(raw), kind="raw"),
        )

    if raw.startswith("match "):
        return MatchExpr(
            raw=raw,
            kind="match",
            location=SourceLocation(filename),
            subject=Expression(raw=_extract_match_subject(raw), kind="name"),
        )

    lambda_match = re.fullmatch(r"fn\s+(.+?)\s*=>\s*(.+)", raw, re.S)
    if lambda_match:
        params_text, body_text = lambda_match.groups()
        normalized_params = params_text.strip()
        if normalized_params.startswith("(") and normalized_params.endswith(")"):
            normalized_params = normalized_params[1:-1]
        params = tuple(
            part.strip()
            for part in split_top_level(normalized_params, ",")
            if part.strip()
        )
        return LambdaExpr(
            raw=raw,
            kind="lambda",
            location=SourceLocation(filename),
            params=params,
            body=parse_expression(body_text, filename),
        )

    binary = _parse_binary(raw, filename)
    if binary is not None:
        return binary

    call = parse_call(raw)
    if call is not None:
        name, args = call
        return CallExpr(
            raw=raw,
            kind="call",
            location=SourceLocation(filename),
            callee=name,
            args=tuple(parse_expression(arg, filename) for arg in args),
        )

    return Expression(
        raw=raw,
        kind="name" if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", raw) else "raw",
        location=SourceLocation(filename),
    )


def _convert_type(type_def: TypeDef, filename: str) -> TypeDecl:
    if type_def.kind == "record":
        return TypeDecl(
            name=type_def.name,
            kind="record",
            fields={
                name: parse_type_ref(type_name, filename)
                for name, type_name in type_def.fields.items()
            },
            raw=type_def.raw,
            location=SourceLocation(filename),
        )
    if type_def.kind == "enum":
        return TypeDecl(
            name=type_def.name,
            kind="enum",
            cases=list(type_def.cases),
            raw=type_def.raw,
            location=SourceLocation(filename),
        )
    return TypeDecl(
        name=type_def.name,
        kind="alias",
        alias=parse_type_ref(type_def.raw, filename) if type_def.raw else None,
        raw=type_def.raw,
        location=SourceLocation(filename),
    )


def _convert_function(function: FunctionDef, filename: str) -> FunctionDecl:
    return FunctionDecl(
        name=function.name,
        params=[
            Parameter(param.name, parse_type_ref(param.type, filename), SourceLocation(filename))
            for param in function.params
        ],
        return_type=parse_type_ref(function.return_type, filename),
        is_pure=function.is_pure,
        body=parse_expression(function.body, filename),
        raw_body=function.body,
        location=SourceLocation(filename),
    )


def _parse_binary(raw: str, filename: str) -> BinaryOp | None:
    for op in ("!=", "==", ">=", "<=", "&&", "||", "+", "-", "*", "&", "|", ">", "<"):
        parts = split_top_level(raw, op, type_arguments=False)
        if len(parts) == 2 and all(part.strip() for part in parts):
            return BinaryOp(
                raw=raw,
                kind="binary",
                location=SourceLocation(filename),
                op=op,
                left=parse_expression(parts[0], filename),
                right=parse_expression(parts[1], filename),
            )
    return None


def _extract_if_condition(raw: str) -> str:
    match = re.match(r"if\s+(.+?)\s*\{", raw, re.S)
    return match.group(1).strip() if match else ""


def _extract_match_subject(raw: str) -> str:
    match = re.match(r"match\s+(.+?)\s*\{", raw, re.S)
    return match.group(1).strip() if match else ""

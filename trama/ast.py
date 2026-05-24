from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from .model import Program


PARSER_VERSION = "source-parser.v1.7"


@dataclass(frozen=True)
class SourceLocation:
    filename: str
    line: int = 1
    column: int = 1


@dataclass(frozen=True)
class TypeRef:
    name: str
    args: tuple["TypeRef", ...] = ()
    location: SourceLocation | None = None

    def render(self) -> str:
        if not self.args:
            return self.name
        return f"{self.name}<" + ", ".join(arg.render() for arg in self.args) + ">"


@dataclass(frozen=True)
class Parameter:
    name: str
    type_ref: TypeRef
    location: SourceLocation | None = None


@dataclass(frozen=True)
class TypeDecl:
    name: str
    kind: str
    fields: dict[str, TypeRef] = field(default_factory=dict)
    cases: list[str] = field(default_factory=list)
    alias: TypeRef | None = None
    raw: str = ""
    location: SourceLocation | None = None


@dataclass(frozen=True)
class Expression:
    raw: str
    kind: str = "raw"
    location: SourceLocation | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class PipelineExpr(Expression):
    source: Expression = field(default_factory=lambda: Expression(raw=""))
    steps: tuple[Expression, ...] = ()


@dataclass(frozen=True)
class CallExpr(Expression):
    callee: str = ""
    args: tuple[Expression, ...] = ()


@dataclass(frozen=True)
class LambdaExpr(Expression):
    params: tuple[str, ...] = ()
    body: Expression = field(default_factory=lambda: Expression(raw=""))


@dataclass(frozen=True)
class BinaryOp(Expression):
    op: str = ""
    left: Expression = field(default_factory=lambda: Expression(raw=""))
    right: Expression = field(default_factory=lambda: Expression(raw=""))


@dataclass(frozen=True)
class IfExpr(Expression):
    condition: Expression = field(default_factory=lambda: Expression(raw=""))


@dataclass(frozen=True)
class MatchExpr(Expression):
    subject: Expression = field(default_factory=lambda: Expression(raw=""))


@dataclass(frozen=True)
class FunctionDecl:
    name: str
    params: list[Parameter]
    return_type: TypeRef
    is_pure: bool
    body: Expression
    raw_body: str
    location: SourceLocation | None = None


@dataclass(frozen=True)
class SourceProgram:
    filename: str
    types: list[TypeDecl]
    functions: dict[str, FunctionDecl]
    legacy_program: Program
    parser_version: str = PARSER_VERSION

    def declarations_summary(self) -> dict[str, Any]:
        return {
            "types": [
                {
                    "name": type_decl.name,
                    "kind": type_decl.kind,
                    "fields": {name: field_type.render() for name, field_type in type_decl.fields.items()},
                    "cases": list(type_decl.cases),
                    "alias": type_decl.alias.render() if type_decl.alias else None,
                }
                for type_decl in self.types
            ],
            "functions": [
                {
                    "name": function.name,
                    "params": [
                        {"name": param.name, "type": param.type_ref.render()}
                        for param in function.params
                    ],
                    "return_type": function.return_type.render(),
                    "pure": function.is_pure,
                    "body_kind": function.body.kind,
                }
                for function in self.functions.values()
            ],
        }

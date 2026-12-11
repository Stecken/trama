from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .ast import CallExpr, FunctionDecl, PipelineExpr, SourceProgram, TypeRef
from .diagnostics import TramaError
from .lower import is_stream_type, stream_payload
from .parser_utils import parse_call, split_top_level
from .resource_types import SERVICE_TYPES, is_identity, resource_kinds
from .source_parser import parse_type_ref


TYPECHECKER_VERSION = "source-typechecker.v2.1"


class TypeCheckError(TramaError):
    def __init__(
        self,
        message: str,
        *,
        filename: str = "<memory>",
        line: int = 1,
        column: int = 1,
        code: str = "E_TYPE",
        hint: str | None = None,
    ):
        self.filename = filename
        self.line = line
        self.column = column
        self.code = code
        self.hint = hint
        suffix = f" Hint: {hint}" if hint else ""
        super().__init__(f"{filename}:{line}:{column}: {code}: {message}{suffix}")


@dataclass
class TypeCheckResult:
    status: str = "passed"
    errors: list[dict[str, Any]] = field(default_factory=list)
    unsupported_features: list[str] = field(default_factory=list)
    streams: dict[str, str] = field(default_factory=dict)
    entry: str | None = None
    version: str = TYPECHECKER_VERSION

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "errors": self.errors,
            "unsupported_features": self.unsupported_features,
            "streams": self.streams,
            "entry": self.entry,
            "version": self.version,
        }


BUILTIN_TYPES = {
    "Ack",
    "Bool",
    "Counter",
    "DecodedInstr",
    "ExecResult",
    "Instr",
    "MemoryService",
    "Operands",
    "RegFile",
    "RegId",
    "Unit",
}


def typecheck_source_program(
    program: SourceProgram,
    *,
    entry: str | None = None,
) -> TypeCheckResult:
    checker = SourceTypeChecker(program)
    return checker.check(entry=entry)


def write_source_report_json(path: Path, report: dict[str, Any]) -> None:
    path.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def source_report(
    program: SourceProgram,
    typecheck: TypeCheckResult,
    *,
    source_files: list[str],
    lowering_status: str,
    eda_backend: str | None,
    wsl_distro: str | None,
) -> dict[str, Any]:
    declarations = program.declarations_summary()
    return {
        "source_language": "trama",
        "source_files": source_files,
        "parser_version": program.parser_version,
        "typechecker_version": typecheck.version,
        "typecheck_status": typecheck.status,
        "lowering_status": lowering_status,
        "eda_backend": eda_backend or "auto",
        "wsl_distro": wsl_distro,
        "parsed_declarations": declarations,
        "functions": declarations["functions"],
        "streams": typecheck.streams,
        "unsupported_features": typecheck.unsupported_features,
        "typecheck": typecheck.to_dict(),
    }


class SourceTypeChecker:
    def __init__(self, program: SourceProgram):
        self.program = program
        self.type_names = set(BUILTIN_TYPES)
        self.type_names.update(type_decl.name for type_decl in program.types)

    def check(self, *, entry: str | None = None) -> TypeCheckResult:
        self._check_type_declarations()
        self._check_function_signatures()
        selected_entry = self._select_entry(entry)
        streams = self._check_stream_function(selected_entry)
        unsupported = self._unsupported_features()
        return TypeCheckResult(
            status="passed",
            unsupported_features=unsupported,
            streams=streams,
            entry=selected_entry.name,
        )

    def _check_type_declarations(self) -> None:
        for type_decl in self.program.types:
            if type_decl.kind == "record":
                for field_type in type_decl.fields.values():
                    self._require_known_type(field_type)
            elif type_decl.kind == "alias" and type_decl.alias is not None:
                self._require_known_type(type_decl.alias)

    def _check_function_signatures(self) -> None:
        for function in self.program.functions.values():
            for param in function.params:
                self._require_known_type(param.type_ref)
            self._require_known_type(function.return_type)
            if function.is_pure and _contains_effectful_call(function.raw_body):
                self._error(
                    f"pure function {function.name} cannot call an effectful service",
                    code="E_PURE_EFFECT",
                    hint="Use map_effect in a stream pipeline for service calls.",
                )

    def _select_entry(self, entry: str | None) -> FunctionDecl:
        if entry:
            if entry not in self.program.functions:
                self._error(f"unknown entry function {entry}", code="E_UNKNOWN_ENTRY")
            return self.program.functions[entry]
        candidates = [
            function
            for function in self.program.functions.values()
            if not function.is_pure and _is_stream_ref(function.return_type)
        ]
        if not candidates:
            self._error("no stream-returning entry function found", code="E_NO_ENTRY")
        return candidates[-1]

    def _check_stream_function(self, function: FunctionDecl) -> dict[str, str]:
        env: dict[str, str] = {}
        self._stream_uses: dict[str, int] = {}
        service_env: dict[str, str] = {}
        for param in function.params:
            rendered = param.type_ref.render()
            if _is_stream_ref(param.type_ref):
                env[param.name] = _stream_payload_ref(param.type_ref).render()
                if resource_kinds(env[param.name], self.program.legacy_program.types) & SERVICE_TYPES:
                    self._error("service handles cannot travel in a stream", code="E_RESOURCE")
                self._register_stream(param.name)
            elif rendered in {"Counter", "RegFile", "MemoryService"}:
                service_env[param.name] = rendered
        if "regs0" in function.raw_body:
            service_env.setdefault("regs0", "RegFile")
        if "mem0" in function.raw_body:
            service_env.setdefault("mem0", "MemoryService")
        if not _is_stream_ref(function.return_type):
            self._error(
                f"entry {function.name} must return Stream<T>",
                code="E_ENTRY_RETURN",
            )
        output_payload = self._infer_stream_expr(function.raw_body, env, service_env)
        unused = sorted(name for name, count in self._stream_uses.items() if count == 0)
        if unused:
            self._error(
                f"linear stream value is not consumed: {unused[0]}",
                code="E_LINEAR_UNUSED",
                hint="Return it, pass it to an operator, or consume it with drop(...).",
            )
        expected = _stream_payload_ref(function.return_type).render()
        if not _compatible_stream_payload(output_payload, expected):
            self._error(
                f"stream return type mismatch: expected Stream<{expected}>, found Stream<{output_payload}>",
                code="E_STREAM_TYPE",
            )
        return {name: f"Stream<{payload}>" for name, payload in env.items()} | {
            "return": f"Stream<{expected}>"
        }

    def _infer_stream_expr(
        self,
        text: str,
        env: dict[str, str],
        service_env: dict[str, str],
    ) -> str:
        expression = _normalize_body(text)
        statements = _split_statements(expression)
        local_env = dict(env)
        for statement in statements[:-1]:
            self._check_statement(statement, local_env, service_env)
        return self._infer_pipeline(statements[-1], local_env, service_env)

    def _check_statement(
        self,
        statement: str,
        env: dict[str, str],
        service_env: dict[str, str],
    ) -> None:
        fork_match = re.fullmatch(
            r"let\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*=\s*fork\s*\((.*)\)",
            statement.strip(),
            re.S,
        )
        if fork_match:
            left, right, source_expr = fork_match.groups()
            payload = self._infer_pipeline(source_expr, env, service_env)
            if resource_kinds(payload, self.program.legacy_program.types):
                self._error("fork requires a copyable payload", code="E_RESOURCE")
            env[left] = payload
            env[right] = payload
            self._register_stream(left)
            self._register_stream(right)
            return
        route_match = re.fullmatch(
            r"let\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)\s*,\s*([A-Za-z_][A-Za-z0-9_]*)\s*\)\s*=\s*route\s*\((.*)\)",
            statement.strip(),
            re.S,
        )
        if route_match:
            left, right, args_text = route_match.groups()
            args = split_top_level(args_text, ",", type_arguments=False)
            if len(args) != 2:
                self._error("route expects a stream and one predicate", code="E_ARITY")
            payload = self._infer_pipeline(args[0], env, service_env)
            if self._infer_predicate(args[1], payload) != "Bool":
                self._error("route predicate must return Bool", code="E_FILTER_PREDICATE")
            env[left] = payload
            env[right] = payload
            self._register_stream(left)
            self._register_stream(right)
            return
        let_match = re.fullmatch(r"let\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.+)", statement.strip(), re.S)
        if let_match:
            name, expr = let_match.groups()
            env[name] = self._infer_pipeline(expr, env, service_env)
            self._register_stream(name)
            return
        call = parse_call(statement.strip())
        if call and call[0] == "drop":
            if len(call[1]) != 1:
                self._error("drop expects exactly one stream", code="E_ARITY")
            self._infer_pipeline(call[1][0], env, service_env)
            return
        self._error(f"unsupported statement: {statement}", code="E_UNSUPPORTED")

    def _infer_pipeline(
        self,
        expression: str,
        env: dict[str, str],
        service_env: dict[str, str],
    ) -> str:
        parts = [part.strip() for part in _split_pipeline_text(expression)]
        if not parts:
            self._error("empty stream expression", code="E_EMPTY_EXPR")
        payload = self._infer_source(parts[0], env, service_env)
        for step in parts[1:]:
            payload = self._infer_step(step, payload, env, service_env)
        return payload

    def _infer_source(
        self,
        source: str,
        env: dict[str, str],
        service_env: dict[str, str],
    ) -> str:
        source = source.strip()
        if source in env:
            self._consume_stream(source)
            return env[source]
        call = parse_call(source)
        if call is None:
            self._error(f"unknown stream {source}", code="E_UNKNOWN_IDENTIFIER")
        name, args = call
        if name in {"zip", "join"}:
            if len(args) < 2:
                self._error(f"{name} expects at least two streams", code="E_ARITY")
            payloads = [self._infer_pipeline(arg, env, service_env) for arg in args]
            return "(" + ", ".join(payloads) + ")"
        if name == "merge":
            streams = [arg for arg in args if not arg.strip().startswith("policy")]
            policies = [arg for arg in args if arg.strip().startswith("policy")]
            if len(streams) != 2:
                self._error("merge expects two stream inputs", code="E_ARITY")
            if not policies:
                self._error("merge requires an explicit policy", code="E_POLICY")
            left = self._infer_pipeline(streams[0], env, service_env)
            right = self._infer_pipeline(streams[1], env, service_env)
            if left != right:
                self._error(
                    f"merge stream type mismatch: {left} vs {right}",
                    code="E_STREAM_TYPE",
                )
            return left
        self._error(f"unsupported stream source: {source}", code="E_UNSUPPORTED")

    def _infer_step(
        self,
        step: str,
        payload: str,
        env: dict[str, str],
        service_env: dict[str, str],
    ) -> str:
        if step in {"decode", "execute_alu", "commit_in_order"}:
            return self._infer_builtin_step(step, payload)
        call = parse_call(step)
        if call is None:
            self._error(f"unsupported pipeline step {step}", code="E_UNSUPPORTED")
        name, args = call
        if name == "map":
            if len(args) != 1:
                self._error("map expects one function", code="E_ARITY")
            if resource_kinds(payload, self.program.legacy_program.types) and not is_identity(args[0]):
                self._error("pure map cannot convert a protected payload", code="E_RESOURCE")
            result = self._infer_map(args[0], payload)
            if (not _is_speculative_lambda(args[0]) and not is_identity(args[0])
                    and resource_kinds(result, self.program.legacy_program.types)):
                self._error("pure map cannot manufacture a protected payload", code="E_RESOURCE")
            return result
        if name in {"delay", "scan", "feedback", "reduce", "iterate"} and resource_kinds(payload, self.program.legacy_program.types):
            self._error(f"{name} cannot create or update a protected payload", code="E_RESOURCE")
        if name == "filter":
            if len(args) != 1:
                self._error("filter expects one predicate", code="E_ARITY")
            pred_type = self._infer_predicate(args[0], payload)
            if pred_type != "Bool":
                self._error(
                    f"filter predicate must return Bool, found {pred_type}",
                    code="E_FILTER_PREDICATE",
                )
            return payload
        if name == "buffer":
            depth = _parse_buffer_depth(args)
            if depth <= 0:
                self._error("buffer depth must be positive", code="E_BUFFER_DEPTH")
            return payload
        if name == "delay":
            if not any(arg.strip().startswith("init") for arg in args):
                self._error("delay requires init=...", code="E_ARITY")
            return payload
        if name == "scan":
            self._require_named_arguments(name, args, {"init", "fn"})
            return payload
        if name == "reduce":
            self._require_named_arguments(name, args, {"size", "fn"})
            if self._named_int(args, "size") <= 0:
                self._error("reduce size must be positive", code="E_GROUP_SIZE")
            return payload
        if name == "window":
            self._require_named_arguments(name, args, {"size"})
            size = self._named_int(args, "size")
            if size <= 0:
                self._error("window size must be positive", code="E_GROUP_SIZE")
            return "(" + ", ".join([payload] * size) + ")"
        if name == "feedback":
            self._require_named_arguments(name, args, {"init", "limit", "fn"})
            if self._named_int(args, "limit") <= 0:
                self._error("feedback limit must be positive", code="E_FEEDBACK_LIMIT")
            return payload
        if name == "iterate":
            self._require_named_arguments(name, args, {"count", "fn"})
            count = self._named_int(args, "count")
            if count < 0 or count > 256:
                self._error("iterate count must be between 0 and 256", code="E_ITERATE_COUNT")
            return payload
        if name == "map_effect":
            return self._infer_map_effect(args, payload, service_env)
        if name == "read_operands":
            if payload != "DecodedInstr":
                self._error("read_operands requires Stream<DecodedInstr>", code="E_STREAM_TYPE")
            if len(args) != 1 or args[0].strip() not in service_env:
                self._error("read_operands requires a declared RegFile service", code="E_SERVICE")
            if service_env[args[0].strip()] != "RegFile":
                self._error("read_operands requires a RegFile service", code="E_SERVICE")
            return "Operands"
        self._error(f"unsupported pipeline operator {name}", code="E_UNSUPPORTED")

    def _infer_builtin_step(self, step: str, payload: str) -> str:
        if step == "decode":
            if payload != "Instr":
                self._error("decode requires Stream<Instr>", code="E_STREAM_TYPE")
            return "DecodedInstr"
        if step == "execute_alu":
            if payload != "Operands":
                self._error("execute_alu requires Stream<Operands>", code="E_STREAM_TYPE")
            return "ExecResult"
        if step == "commit_in_order":
            inner = _unwrap(payload, "Speculative")
            if inner is None:
                self._error("commit_in_order requires Speculative<T>", code="E_STREAM_TYPE")
            return f"Committed<{inner}>"
        return payload

    def _infer_map(self, function_ref: str, payload: str) -> str:
        function_ref = function_ref.strip()
        if _is_speculative_lambda(function_ref):
            return f"Speculative<{payload}>"
        if function_ref in self.program.functions:
            function = self.program.functions[function_ref]
            if len(function.params) != 1:
                self._error(f"{function_ref} expects {len(function.params)} args, map supplies 1", code="E_ARITY")
            expected = function.params[0].type_ref.render()
            if not _compatible_value(payload, expected):
                self._error(
                    f"map input type mismatch for {function_ref}: expected {expected}, found {payload}",
                    code="E_STREAM_TYPE",
                )
            return function.return_type.render()
        lambda_call = re.search(r"=>\s*([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)\s*$", function_ref, re.S)
        if lambda_call:
            callee, args_text = lambda_call.groups()
            if callee not in self.program.functions:
                self._error(f"unknown function {callee}", code="E_UNKNOWN_IDENTIFIER")
            function = self.program.functions[callee]
            args = split_top_level(args_text, ",", type_arguments=False)
            if len(args) != len(function.params):
                self._error(
                    f"{callee} expects {len(function.params)} args, found {len(args)}",
                    code="E_ARITY",
                )
            return function.return_type.render()
        inline_lambda = re.fullmatch(r"fn\s+(.+?)\s*=>\s*(.+)", function_ref, re.S)
        if inline_lambda:
            _params, body = inline_lambda.groups()
            if _contains_effectful_call(body):
                self._error(
                    "effectful service call is not allowed in map",
                    code="E_PURE_EFFECT",
                    hint="Use map_effect for service calls.",
                )
            if re.search(r"(==|!=|>=|<=|(?<![=])>(?![=])|<|&&|\|\|)", body):
                return "Bool"
            return payload
        self._error(f"unknown map function {function_ref}", code="E_UNKNOWN_IDENTIFIER")

    def _infer_predicate(self, predicate_ref: str, payload: str) -> str:
        text = predicate_ref.strip()
        lambda_call = re.search(r"=>\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(", text)
        if lambda_call:
            callee = lambda_call.group(1)
            if callee not in self.program.functions:
                self._error(f"unknown function {callee}", code="E_UNKNOWN_IDENTIFIER")
            body = text.split("=>", 1)[1]
            if re.search(r"(==|!=|>=|<=|(?<![=])>(?![=])|<|&&|\|\|)", body):
                return "Bool"
            return self.program.functions[callee].return_type.render()
        if re.search(r"(==|!=|>=|<=|(?<![=])>(?![=])|<|&&|\|\|)", text):
            return "Bool"
        if text in self.program.functions:
            return self.program.functions[text].return_type.render()
        self._error(f"unsupported filter predicate {predicate_ref}", code="E_UNSUPPORTED")

    def _infer_map_effect(
        self,
        args: list[str],
        payload: str,
        service_env: dict[str, str],
    ) -> str:
        if len(args) != 1:
            self._error("map_effect expects one service-call lambda", code="E_ARITY")
        text = args[0].strip()
        match = re.fullmatch(
            r"fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*=>\s*([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\s*\((.*)\)",
            text,
            re.S,
        )
        if not match:
            self._error("map_effect requires fn x => service.method(...)", code="E_EFFECT")
        param_name, service_id, method, args_text = match.groups()
        call_args = split_top_level(args_text, ",", type_arguments=False)
        if service_id not in service_env:
            self._error(f"unknown service {service_id}", code="E_SERVICE")
        service_type = service_env[service_id]
        if service_type == "Counter" and method == "inc":
            if len(call_args) != 1:
                self._error("Counter.inc expects one delta", code="E_ARITY")
            if payload != "UInt<32>" or call_args[0] != param_name:
                self._error("Counter.inc requires the UInt<32> input delta", code="E_STREAM_TYPE")
            return "UInt<32>"
        if service_type == "RegFile" and method == "write":
            if len(call_args) != 2:
                self._error("RegFile.write expects register id and value", code="E_ARITY")
            inner = _unwrap(payload, "Committed")
            if inner is None:
                self._error("RegFile.write requires Committed<T>", code="E_COMMIT")
            register, value = (arg.strip() for arg in call_args)
            if inner == "UInt<32>" and value == param_name:
                return "Ack"
            if inner == "ExecResult" and (register, value) == (f"{param_name}.rd", f"{param_name}.value"):
                return "Ack"
            self._error(
                "RegFile.write must consume the committed input token",
                code="E_EFFECT",
                hint="Pass the committed UInt<32> directly or use v.rd and v.value from the same committed ExecResult.",
            )
        if service_type == "RegFile" and method == "read":
            if len(call_args) != 1:
                self._error("RegFile.read expects one register id", code="E_ARITY")
            return "UInt<32>"
        if service_type == "MemoryService" and method == "read":
            if len(call_args) != 1:
                self._error("MemoryService.read expects one address", code="E_ARITY")
            if call_args[0] == param_name and payload != "UInt<32>":
                self._error("memory address token must be UInt<32>", code="E_STREAM_TYPE")
            return "UInt<32>"
        if service_type == "MemoryService" and method == "write":
            if len(call_args) != 2:
                self._error("MemoryService.write expects address and value", code="E_ARITY")
            if _unwrap(payload, "Committed") != "UInt<32>":
                self._error("MemoryService.write requires Committed<UInt<32>>", code="E_COMMIT")
            if call_args[1].strip() != param_name:
                self._error("MemoryService.write value must be the committed input token", code="E_EFFECT")
            address = call_args[0].strip()
            if not re.fullmatch(r"\d+", address):
                self._error("MemoryService.write requires a constant aligned address in v2.1", code="E_EFFECT")
            if int(address) % 4 != 0:
                self._error("MemoryService address must be 4-byte aligned", code="E_EFFECT")
            return "Ack"
        self._error(f"unsupported service method {service_type}.{method}", code="E_SERVICE")

    def _register_stream(self, name: str) -> None:
        if name in self._stream_uses:
            self._error(f"linear stream binding cannot be shadowed: {name}", code="E_LINEAR_SHADOW")
        self._stream_uses[name] = 0

    def _consume_stream(self, name: str) -> None:
        count = self._stream_uses.get(name, 0) + 1
        self._stream_uses[name] = count
        if count > 1:
            self._error(
                f"linear stream value consumed more than once: {name}",
                code="E_LINEAR_USE_AFTER_MOVE",
                hint="Use fork(...) for explicit duplication.",
            )

    def _require_named_arguments(self, operator: str, args: list[str], required: set[str]) -> None:
        found = {arg.split("=", 1)[0].strip() for arg in args if "=" in arg}
        missing = sorted(required - found)
        if missing:
            self._error(f"{operator} requires {missing[0]}=...", code="E_ARITY")

    def _named_int(self, args: list[str], name: str) -> int:
        for arg in args:
            match = re.fullmatch(rf"\s*{re.escape(name)}\s*=\s*(-?\d+)\s*", arg)
            if match:
                return int(match.group(1))
        self._error(f"{name} must be a compile-time integer", code="E_TYPE")

    def _require_known_type(self, type_ref: TypeRef) -> None:
        if type_ref.name in {"UInt", "SInt"}:
            if (
                len(type_ref.args) != 1 or type_ref.args[0].args
                or not re.fullmatch(r"0*[1-9][0-9]*", type_ref.args[0].name)
            ):
                self._error(
                    f"{type_ref.name} requires a positive integer width",
                    code="E_TYPE",
                    hint=f"Use {type_ref.name}<32> for a 32-bit value.",
                )
            return
        if type_ref.name in {"Stream", "Speculative", "Committed", "Effect"}:
            if len(type_ref.args) != 1:
                self._error(f"{type_ref.name} requires one type argument", code="E_TYPE")
            self._require_known_type(type_ref.args[0])
            return
        if type_ref.name.startswith("("):
            for item in split_top_level(type_ref.name[1:-1], ","):
                self._require_known_type(parse_type_ref(item, self.program.filename))
            return
        if type_ref.name not in self.type_names and not re.fullmatch(r"\d+", type_ref.name):
            self._error(f"unknown type {type_ref.name}", code="E_UNKNOWN_TYPE")

    def _unsupported_features(self) -> list[str]:
        unsupported: list[str] = []
        for function in self.program.functions.values():
            if function.body.kind == "match":
                unsupported.append(
                    f"{function.name}: match expressions are parsed and preserved, but data-level match checking is limited in v1.7"
                )
        return unsupported

    def _error(self, message: str, *, code: str, hint: str | None = None) -> None:
        raise TypeCheckError(message, filename=self.program.filename, code=code, hint=hint)


def _is_stream_ref(type_ref: TypeRef) -> bool:
    return type_ref.name == "Stream" and len(type_ref.args) == 1


def _stream_payload_ref(type_ref: TypeRef) -> TypeRef:
    return type_ref.args[0]


def _normalize_body(body: str) -> str:
    text = body.strip()
    return text[:-1].strip() if text.endswith(";") else text


def _split_statements(body: str) -> list[str]:
    statements: list[str] = []
    current: list[str] = []
    for raw_line in body.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("|>") and current:
            current.append(line)
            continue
        if current:
            statements.append(" ".join(current).rstrip(";").strip())
        current = [line]
    if current:
        statements.append(" ".join(current).rstrip(";").strip())
    return statements


def _split_pipeline_text(expression: str) -> list[str]:
    from .parser_utils import split_pipeline

    return split_pipeline(expression)


def _parse_buffer_depth(args: list[str]) -> int:
    for arg in args:
        match = re.fullmatch(r"\s*depth\s*=\s*(-?\d+)\s*", arg)
        if match:
            return int(match.group(1))
    if args and re.fullmatch(r"-?\d+", args[0].strip()):
        return int(args[0].strip())
    return 1


def _contains_effectful_call(text: str) -> bool:
    return bool(re.search(r"\b[A-Za-z_][A-Za-z0-9_]*\.(?:inc|write|read|load|store)\s*\(", text))


def _is_speculative_lambda(text: str) -> bool:
    return bool(re.fullmatch(r"fn\s+([A-Za-z_][A-Za-z0-9_]*)\s*=>\s*speculative\s*\(\s*\1\s*\)", text.strip(), re.S))


def _unwrap(type_name: str, wrapper: str) -> str | None:
    prefix = f"{wrapper}<"
    text = type_name.strip()
    if text.startswith(prefix) and text.endswith(">"):
        return text[len(prefix) : -1].strip()
    return None


def _compatible_value(found: str, expected: str) -> bool:
    return re.sub(r"\s+", "", found) == re.sub(r"\s+", "", expected)


def _compatible_stream_payload(found: str, expected: str) -> bool:
    return _compatible_value(found, expected)

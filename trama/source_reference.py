from __future__ import annotations

from typing import Any

from .ast import BinaryOp, CallExpr, Expression, LambdaExpr, PipelineExpr, SourceProgram
from .diagnostics import TramaError
from .source_parser import parse_expression


class SourceReferenceError(TramaError):
    pass


def evaluate_source_pipeline(program: SourceProgram, function_name: str, input_values: list[Any]) -> list[Any]:
    function = program.functions.get(function_name)
    if function is None or not isinstance(function.body, PipelineExpr):
        raise SourceReferenceError("source reference supports one explicit pipeline expression")
    stream = list(input_values)
    for step in function.body.steps:
        if not isinstance(step, CallExpr):
            raise SourceReferenceError(f"unsupported source-reference step: {step.raw}")
        name = step.callee
        if name == "map":
            function_expr = _positional(step, 0)
            stream = [_eval_function(function_expr, value) for value in stream]
        elif name == "filter":
            predicate = _positional(step, 0)
            stream = [value for value in stream if bool(_eval_function(predicate, value))]
        elif name == "buffer":
            _positive_int(step, "depth")
        elif name == "delay":
            stream = [_literal(_named(step, "init")), *stream]
        elif name in {"scan", "feedback"}:
            state = _literal(_named(step, "init"))
            transition = _named(step, "fn")
            limit = len(stream) if name == "scan" else _positive_int(step, "limit")
            output = []
            for value in stream[:limit]:
                state = _eval_function(transition, (state, value))
                output.append(state)
            stream = output
        elif name == "iterate":
            count = _nonnegative_int(step, "count", maximum=256)
            function_expr = _named(step, "fn")
            for _ in range(count):
                stream = [_eval_function(function_expr, value) for value in stream]
        elif name in {"reduce", "window"}:
            size = _positive_int(step, "size")
            groups = [stream[index:index + size] for index in range(0, len(stream), size)]
            groups = [group for group in groups if len(group) == size]
            if name == "window":
                stream = [list(group) for group in groups]
            else:
                function_expr = _named(step, "fn")
                reduced = []
                for group in groups:
                    value = group[0]
                    for item in group[1:]:
                        value = _eval_function(function_expr, (value, item))
                    reduced.append(value)
                stream = reduced
        else:
            raise SourceReferenceError(f"unsupported source-reference operator: {name}")
    return stream


def _eval_function(expression: Expression, value: Any) -> Any:
    if not isinstance(expression, LambdaExpr):
        raise SourceReferenceError(f"expected inline pure lambda, found {expression.raw}")
    values = list(value) if isinstance(value, (tuple, list)) else [value]
    if len(values) != len(expression.params):
        raise SourceReferenceError("lambda arity does not match reference value")
    return _eval_expr(expression.body, dict(zip(expression.params, values)))


def _eval_expr(expression: Expression, env: dict[str, Any]) -> Any:
    if isinstance(expression, BinaryOp):
        left = _eval_expr(expression.left, env)
        right = _eval_expr(expression.right, env)
        operations = {
            "+": lambda: left + right, "-": lambda: left - right, "*": lambda: left * right,
            "&": lambda: left & right, "|": lambda: left | right, "==": lambda: left == right,
            "!=": lambda: left != right, ">": lambda: left > right, "<": lambda: left < right,
            ">=": lambda: left >= right, "<=": lambda: left <= right,
            "&&": lambda: bool(left and right), "||": lambda: bool(left or right),
        }
        if expression.op not in operations:
            raise SourceReferenceError(f"unsupported binary operator: {expression.op}")
        return operations[expression.op]()
    raw = expression.raw.strip()
    if raw in env:
        return env[raw]
    return _literal(expression)


def _positional(call: CallExpr, index: int) -> Expression:
    positional = [arg for arg in call.args if not _is_named_argument(arg.raw)]
    if index >= len(positional):
        raise SourceReferenceError(f"{call.callee} missing positional argument")
    return positional[index]


def _named(call: CallExpr, name: str) -> Expression:
    for arg in call.args:
        raw = arg.raw.strip()
        if raw.startswith(f"{name}="):
            return parse_expression(raw.split("=", 1)[1].strip())
    raise SourceReferenceError(f"{call.callee} missing {name}= argument")


def _is_named_argument(raw: str) -> bool:
    prefix = raw.strip().split("=", 1)[0].strip()
    return "=" in raw and prefix.isidentifier()


def _literal(expression: Expression) -> Any:
    raw = expression.raw.strip()
    if raw in {"true", "false"}:
        return raw == "true"
    try:
        return int(raw, 0)
    except ValueError as exc:
        raise SourceReferenceError(f"expected finite literal, found {raw}") from exc


def _positive_int(call: CallExpr, name: str) -> int:
    value = int(_literal(_named(call, name)))
    if value <= 0:
        raise SourceReferenceError(f"{name} must be positive")
    return value


def _nonnegative_int(call: CallExpr, name: str, maximum: int) -> int:
    value = int(_literal(_named(call, name)))
    if value < 0 or value > maximum:
        raise SourceReferenceError(f"{name} must be in 0..{maximum}")
    return value

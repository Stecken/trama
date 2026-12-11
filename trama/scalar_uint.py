from __future__ import annotations

import ast
import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from operator import add, and_, eq, ge, gt, le, lt, mul, ne, or_, sub, xor


MAP_OPERATORS = {"+": add, "-": sub, "*": mul, "&": and_, "|": or_, "^": xor}
MAP_AST_OPERATORS = {
    ast.Add: "+", ast.Sub: "-", ast.Mult: "*",
    ast.BitAnd: "&", ast.BitOr: "|", ast.BitXor: "^",
}
PREDICATE_OPERATORS = frozenset({"==", "!=", "<", "<=", ">", ">="})
COMPARISONS = {ast.Eq: ("==", eq), ast.NotEq: ("!=", ne), ast.Lt: ("<", lt),
               ast.LtE: ("<=", le), ast.Gt: (">", gt), ast.GtE: (">=", ge)}


@dataclass(frozen=True)
class ScalarUIntOperation:
    width: int
    operator: str
    literal: int


@dataclass(frozen=True)
class UIntBinaryExpression:
    left: UIntTerm
    operator: str
    right: UIntTerm


UIntTerm = int | str | UIntBinaryExpression


@dataclass(frozen=True)
class ScalarUIntMap:
    width: int
    parameter: str
    term: UIntTerm

    def map_value(self, value: int) -> int:
        mask = (1 << self.width) - 1
        return _evaluate_term(self.term, {self.parameter: value & mask}, mask)

    def systemverilog(self, signal: str) -> str:
        return _render_term(self.term, self.width, {self.parameter: signal})

    def chp(self, signal: str) -> str:
        return _render_term(self.term, self.width, {self.parameter: signal}, chp=True)


def _unsigned_lambda(expression: str, payload_type: str) -> tuple[int, str, ast.expr] | None:
    type_match = re.fullmatch(r"UInt<([1-9][0-9]*)>", payload_type)
    function = re.fullmatch(r"fn\s+([A-Za-z_]\w*)\s*=>\s*(.+)", expression.strip(), re.S)
    if type_match is None or function is None:
        return None
    width = int(type_match[1])
    parameter, body = function.groups()
    try:
        return width, parameter, ast.parse(body, mode="eval").body
    except (SyntaxError, RecursionError):
        return None


def parse_scalar_uint_map(expression: str, payload_type: str) -> ScalarUIntMap | None:
    parsed = _unsigned_lambda(expression, payload_type)
    if parsed is None:
        return None
    width, parameter, tree = parsed
    try:
        term = _parse_term(tree, (parameter,), width)
    except RecursionError:
        return None
    return ScalarUIntMap(width, parameter, term) if term is not None else None


@dataclass(frozen=True)
class ScalarUIntPredicate:
    left: ScalarUIntMap
    comparison: type[ast.cmpop]
    right: ScalarUIntMap

    def map_value(self, value: int) -> bool:
        return COMPARISONS[self.comparison][1](self.left.map_value(value), self.right.map_value(value))

    def systemverilog(self, signal: str) -> str:
        return f"{self.left.systemverilog(signal)} {COMPARISONS[self.comparison][0]} {self.right.systemverilog(signal)}"


def parse_scalar_uint_predicate(expression: str, payload_type: str) -> ScalarUIntPredicate | None:
    parsed = _unsigned_lambda(expression, payload_type)
    if parsed is None:
        return None
    width, parameter, node = parsed
    if not isinstance(node, ast.Compare) or len(node.ops) != 1 or type(node.ops[0]) not in COMPARISONS:
        return None
    try:
        left = _parse_term(node.left, (parameter,), width)
        right = _parse_term(node.comparators[0], (parameter,), width)
    except RecursionError:
        return None
    if left is None or right is None:
        return None
    return ScalarUIntPredicate(ScalarUIntMap(width, parameter, left), type(node.ops[0]),
                               ScalarUIntMap(width, parameter, right))


def _parse_term(node: ast.expr, parameters: tuple[str, ...], width: int) -> UIntTerm | None:
    if isinstance(node, ast.Name) and node.id in parameters:
        return node.id
    if isinstance(node, ast.Constant) and type(node.value) is int and node.value.bit_length() <= width:
        return node.value
    if isinstance(node, ast.BinOp):
        operator = MAP_AST_OPERATORS.get(type(node.op))
        if operator is not None:
            left = _parse_term(node.left, parameters, width)
            right = _parse_term(node.right, parameters, width)
            if left is not None and right is not None:
                return UIntBinaryExpression(left, operator, right)
    return None


def _evaluate_term(term: UIntTerm, values: Mapping[str, int], mask: int) -> int:
    if isinstance(term, UIntBinaryExpression):
        left = _evaluate_term(term.left, values, mask)
        right = _evaluate_term(term.right, values, mask)
        return MAP_OPERATORS[term.operator](left, right) & mask
    return values[term] if isinstance(term, str) else term


def _render_term(term: UIntTerm, width: int, signals: Mapping[str, str], *, chp: bool = False) -> str:
    if isinstance(term, UIntBinaryExpression):
        left = _render_term(term.left, width, signals, chp=chp)
        right = _render_term(term.right, width, signals, chp=chp)
        body = f"({left} {term.operator} {right})"
        return f"int({body},{width})" if chp else body
    if isinstance(term, str):
        return signals[term]
    return str(term) if chp else f"{width}'d{term}"


@dataclass(frozen=True)
class ScalarUIntPairOperation:
    width: int
    state_name: str
    value_name: str
    term: UIntTerm

    def apply(self, state: int, value: int) -> int:
        mask = (1 << self.width) - 1
        return _evaluate_term(self.term, {self.state_name: state & mask, self.value_name: value & mask}, mask)

    def systemverilog(self, state: str, value: str) -> str:
        return _render_term(self.term, self.width, {self.state_name: state, self.value_name: value})

    def chp(self, state: str, value: str) -> str:
        return _render_term(self.term, self.width, {self.state_name: state, self.value_name: value}, chp=True)


def parse_scalar_uint_pair_operation(expression: str, payload_type: str) -> ScalarUIntPairOperation | None:
    type_match = re.fullmatch(r"UInt<([1-9][0-9]*)>", payload_type)
    function = re.fullmatch(
        r"fn +\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z_]\w*)\s*\)\s*=>\s*"
        r"(.+)", expression.strip(), re.S,
    )
    if type_match is None or function is None:
        return None
    state, value, body = function.groups()
    if state == value:
        return None
    width = int(type_match[1])
    try:
        term = _parse_term(ast.parse(body, mode="eval").body, (state, value), width)
    except (SyntaxError, RecursionError):
        return None
    return ScalarUIntPairOperation(width, state, value, term) if term is not None else None


def parse_scalar_uint_operation(
    expression: str, payload_type: str, operators: Collection[str],
) -> ScalarUIntOperation | None:
    """Recognize one supported unsigned operation with a representable literal."""
    type_match = re.fullmatch(r"UInt<([1-9][0-9]*)>", payload_type)
    function = re.fullmatch(
        r"fn +([A-Za-z_]\w*)\s*=>\s*([A-Za-z_]\w*)\s*(==|!=|<=|>=|[+*<>&^|\-])\s*(0|[1-9][0-9]*)",
        expression.strip(),
    )
    if type_match is None or function is None:
        return None
    parameter, operand, operator, literal = function.groups()
    width = int(type_match[1])
    constant = int(literal)
    if parameter != operand or operator not in operators or constant.bit_length() > width:
        return None
    return ScalarUIntOperation(width, operator, constant)

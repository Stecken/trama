from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass
from operator import add, and_, mul, or_, sub, xor


MAP_OPERATORS = {"+": add, "-": sub, "*": mul, "&": and_, "|": or_, "^": xor}
PREDICATE_OPERATORS = frozenset({"==", "!=", "<", "<=", ">", ">="})


@dataclass(frozen=True)
class ScalarUIntOperation:
    width: int
    operator: str
    literal: int

    def map_value(self, value: int) -> int:
        return MAP_OPERATORS[self.operator](value, self.literal) % (1 << self.width)


@dataclass(frozen=True)
class ScalarUIntPairOperation:
    width: int
    operator: str
    reverse: bool

    def apply(self, state: int, value: int) -> int:
        operands = (value, state) if self.reverse else (state, value)
        return MAP_OPERATORS[self.operator](*operands) % (1 << self.width)


def parse_scalar_uint_pair_operation(expression: str, payload_type: str) -> ScalarUIntPairOperation | None:
    type_match = re.fullmatch(r"UInt<([1-9][0-9]*)>", payload_type)
    function = re.fullmatch(
        r"fn +\(\s*([A-Za-z_]\w*)\s*,\s*([A-Za-z_]\w*)\s*\)\s*=>\s*"
        r"([A-Za-z_]\w*)\s*([+*&^|\-])\s*([A-Za-z_]\w*)",
        expression.strip(),
    )
    if type_match is None or function is None:
        return None
    state, value, left, operator, right = function.groups()
    if state == value or {state, value} != {left, right}:
        return None
    return ScalarUIntPairOperation(int(type_match[1]), operator, left == value)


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

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TypeDef:
    name: str
    kind: str
    fields: dict[str, str] = field(default_factory=dict)
    cases: list[str] = field(default_factory=list)
    raw: str = ""


@dataclass
class Param:
    name: str
    type: str


@dataclass
class FunctionDef:
    name: str
    params: list[Param]
    return_type: str
    is_pure: bool
    body: str
    source_span: tuple[int, int] = (0, 0)


@dataclass
class Program:
    filename: str
    types: list[TypeDef]
    functions: dict[str, FunctionDef]


@dataclass
class PortRef:
    node: str
    port: str


@dataclass
class Node:
    id: str
    kind: str
    label: str
    inputs: list[str] = field(default_factory=list)
    outputs: list[str] = field(default_factory=list)
    metadata: dict[str, object] = field(default_factory=dict)


@dataclass
class Channel:
    id: str
    source: PortRef
    target: PortRef
    payload_type: str
    protocol: str
    capacity: int


@dataclass
class Graph:
    name: str
    function: str
    type_defs: list[TypeDef]
    nodes: list[Node]
    channels: list[Channel]
    service_instances: dict[str, str] = field(default_factory=dict)

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .emit import _channel_width, _is_testcpu_graph, _sv_ident, external_channels, rtl_counter_calls, rtl_unsupported_nodes, rtl_uses_reset
from .model import Graph
from .parser_utils import split_top_level
from .testcpu_layout import TESTCPU_INSTR_WIDTH, pack_testcpu_instruction
from .testcpu_reference import CONTROL_FLOW_OPS, TestCPUReferenceError, decode_testcpu_instruction, parse_testcpu_fixture_state


SMOKE_PASS = "TRAMA_HDL_SMOKE_PASS"
TRACE_PASS = "TRAMA_HDL_TRACE_COMPLETE"
TRACE_WORD = "TRAMA_HDL_OUTPUT"
TRACE_REGISTER = "TRAMA_HDL_REGISTER"
TRACE_MEMORY = "TRAMA_HDL_MEMORY"
TRACE_SERVICE = "TRAMA_HDL_SERVICE"


@dataclass(frozen=True)
class PortLayout:
    width: int
    kind: str = "unsigned"
    parts: tuple[PortLayout, ...] = ()

    def pack(self, value: Any) -> int:
        if self.parts:
            if not isinstance(value, (list, tuple)) or len(value) != len(self.parts):
                raise ValueError(f"expected a {len(self.parts)}-element tuple, found {value!r}")
            word = 0
            offset = 0
            for part, item in zip(self.parts, value):
                word |= part.pack(item) << offset
                offset += part.width
            return word
        if self.kind == "bool" and isinstance(value, bool):
            return int(value)
        lower = -(1 << (self.width - 1)) if self.kind == "signed" else 0
        upper = lower + (1 << self.width)
        if type(value) is not int or self.kind == "bool" or not lower <= value < upper:
            raise ValueError(f"value {value!r} is outside the {self.kind} {self.width}-bit port range")
        return value % (1 << self.width)

    def unpack(self, value: int) -> Any:
        if self.parts:
            result = []
            for part in self.parts:
                result.append(part.unpack(value % (1 << part.width)))
                value >>= part.width
            return result
        if self.kind == "bool":
            return bool(value)
        if self.kind == "signed" and value >= (1 << (self.width - 1)):
            return value - (1 << self.width)
        return value


def port_layout(payload: str) -> PortLayout:
    if payload == "Bool":
        return PortLayout(1, "bool")
    integer = re.fullmatch(r"(UInt|SInt|Int|Bit)<\s*([1-9][0-9]*)\s*>", payload)
    if integer:
        return PortLayout(int(integer[2]), "signed" if integer[1] in {"SInt", "Int"} else "unsigned")
    if payload.startswith("(") and payload.endswith(")"):
        parts = tuple(port_layout(part.strip()) for part in split_top_level(payload[1:-1], ","))
        return PortLayout(sum(part.width for part in parts), parts=parts)
    raise ValueError(f"unsupported RTL port payload {payload}")


def testbench_module(graph: Graph) -> str:
    return _sv_ident(f"tb_{graph.name}_async")


def testcpu_request_stream(graph: Graph) -> bool:
    inputs, outputs = external_channels(graph)
    return (
        _is_testcpu_graph(graph) and len(inputs) == len(outputs) == 1
        and _channel_width(graph, inputs[0]) == TESTCPU_INSTR_WIDTH
        and _channel_width(graph, outputs[0]) == 32
    )


def _testcpu_stimulus(fixture: dict[str, Any]) -> tuple[list[int], list[str]]:
    program, registers, memory = parse_testcpu_fixture_state(fixture)
    if fixture.get("flush_events") or any(decode_testcpu_instruction(instr)["op"] in CONTROL_FLOW_OPS for instr in program):
        raise ValueError("redirects require the TestCPU program-core retirement harness")
    if any(int(address) not in range(0, 1024, 4) for address in memory):
        raise ValueError("request-stream memory fixture exceeds the 256 aligned words of the RTL")
    setup = ["    for (integer i=0; i<256; i=i+1) dut.testcpu_request_core_inst.state.memory.words[i] = 0;"]
    setup.extend(f"    dut.testcpu_request_core_inst.state.regs[{reg}] = 32'h{value & 0xFFFFFFFF:08x};" for reg, value in registers.items())
    setup.extend(f"    dut.testcpu_request_core_inst.state.memory.words[{int(address) // 4}] = 32'h{value:08x};" for address, value in memory.items())
    return [pack_testcpu_instruction(instr) for instr in program], setup


def emit_testbench(graph: Graph, fixture: dict[str, Any] | None) -> tuple[str, str | None]:
    """Generate a monitor that serializes hardware observations, with no expected outputs."""
    top = _sv_ident(f"{graph.name}_async")
    bench = testbench_module(graph)
    smoke = f'module {bench};\n  {top} dut();\n  initial begin $display("{SMOKE_PASS}"); $finish; end\nendmodule\n'
    if fixture is None:
        return smoke, None
    cpu = testcpu_request_stream(graph)
    cpu_words, initialization = [], []
    if cpu:
        try:
            cpu_words, initialization = _testcpu_stimulus(fixture)
        except (ValueError, TestCPUReferenceError) as exc:
            return smoke, str(exc)
    unsupported = [] if cpu else rtl_unsupported_nodes(graph)
    if unsupported:
        return smoke, f"fixture includes nodes without implemented RTL: {', '.join(unsupported)}"
    if any(node.kind == "Merge" for node in graph.nodes):
        return smoke, "fixture requires comparison over legal merge schedules"
    inputs, outputs = external_channels(graph)
    declarations, connections, drivers, flags = [], [], [], []
    words = 0
    for channel in inputs:
        tag = channel.id
        try:
            if cpu:
                layout, values = PortLayout(TESTCPU_INSTR_WIDTH), cpu_words
            else:
                layout = port_layout(channel.payload_type)
                stream = fixture.get(channel.source.node, [])
                if not isinstance(stream, list):
                    raise ValueError("expected a list of tokens")
                values = [layout.pack(value) for value in stream]
        except ValueError as exc:
            return smoke, f"input {channel.source.node}: {exc}"
        words += len(values)
        declarations.extend([
            f"  reg [{layout.width - 1}:0] {tag}_data = 0;",
            f"  reg {tag}_req = 0, {tag}_done = 0;",
            f"  wire {tag}_ack;",
        ])
        connections.extend(f".{tag}_ext_{signal}({tag}_{signal})" for signal in ("data", "req", "ack"))
        flags.append(f"{tag}_done")
        drivers.extend([f"  task send_{tag}(input [{layout.width - 1}:0] word);", "    begin",
                        f"      #2; {tag}_data = word; #2; {tag}_req = 1;",
                        f"      wait ({tag}_ack === 1'b1); #2; {tag}_req = 0;",
                        f"      wait ({tag}_ack === 1'b0); #2;",
                        "    end", "  endtask", "  initial begin", "    wait (started);"])
        drivers.extend(f"    send_{tag}({layout.width}'h{value:x});" for value in values)
        drivers.extend([f"    {tag}_done = 1;", "  end"])

    for index, channel in enumerate(outputs):
        tag = channel.id
        try:
            width = 32 if cpu else port_layout(channel.payload_type).width
        except ValueError as exc:
            return smoke, f"output {channel.target.node}: {exc}"
        declarations.extend([
            f"  wire [{width - 1}:0] {tag}_data;",
            f"  wire {tag}_req;",
            f"  reg {tag}_ack = 0;",
            f"  reg [{width - 1}:0] {tag}_held;",
        ])
        connections.extend(f".{tag}_ext_{signal}({tag}_{signal})" for signal in ("data", "req", "ack"))
        drivers.extend([
            "  always begin",
            f"    wait (started && {tag}_req === 1'b1);",
            "    // Let the zero-delay data cones settle before sampling the request.",
            f"    #1; {tag}_held = {tag}_data; #{2 + index % 5};",
            f"    if ({tag}_req !== 1'b1 || {tag}_data !== {tag}_held || ^{tag}_held === 1'bx)",
            f'      $fatal(1, "{tag}: output changed or was unknown before acknowledgment");',
            f'    $display("{TRACE_WORD} {tag} %h", {tag}_held);',
            f"    {tag}_ack = 1; wait ({tag}_req === 1'b0); #2; {tag}_ack = 0;",
            "  end",
        ])

    if rtl_uses_reset(graph):
        connections.append(".reset_n(reset_n)")
    flight_time = 20 + 10 * len(graph.nodes)
    grace = flight_time + 12 * words
    watchdog = flight_time * (words + 2) * 4 + grace
    all_inputs_done = " && ".join(flags) or "started"
    active_outputs = " || ".join(f"({c.id}_req !== 1'b0 || {c.id}_ack !== 1'b0)" for c in outputs) or "1'b0"
    readback = []
    if cpu:
        readback = [
            f'    for (integer i=0; i<32; i=i+1) $display("{TRACE_REGISTER} %0d %h", i, dut.testcpu_request_core_inst.state.regs[i]);',
            f'    for (integer i=0; i<256; i=i+1) $display("{TRACE_MEMORY} %0d %h", 4*i, dut.testcpu_request_core_inst.state.memory.words[i]);',
        ]
    services = fixture.get("services", {})
    for node, service in rtl_counter_calls(graph).items():
        options = services.get(service, {}) if isinstance(services, dict) else {}
        initial = int(options.get("initial", 0)) & 0xFFFFFFFF if isinstance(options, dict) else 0
        signal = _sv_ident(node)
        declarations.append(f"  wire [31:0] {signal}_state;")
        connections.extend([f".{signal}_initial(32'h{initial:08x})", f".{signal}_state({signal}_state)"])
        readback.append(f'    $display("{TRACE_SERVICE} {service} %h", {signal}_state);')
    body = [
        "`timescale 1ns/1ps", f"module {bench};", "  reg reset_n = 1, started = 0;", *declarations,
        f"  {top} dut({', '.join(connections)});", "  initial begin #1; reset_n = 0; #4; reset_n = 1; #1;",
        *initialization,
        "    started = 1; end",
        *drivers,
        f"  initial begin wait ({all_inputs_done}); #{grace};",
        f'    if ({active_outputs}) $fatal(1, "RTL did not quiesce");',
        *readback,
        f'    $display("{TRACE_PASS}"); $finish; end',
        f'  initial begin #{watchdog}; $fatal(1, "RTL handshake watchdog expired"); end',
        "endmodule", "",
    ]
    return "\n".join(body), None


def read_trace(graph: Graph, stdout: str) -> dict[str, Any] | None:
    lines = stdout.splitlines()
    if TRACE_PASS not in lines:
        return None
    cpu = testcpu_request_stream(graph)
    _, outputs = external_channels(graph)
    ports = {channel.id: (channel.target.node, PortLayout(32) if cpu else port_layout(channel.payload_type)) for channel in outputs}
    values: dict[str, list[Any]] = {node: [] for node, _ in ports.values()}
    registers, memory, services = {}, {}, {}
    for line in lines:
        if line.startswith((f"{TRACE_WORD} ", f"{TRACE_REGISTER} ", f"{TRACE_MEMORY} ", f"{TRACE_SERVICE} ")):
            if not re.fullmatch(r"\S+ \S+ [0-9a-fA-F]+", line):
                return None
            _, tag, contents = line.split()
            word = int(contents, 16)
            if line.startswith(f"{TRACE_WORD} "):
                if tag not in ports:
                    return None
                node, layout = ports[tag]
                values[node].append("Ack" if cpu and word == 1 else layout.unpack(word))
            elif line.startswith(f"{TRACE_REGISTER} "):
                registers[tag] = word
            elif line.startswith(f"{TRACE_MEMORY} "):
                memory[tag] = word
            else:
                services[tag] = word
    observed = {"outputs": values, "produced_output_counts": {node: len(words) for node, words in values.items()}}
    if services:
        observed["final_service_state"] = services
    if cpu:
        if len(registers) != 32 or len(memory) != 256:
            return None
        observed.update({"registers": registers, "memory": memory})
    return observed

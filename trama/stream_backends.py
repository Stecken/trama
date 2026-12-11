"""Alternative implementations for linear, fixed-width unsigned TNet pipelines."""
from pathlib import Path
import re

from .model import Channel, Graph, Node
from .scalar_uint import COMPARISONS, parse_scalar_uint_map, parse_scalar_uint_pair_operation, parse_scalar_uint_predicate


def linear_stream_path(graph: Graph) -> tuple[str, int, list[tuple[Channel, Node]]]:
    inputs = [node for node in graph.nodes if node.kind == "Input"]
    outputs = [node for node in graph.nodes if node.kind == "Output"]
    if len(inputs) != 1 or len(outputs) != 1 or graph.service_instances or not graph.channels:
        raise ValueError("expected one unsigned input, one output and a linear service-free graph")
    payload = graph.channels[0].payload_type
    match = re.fullmatch(r"UInt<([1-9][0-9]*)>", payload)
    if not match or any(edge.payload_type != payload for edge in graph.channels):
        raise ValueError("expected a single UInt width throughout the pipeline")
    width = int(match[1])
    nodes = {node.id: node for node in graph.nodes}
    successors = {edge.source.node: edge for edge in graph.channels}
    path = []
    current = inputs[0]
    visited = {current.id}
    while current.id in successors:
        edge = successors[current.id]
        current = nodes[edge.target.node]
        if current.id in visited or edge.capacity < 1:
            raise ValueError("expected an acyclic pipeline with positive FIFO capacities")
        if current.kind == "Buffer" and int(current.metadata["depth"]) < 1:
            raise ValueError("expected a positive buffer depth")
        visited.add(current.id)
        path.append((edge, current))
    if visited != nodes.keys() or len(graph.channels) != len(nodes) - 1 or current.kind != "Output":
        raise ValueError("expected a single connected linear pipeline")
    return payload, width, path


def emit_sync_stream(graph: Graph) -> str:
    payload, width, path = linear_stream_path(graph)
    lines = [f"module trama_sync_top(input wire clk, reset_n, input wire [{width-1}:0] in_data,",
             f"  input wire in_valid, output wire in_ready, output wire [{width-1}:0] out_data,",
             "  output wire out_valid, input wire out_ready);"]

    def wires(prefix: str) -> None:
        lines.extend([f"  wire [{width-1}:0] {prefix}_data;", f"  wire {prefix}_valid, {prefix}_ready;"])

    def fifo(name: str, depth: int, source: str, dest: str) -> None:
        lines.append(f"  trama_sync_fifo #(.WIDTH({width}), .DEPTH({depth})) {name} (clk, reset_n, "
                     f"{source}_data, {source}_valid, {source}_ready, {dest}_data, {dest}_valid, {dest}_ready);")

    source = "in"
    for index, (edge, current) in enumerate(path):
        dest = "out" if current.kind == "Output" else f"q{index}"
        if dest != "out":
            wires(dest)
        fifo(f"channel{index}", edge.capacity, source, dest)
        if current.kind == "Output":
            break
        source = f"stage{index}"
        wires(source)
        if current.kind == "Buffer":
            fifo(f"buffer{index}", int(current.metadata["depth"]), dest, source)
            continue
        expression = str(current.metadata.get("scalar_body", current.metadata.get(
            "function", current.metadata.get("predicate", ""))))
        valid = f"{dest}_valid"
        ready = f"{source}_ready"
        value = f"{dest}_data"
        if current.kind == "Map" and (op := parse_scalar_uint_map(expression, payload)):
            value = op.systemverilog(value)
        elif current.kind == "Filter" and (predicate := parse_scalar_uint_predicate(expression, payload)):
            keep = f"keep{index}"
            lines.append(f"  wire {keep} = {predicate.systemverilog(value)};")
            valid += f" && {keep}"
            ready += f" || !{keep}"
        elif current.kind == "Scan" and (step := parse_scalar_uint_pair_operation(expression, payload)):
            initial = current.metadata["initial"]
            if type(initial) is not int or not 0 <= initial < 1 << width:
                raise ValueError("sync-rtl requires a representable unsigned scan seed")
            state = f"acc{index}"
            lines.extend([f"  reg [{width-1}:0] {state};", "  always @(posedge clk) begin",
                          f"    if (!reset_n) {state} <= {width}'d{initial};",
                          f"    else if ({dest}_valid && {dest}_ready) {state} <= {source}_data;", "  end"])
            value = step.systemverilog(state, value)
        else:
            raise ValueError(f"sync-rtl has no implementation for {current.kind} at {current.id}: {expression}")
        lines.extend([f"  assign {source}_data = {value};", f"  assign {source}_valid = {valid};",
                      f"  assign {dest}_ready = {ready};"])
    fifo_source = (Path(__file__).parent / "rtl/sync_channel_fifo.sv").read_text(encoding="utf-8")
    return "\n".join([*lines, "endmodule", "", fifo_source])


def emit_act_chp(graph: Graph) -> str:
    payload, width, path = linear_stream_path(graph)
    ports = f"chan?(int<{width}>) L; chan!(int<{width}>) R"
    definitions = [f"defproc trama_slot({ports}) {{ int<{width}> x; chp {{ *[ L?x; R!x ] }} }}"]
    definitions.append(f"template<pint N> defproc trama_fifo({ports}) {{ trama_slot b[N]; "
                       "L = b[0].L; R = b[N-1].R; (i:N-1: b[i].R = b[i+1].L;) }")
    stages = []
    for index, (edge, node) in enumerate(path):
        stages.append("trama_slot" if edge.capacity == 1 else f"trama_fifo<{edge.capacity}>")
        if node.kind == "Output":
            break
        if node.kind == "Buffer":
            stages.append(f'trama_fifo<{node.metadata["depth"]}>')
            continue
        expr = str(node.metadata.get("scalar_body", node.metadata.get("function", node.metadata.get("predicate", ""))))
        variables = f"int<{width}> x;"
        init = ""
        if node.kind == "Map" and (op := parse_scalar_uint_map(expr, payload)):
            action = f"R!{op.chp('x')}"
        elif node.kind == "Filter" and (pred := parse_scalar_uint_predicate(expr, payload)):
            cmp = COMPARISONS[pred.comparison][0]
            cmp = "=" if cmp == "==" else cmp
            action = f"[ {pred.left.chp('x')} {cmp} {pred.right.chp('x')} -> R!x [] else -> skip ]"
        elif node.kind == "Scan" and (step := parse_scalar_uint_pair_operation(expr, payload)):
            seed = node.metadata["initial"]
            if type(seed) is not int or not 0 <= seed < 1 << width:
                raise ValueError("act-chp requires a representable unsigned scan seed")
            variables += f" int<{width}> s;"
            init = f"s := {seed}; "
            action = f"s := {step.chp('s', 'x')}; R!s"
        else:
            raise ValueError(f"act-chp has no implementation for {node.kind} at {node.id}: {expr}")
        name = f"trama_actor_{index}"
        definitions.append(f"defproc {name}({ports}) {{ {variables} chp {{ {init}*[ L?x; {action} ] }} }}")
        stages.append(name)
    wires = [f"c{i}" for i in range(len(stages) - 1)]
    definitions.append(f"defproc trama_stream({ports}) {{")
    if wires:
        definitions.append(f"  chan(int<{width}>) {', '.join(wires)};")
    for i, (stage, left, right) in enumerate(zip(stages, ["L", *wires], [*wires, "R"])):
        definitions.append(f"  {stage} p{i}({left}, {right});")
    return "\n".join([*definitions, "}", ""])

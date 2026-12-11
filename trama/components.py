from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .effects import counter_call_chains
from .model import Graph, Node


MVP_PROTOCOL = "BundledData4Phase"
TIMING_ASSUMPTIONS = (
    "producer drives data and req",
    "consumer drives ack",
    "data remains stable while req is asserted and ack has not completed the transfer",
    "four-phase req/ack sequencing is assumed by the v1.1 structural shells",
)


RTL_FILES = (
    "async_buffer.sv",
    "async_elastic_buffer.sv",
    "async_scan.sv",
    "async_group.sv",
    "async_counter.sv",
    "async_fork2.sv",
    "async_join2.sv",
    "async_join3.sv",
    "async_rendezvous.sv",
    "async_drop.sv",
    "async_merge2_priority.sv",
    "async_merge2_fair.sv",
    "async_merge2_transactional.sv",
    "async_map_shell.sv",
    "async_filter_shell.sv",
    "testcpu_alu.sv",
    "testcpu_step.sv",
    "testcpu_memory.sv",
    "testcpu_arch_state.sv",
    "testcpu_control.sv",
    "testcpu_request_handshake.sv",
    "testcpu_request_core.sv",
    "testcpu_program_core.sv",
)

COMPONENT_TYPES = (
    "async_buffer",
    "async_elastic_buffer",
    "async_scan",
    "async_group",
    "async_counter",
    "async_fork2",
    "async_join2",
    "async_join3",
    "async_rendezvous",
    "async_drop",
    "async_merge2_priority",
    "async_merge2_fair",
    "async_merge2_transactional",
    "async_map_shell",
    "async_filter_shell",
    "testcpu_request_core",
)


@dataclass(frozen=True)
class ComponentInstance:
    node_id: str
    instance_name: str
    component_type: str
    implementation: str
    protocol: str
    formal_target: str
    limitation: str = ""


def component_instance_for_node(node: Node) -> ComponentInstance | None:
    component_type = component_type_for_node(node)
    if component_type is None:
        return None

    implementation = "structural"
    limitation = ""
    if component_type == "async_elastic_buffer":
        implementation = "four_phase_storage"
        limitation = "local event clocks require bundled-data delay and reset constraints"
    if component_type == "async_merge2_transactional":
        implementation = "held_four_phase_grant"
        limitation = "independent physical contenders require mutual-exclusion characterization"

    return ComponentInstance(
        node_id=node.id,
        instance_name=f"{node.id}_inst",
        component_type=component_type,
        implementation=implementation,
        protocol=MVP_PROTOCOL,
        formal_target=formal_target_for_component(component_type),
        limitation=limitation,
    )


def component_instances_for_graph(graph: Graph) -> list[ComponentInstance]:
    instances: list[ComponentInstance] = []
    folded = {node_id for chain in counter_call_chains(graph).values() for node_id in chain[1:]}
    for node in graph.nodes:
        if node.id in folded:
            continue
        instance = component_instance_for_node(node)
        if instance is not None:
            instances.append(instance)
    return instances


def component_type_for_node(node: Node) -> str | None:
    if node.kind in {"Buffer", "Delay"}:
        return "async_elastic_buffer"
    if node.kind in {"Scan", "Feedback"}:
        return "async_scan"
    if node.kind in {"Window", "Reduce"}:
        return "async_group"
    if node.kind == "ServiceCall" and node.metadata.get("service_type") == "Counter" and node.metadata.get("method") == "inc":
        return "async_counter"
    if node.kind == "Fork":
        return "async_fork2"
    if node.kind == "Drop":
        return "async_drop"
    if node.kind == "Merge":
        return "async_merge2_transactional"
    if node.kind == "Map":
        return "async_map_shell"
    if node.kind == "Filter":
        return "async_filter_shell"
    if node.kind.startswith("Join"):
        arity = int(node.metadata.get("arity", 0))
        if arity >= 2:
            return "async_rendezvous"
    return None


def formal_target_for_component(component_type: str) -> str:
    if component_type == "async_elastic_buffer":
        return "buffer_formal"
    if component_type == "async_fork2":
        return "fork_formal"
    if component_type == "async_rendezvous":
        return "join_formal"
    if component_type == "async_merge2_transactional":
        return "merge_formal"
    if component_type == "async_drop":
        return "drop_formal"
    if component_type == "async_map_shell":
        return "map_shell_formal"
    if component_type == "async_filter_shell":
        return "filter_shell_formal"
    return "component_formal"


def component_formal_targets_for_graph(graph: Graph) -> list[str]:
    targets = {
        "buffer_formal",
        "fork_formal",
        "join_formal",
        "merge_formal",
    }
    for instance in component_instances_for_graph(graph):
        targets.add(instance.formal_target)
    return sorted(targets)


def emit_component_library() -> str:
    rtl_dir = Path(__file__).with_name("rtl")
    chunks = [
        "// Generated TRAMA async component library bundle.",
        "// Source files live under trama/rtl/.",
        "",
    ]
    for filename in RTL_FILES:
        path = rtl_dir / filename
        chunks.append(f"// ---- {filename} ----")
        chunks.append(path.read_text(encoding="utf-8").rstrip())
        chunks.append("")
    return "\n".join(chunks) + "\n"


def emit_component_testbench_templates() -> str:
    lines = [
        "// Generated TRAMA async component testbench templates.",
        "// These are smoke-test scaffolds; graph-level tb.sv drives observable HDL equivalence.",
        "",
    ]
    for component in COMPONENT_TYPES:
        module_name = f"tb_{component}_template"
        lines.extend(
            [
                f"module {module_name};",
                f'  initial $display("TRAMA component testbench template: {component}");',
                "endmodule",
                "",
            ]
        )
    return "\n".join(lines)

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from .diagnostics import TramaError
from .model import Channel, Graph, Node, PortRef


class LinearityError(TramaError):
    pass


@dataclass(frozen=True)
class LinearityPolicy:
    allow_drop: bool = False
    allow_multi_consumer: bool = False
    allow_multi_producer: bool = False


@dataclass
class LinearStreamUsage:
    stream_id: str
    producer_node: str | None
    consumer_nodes: list[str]
    external_input: bool = False
    external_output: bool = False
    allowed_drop: bool = False
    allowed_multi_consumer: bool = False
    allowed_multi_producer: bool = False

    @property
    def producer_label(self) -> str:
        if self.external_input:
            return "<external input>"
        return self.producer_node or "<none>"

    @property
    def consumer_label(self) -> str:
        if self.external_output:
            return "<external output>"
        if not self.consumer_nodes:
            return "<none>"
        return ", ".join(self.consumer_nodes)


@dataclass
class LinearityReport:
    streams: list[LinearStreamUsage] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    implicit_fanout_count: int = 0
    implicit_discard_count: int = 0
    implicit_merge_count: int = 0
    external_input_count: int = 0
    external_output_count: int = 0
    internal_stream_count: int = 0

    @property
    def status(self) -> str:
        return "rejected" if self.errors else "accepted"

    @property
    def total_streams(self) -> int:
        return len(self.streams)


def validate_linear_stream_usage(graph: Graph) -> LinearityReport:
    report = analyze_linear_stream_usage(graph)
    if report.errors:
        raise LinearityError(_format_linearity_errors(report))
    return report


def analyze_linear_stream_usage(graph: Graph) -> LinearityReport:
    report = LinearityReport()
    node_by_id = {node.id: node for node in graph.nodes}
    incoming_by_port: dict[tuple[str, str], list[Channel]] = defaultdict(list)
    outgoing_by_port: dict[tuple[str, str], list[Channel]] = defaultdict(list)
    channels_by_id: dict[str, list[Channel]] = defaultdict(list)

    for channel in graph.channels:
        channels_by_id[channel.id].append(channel)
        incoming_by_port[_port_key(channel.target)].append(channel)
        outgoing_by_port[_port_key(channel.source)].append(channel)

        source_node = node_by_id.get(channel.source.node)
        target_node = node_by_id.get(channel.target.node)
        external_input = _is_external_input(source_node)
        external_output = _is_external_output(target_node)
        policy = _policy_for_channel(channel, source_node, target_node)
        report.streams.append(
            LinearStreamUsage(
                stream_id=channel.id,
                producer_node=None if external_input else channel.source.node,
                consumer_nodes=[] if external_output else [channel.target.node],
                external_input=external_input,
                external_output=external_output,
                allowed_drop=policy.allow_drop,
                allowed_multi_consumer=policy.allow_multi_consumer,
                allowed_multi_producer=policy.allow_multi_producer,
            )
        )

    _check_missing_endpoints(report, graph, node_by_id)
    _check_channel_identity(report, channels_by_id, node_by_id)
    _check_resource_operator_shapes(report, graph, incoming_by_port, outgoing_by_port)
    _check_port_linearity(report, graph, incoming_by_port, outgoing_by_port)
    _compute_counts(report)
    return report


def _check_missing_endpoints(
    report: LinearityReport,
    graph: Graph,
    node_by_id: dict[str, Node],
) -> None:
    for channel in graph.channels:
        if channel.source.node not in node_by_id:
            report.errors.append(
                f"{channel.id}: stream has zero producers; source node "
                f"{channel.source.node!r} is not declared"
            )
        if channel.target.node not in node_by_id:
            report.errors.append(
                f"{channel.id}: stream has zero consumers; target node "
                f"{channel.target.node!r} is not declared"
            )


def _check_channel_identity(
    report: LinearityReport,
    channels_by_id: dict[str, list[Channel]],
    node_by_id: dict[str, Node],
) -> None:
    for stream_id, channels in channels_by_id.items():
        producer_ports = {_port_key(channel.source) for channel in channels}
        consumer_ports = {_port_key(channel.target) for channel in channels}
        source_nodes = [node_by_id.get(channel.source.node) for channel in channels]
        target_nodes = [node_by_id.get(channel.target.node) for channel in channels]
        allows_multi_consumer = False
        allows_multi_producer = False
        allows_drop = any(_is_explicit_drop(node) or _is_external_output(node) for node in target_nodes)

        if len(producer_ports) > 1 and not allows_multi_producer:
            report.implicit_merge_count += 1
            report.errors.append(
                f"{stream_id}: stream has more than one producer without explicit merge"
            )

        if len(consumer_ports) > 1 and not allows_multi_consumer:
            report.implicit_fanout_count += 1
            report.errors.append(
                f"{stream_id}: stream has more than one consumer; use fork to create distinct streams"
            )

        if not consumer_ports and not allows_drop:
            report.implicit_discard_count += 1
            report.errors.append(f"{stream_id}: stream has zero consumers without explicit drop")


def _check_port_linearity(
    report: LinearityReport,
    graph: Graph,
    incoming_by_port: dict[tuple[str, str], list[Channel]],
    outgoing_by_port: dict[tuple[str, str], list[Channel]],
) -> None:
    for node in graph.nodes:
        for port in node.inputs:
            incoming = incoming_by_port.get((node.id, port), [])
            if not incoming:
                if _is_external_input(node):
                    continue
                report.implicit_merge_count += 1
                report.errors.append(
                    f"{node.id}.{port}: internal stream is consumed but never produced"
                )
                report.streams.append(
                    LinearStreamUsage(
                        stream_id=f"{node.id}.{port}",
                        producer_node=None,
                        consumer_nodes=[node.id],
                    )
                )
            elif len(incoming) > 1 and not _is_merge(node):
                report.implicit_merge_count += 1
                report.errors.append(
                    f"{node.id}.{port}: {len(incoming)} producers drive one input "
                    "without explicit merge"
                )

        for port in node.outputs:
            outgoing = outgoing_by_port.get((node.id, port), [])
            if not outgoing:
                if _is_external_output(node) or _is_explicit_drop(node):
                    continue
                report.implicit_discard_count += 1
                report.errors.append(
                    f"{node.id}.{port}: internal stream is produced but never consumed"
                )
                report.streams.append(
                    LinearStreamUsage(
                        stream_id=f"{node.id}.{port}",
                        producer_node=node.id,
                        consumer_nodes=[],
                        allowed_drop=_is_explicit_drop(node),
                    )
                )
            elif len(outgoing) > 1 and not _is_fork(node):
                report.implicit_fanout_count += 1
                report.errors.append(
                    f"{node.id}.{port}: hidden fanout to {len(outgoing)} consumers "
                    "without explicit fork"
                )
            elif len(outgoing) > 1:
                report.implicit_fanout_count += 1
                report.errors.append(
                    f"{node.id}.{port}: fork output port fans out to {len(outgoing)} "
                    "consumers; use distinct fork outputs"
                )


def _check_resource_operator_shapes(
    report: LinearityReport,
    graph: Graph,
    incoming_by_port: dict[tuple[str, str], list[Channel]],
    outgoing_by_port: dict[tuple[str, str], list[Channel]],
) -> None:
    for node in graph.nodes:
        if _is_fork(node):
            if node.inputs != ["in"] or node.outputs != ["out0", "out1"]:
                report.errors.append(
                    f"{node.id}: fork.v0.3 requires one input port and two output ports"
                )
        elif _is_explicit_drop(node):
            if node.inputs != ["in"]:
                report.errors.append(f"{node.id}: drop.v0.3 requires exactly one input port")
            if node.outputs:
                report.implicit_discard_count += 1
                report.errors.append(f"{node.id}: drop cannot produce output streams")
            outgoing_count = sum(
                len(channels)
                for (node_id, _port), channels in outgoing_by_port.items()
                if node_id == node.id
            )
            if outgoing_count:
                report.implicit_discard_count += 1
                report.errors.append(f"{node.id}: drop has outgoing channels")
        elif _is_merge(node):
            if node.inputs != ["in0", "in1"] or node.outputs != ["out"]:
                report.errors.append(
                    f"{node.id}: merge.v0.3 requires two input ports and one output port"
                )
            policy = node.metadata.get("policy")
            if not policy:
                report.implicit_merge_count += 1
                report.errors.append(f"{node.id}: merge requires an explicit policy")

            incoming = []
            for port in node.inputs:
                incoming.extend(incoming_by_port.get((node.id, port), []))
            if len(incoming) == 2:
                left_type = incoming[0].payload_type
                right_type = incoming[1].payload_type
                if left_type != right_type:
                    report.implicit_merge_count += 1
                    report.errors.append(
                        f"{node.id}: merge input stream types must match; "
                        f"found {left_type} and {right_type}"
                    )

            outgoing = outgoing_by_port.get((node.id, "out"), [])
            if incoming and outgoing:
                input_type = incoming[0].payload_type
                for channel in outgoing:
                    if channel.payload_type != input_type:
                        report.implicit_merge_count += 1
                        report.errors.append(
                            f"{node.id}: merge output type {channel.payload_type} "
                            f"does not match input type {input_type}"
                        )


def _compute_counts(report: LinearityReport) -> None:
    report.external_input_count = sum(1 for stream in report.streams if stream.external_input)
    report.external_output_count = sum(1 for stream in report.streams if stream.external_output)
    report.internal_stream_count = sum(
        1
        for stream in report.streams
        if not stream.external_input and not stream.external_output
    )


def _policy_for_channel(
    channel: Channel,
    source_node: Node | None,
    target_node: Node | None,
) -> LinearityPolicy:
    return LinearityPolicy(
        allow_drop=_is_explicit_drop(target_node),
        allow_multi_consumer=False,
        allow_multi_producer=False,
    )


def _is_external_input(node: Node | None) -> bool:
    return node is not None and (
        node.kind == "Input" or bool(node.metadata.get("external_input"))
    )


def _is_external_output(node: Node | None) -> bool:
    return node is not None and (
        node.kind == "Output" or bool(node.metadata.get("external_output"))
    )


def _is_fork(node: Node | None) -> bool:
    return node is not None and node.kind == "Fork"


def _is_merge(node: Node | None) -> bool:
    return node is not None and node.kind == "Merge"


def _is_explicit_drop(node: Node | None) -> bool:
    if node is None:
        return False
    return node.kind == "Drop" or bool(node.metadata.get("explicit_drop"))


def _port_key(port: PortRef) -> tuple[str, str]:
    return port.node, port.port


def _format_linearity_errors(report: LinearityReport) -> str:
    joined = "; ".join(report.errors)
    return f"linear token discipline rejected graph: {joined}"

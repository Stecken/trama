#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import inspect
import json
import sys
import textwrap
from dataclasses import asdict
from itertools import product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from trama.testcpu_commit import CommitWindow


EMPTY = -1
# Six IDs can occur together, plus 0 and 1 for Python truth values.
IDS = range(-1, 8)
STEPS = ("fetch", "commit", "retire_sequential", "retire_redirect")


def check_order_only_rules() -> None:
    allowed = (
        ast.If, ast.Return, ast.BoolOp, ast.And, ast.Or, ast.Compare, ast.Eq,
        ast.NotEq, ast.Gt, ast.GtE, ast.Lt, ast.LtE, ast.Call, ast.Attribute,
        ast.Name, ast.Load, ast.Constant, ast.UnaryOp, ast.Not, ast.USub,
        ast.IfExp, ast.Tuple,
    )
    names = {"self", "fetch_id", "redirect", "CommitWindow"}
    for method in (CommitWindow.fetch, CommitWindow.commit, CommitWindow.retire):
        function = ast.parse(textwrap.dedent(inspect.getsource(method))).body[0]
        for statement in function.body:
            for node in ast.walk(statement):
                if not isinstance(node, allowed):
                    raise ValueError(f"{method.__name__}: transition uses {type(node).__name__}")
                if isinstance(node, ast.Call) and not (isinstance(node.func, ast.Name) and node.func.id == "CommitWindow"):
                    raise ValueError(f"{method.__name__}: transition calls an unaudited function")
                if isinstance(node, ast.Attribute) and not (
                    isinstance(node.value, ast.Name) and node.value.id == "self"
                    and node.attr in {"head", "lookahead", "last_fetched", "head_committed"}
                ):
                    raise ValueError(f"{method.__name__}: transition uses external state")
                if isinstance(node, ast.Name) and node.id not in names:
                    raise ValueError(f"{method.__name__}: transition reads {node.id}")
                if isinstance(node, ast.Constant) and not (
                    node.value is None or type(node.value) is bool or type(node.value) is int and node.value == 1
                ):
                    raise ValueError(f"{method.__name__}: transition uses an unsupported literal")
                if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub) and not (
                    isinstance(node.operand, ast.Constant) and type(node.operand.value) is int and node.operand.value == 1
                ):
                    raise ValueError(f"{method.__name__}: transition computes a new identity")


def invariant(window: CommitWindow, last_commit: int, watched_id: int, canceled: bool) -> bool:
    head, lookahead, last_fetch = window.head, window.lookahead, window.last_fetched
    return (
        last_commit <= last_fetch
        and (lookahead == EMPTY or EMPTY < head < lookahead <= last_fetch)
        and (head == EMPTY or head <= last_fetch)
        and (head == last_commit != EMPTY if window.head_committed else head == EMPTY or head > last_commit)
        and (not canceled or EMPTY < watched_id <= last_fetch and watched_id not in (head, lookahead))
    )


def step(
    window: CommitWindow, event: str, fetch_id: int,
) -> tuple[CommitWindow, int | None] | None:
    if event == "retire_sequential" or event == "retire_redirect":
        return window.retire(fetch_id, event == "retire_redirect")
    next_window = window.fetch(fetch_id) if event == "fetch" else window.commit(fetch_id)
    return (next_window, None) if next_window is not None else None


def check_step(
    window: CommitWindow, last_commit: int, watched_id: int, canceled: bool,
    event: str, fetch_id: int,
) -> str | None:
    successor = step(window, event, fetch_id)
    fifo = [identity for identity in (window.head, window.lookahead) if identity != EMPTY]
    if event == "fetch":
        enabled = len(fifo) < 2 and fetch_id > window.last_fetched
        expected_fifo = fifo + [fetch_id]
        expected_committed = window.head_committed
        expected_last_fetch = fetch_id
    elif event == "commit":
        enabled = bool(fifo) and fetch_id == fifo[0] and not window.head_committed
        expected_fifo = fifo
        expected_committed = True
        expected_last_fetch = window.last_fetched
    else:
        enabled = bool(fifo) and fetch_id == fifo[0] and window.head_committed
        expected_fifo = fifo[1:] if event == "retire_sequential" else []
        expected_committed = False
        expected_last_fetch = window.last_fetched
    if (successor is not None) != enabled:
        return "transition enabled for the wrong identity or state"
    if successor is None:
        return None

    next_window, dropped = successor
    if event == "commit":
        if canceled and fetch_id == watched_id:
            return "canceled identity can commit"
        if fetch_id <= last_commit:
            return "commit identity is not strictly increasing"
        last_commit = fetch_id
    expected_drop = fifo[1] if event == "retire_redirect" and len(fifo) == 2 else None
    if dropped != expected_drop or (dropped is not None and dropped <= last_commit):
        return "redirect cancels the wrong identity or a committed identity"
    if (
        [identity for identity in (next_window.head, next_window.lookahead) if identity != EMPTY] != expected_fifo
        or next_window.head_committed != expected_committed
        or next_window.last_fetched != expected_last_fetch
    ):
        return "successor violates the ordered queue transition"
    if not invariant(next_window, last_commit, watched_id, canceled or dropped == watched_id):
        return "invariant is not inductive"
    return None


def prove() -> dict[str, object]:
    check_order_only_rules()
    initial = CommitWindow()
    if not all(invariant(initial, EMPTY, watched_id, False) for watched_id in IDS):
        raise ValueError("initial commit window violates the invariant")

    states = 0
    transitions = dict.fromkeys(STEPS, 0)
    for head, lookahead, last_fetch, last_commit, watched_id in product(IDS, repeat=5):
        for committed, canceled in product((False, True), repeat=2):
            window = CommitWindow(head, lookahead, last_fetch, committed)
            if not invariant(window, last_commit, watched_id, canceled):
                continue
            states += 1
            for event, fetch_id in product(STEPS, IDS):
                transitions[event] += 1
                failure = check_step(window, last_commit, watched_id, canceled, event, fetch_id)
                if failure is not None:
                    return {
                        "status": "failed", "failure": failure, "state": asdict(window),
                        "event": event, "fetch_id": fetch_id, "last_commit": last_commit,
                        "watched_id": watched_id, "previously_canceled": canceled,
                    }

    return {
        "status": "passed",
        "claim": "testcpu_tnet_canceled_fetch_ids_cannot_commit_and_commits_follow_fetch_order",
        "method": "induction over the complete order abstraction of the executable commit window",
        "input_abstraction": "arbitrary requests and redirect outcomes; unbounded nonnegative fetch IDs",
        "order_representative_values": list(IDS),
        "inductive_states_checked": states,
        "transition_checks": transitions,
        "properties": ["canceled_fetch_cannot_commit", "oldest_live_fetch_commits_once", "committed_fetch_cannot_be_canceled"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prove TestCPU TNet commit and cancellation safety")
    parser.add_argument("--output", type=Path, default=Path("build/testcpu_tnet_commit_proof.json"))
    args = parser.parse_args()
    try:
        proof = prove()
    except (OSError, ValueError) as exc:
        proof = {"status": "failed", "failure": str(exc)}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(proof, indent=2) + "\n", encoding="utf-8")
    print(f"TestCPU TNet commit induction: {proof['status']} -> {args.output}")
    return 0 if proof["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())

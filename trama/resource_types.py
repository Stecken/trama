"""Resource kinds shared by source validation and legacy lowering."""
from __future__ import annotations

import re

from .model import TypeDef


SERVICE_TYPES = {"Counter", "MemoryService", "RegFile"}
PROTECTED_TYPES = SERVICE_TYPES | {"Effect", "Committed", "Speculative", "Stream"}


def resource_kinds(payload: str, declarations: list[TypeDef]) -> set[str]:
    definitions = {decl.name: decl for decl in declarations}
    pending = re.findall(r"[A-Za-z_]\w*", payload)
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        decl = definitions.get(name)
        if decl is not None:
            if decl.kind == "alias":
                pending.extend(re.findall(r"[A-Za-z_]\w*", decl.raw))
            elif decl.kind == "record":
                for field in decl.fields.values():
                    pending.extend(re.findall(r"[A-Za-z_]\w*", field))
    return seen & PROTECTED_TYPES


def is_identity(function: str) -> bool:
    return bool(re.fullmatch(r"fn\s+([A-Za-z_]\w*)\s*=>\s*\1", function.strip()))

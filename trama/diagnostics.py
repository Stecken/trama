from __future__ import annotations


class TramaError(Exception):
    """Base class for TRAMA prototype diagnostics."""


class ParseError(TramaError):
    pass


class LoweringError(TramaError):
    pass


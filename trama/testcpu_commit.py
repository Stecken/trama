from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class CommitWindow:
    """The oldest live instruction and its optional sequential prefetch."""

    head: int = -1
    lookahead: int = -1
    last_fetched: int = -1
    head_committed: bool = False

    @property
    def occupancy(self) -> int:
        return int(self.head != -1) + int(self.lookahead != -1)

    def fetch(self, fetch_id: int) -> CommitWindow | None:
        if fetch_id <= self.last_fetched or self.lookahead != -1:
            return None
        if self.head == -1:
            return CommitWindow(fetch_id, -1, fetch_id, False)
        return CommitWindow(self.head, fetch_id, fetch_id, self.head_committed)

    def commit(self, fetch_id: int) -> CommitWindow | None:
        if self.head == -1 or self.head_committed or fetch_id != self.head:
            return None
        return CommitWindow(self.head, self.lookahead, self.last_fetched, True)

    def retire(self, fetch_id: int, redirect: bool) -> tuple[CommitWindow, int | None] | None:
        if self.head == -1 or not self.head_committed or fetch_id != self.head:
            return None
        if redirect:
            return CommitWindow(-1, -1, self.last_fetched, False), self.lookahead if self.lookahead != -1 else None
        return CommitWindow(self.lookahead, -1, self.last_fetched, False), None

#!/usr/bin/env python3
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit


ROOT = Path(__file__).resolve().parents[2]
INLINE_LINK = re.compile(r"\[[^\]\n]+\]\(\s*(?:<([^>]+)>|([^\s)]+))(?:\s+\"[^\"]*\")?\s*\)")
REFERENCE_LINK = re.compile(r"^\s{0,3}\[[^\]]+\]:\s*(?:<([^>]+)>|(\S+))")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")


def markdown_lines(path: Path):
    fence = ""
    for number, line in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        marker = re.match(r"^\s{0,3}(`{3,}|~{3,})", line)
        if marker:
            token = marker[1]
            if not fence:
                fence = token
            elif token.startswith(fence):
                fence = ""
        elif not fence:
            yield number, line


def anchors(path: Path) -> set[str]:
    result = set()
    occurrences: Counter[str] = Counter()
    for _, line in markdown_lines(path):
        result.update(re.findall(r'<a\s+(?:id|name)="([^"]+)"', line))
        heading = HEADING.match(line)
        if heading:
            title = INLINE_LINK.sub(lambda match: match[0].split("](", 1)[0].lstrip("["), heading[1])
            slug = re.sub(r"[^\w -]", "", title.lower()).strip().replace(" ", "-")
            repeat = occurrences[slug]
            result.add(f"{slug}-{repeat}" if repeat else slug)
            occurrences[slug] += 1
    return result


def main() -> int:
    docs = sorted({*ROOT.glob("*.md"), *ROOT.glob("docs/**/*.md"), *ROOT.glob(".github/**/*.md"),
                   *ROOT.glob("scripts/**/*.md")})
    heading_cache: dict[Path, set[str]] = {}
    failures = []
    checked = 0
    for path in docs:
        for number, line in markdown_lines(path):
            for match in (*INLINE_LINK.finditer(line), *REFERENCE_LINK.finditer(line)):
                target = match[1] or match[2]
                url = urlsplit(target)
                if url.scheme or url.netloc:
                    continue
                destination = (path.parent / unquote(url.path)).resolve() if url.path else path
                checked += 1
                if not destination.is_relative_to(ROOT) or not destination.exists():
                    failures.append(f"{path.relative_to(ROOT)}:{number}: missing local target {target}")
                elif url.fragment and destination.suffix.lower() == ".md":
                    if destination not in heading_cache:
                        heading_cache[destination] = anchors(destination)
                    if unquote(url.fragment) not in heading_cache[destination]:
                        failures.append(f"{path.relative_to(ROOT)}:{number}: missing heading {target}")

    for failure in failures:
        print(failure)
    print(f"Checked {checked} local links in {len(docs)} Markdown files")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

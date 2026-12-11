#!/usr/bin/env python3
from __future__ import annotations

import argparse
from datetime import date
from pathlib import Path
import posixpath
import re
from urllib.parse import urlsplit, urlunsplit

from check_doc_links import INLINE_LINK


ROOT = Path(__file__).resolve().parents[2]
VERSION = re.compile(r'^__version__ = "([0-9]+\.[0-9]+\.[0-9]+)"$', re.MULTILINE)
UNRELEASED = re.compile(r"^## \[Unreleased\][ \t]*$", re.MULTILINE)
RELEASE_HEADING = re.compile(r"^## \[([0-9]+\.[0-9]+\.[0-9]+)\][^\n]*$", re.MULTILINE)
REPOSITORY = "https://github.com/Stecken/trama"


def render_release_notes(changes: str, version: str) -> str:
    base = f"{REPOSITORY}/blob/v{version}/"

    def link_to_tag(match: re.Match[str]) -> str:
        group = 1 if match[1] is not None else 2
        target = urlsplit(match[group])
        if target.scheme or target.netloc or not target.path:
            return match[0]
        path = posixpath.normpath(target.path.lstrip("/"))
        destination = base + urlunsplit(("", "", path, target.query, target.fragment))
        start, stop = (offset - match.start() for offset in match.span(group))
        return match[0][:start] + destination + match[0][stop:]

    changes = INLINE_LINK.sub(link_to_tag, changes)
    return f"# TRAMA {version}\n\n{changes}\n\nSee the [changelog]({base}CHANGELOG.md) for release history.\n"


def prepare_release(root: Path, bump: str, release_date: date, *, dry_run: bool = False) -> str:
    version_path = root / "trama/__init__.py"
    changelog_path = root / "CHANGELOG.md"
    version_source = version_path.read_text(encoding="utf-8")
    changelog = changelog_path.read_text(encoding="utf-8")
    version_match = VERSION.search(version_source)
    unreleased = UNRELEASED.search(changelog)
    previous = RELEASE_HEADING.search(changelog, unreleased.end()) if unreleased else None
    if not version_match or not unreleased or not previous or previous[1] != version_match[1]:
        raise ValueError("package version and changelog must agree before preparing a release")

    changes = changelog[unreleased.end():previous.start()].strip()
    if not changes:
        raise ValueError("add the release changes under [Unreleased] in CHANGELOG.md first")

    parts = [int(part) for part in version_match[1].split(".")]
    index = ("major", "minor", "patch").index(bump)
    parts[index] += 1
    parts[index + 1:] = [0] * (2 - index)
    version = ".".join(map(str, parts))
    notes_path = root / f"docs/releases/v{version}.md"
    if notes_path.exists():
        raise ValueError(f"release notes already exist for {version}")

    if not dry_run:
        next_notes = render_release_notes(changes, version)
        next_changelog = (
            f"{changelog[:unreleased.end()]}\n\n## [{version}] — {release_date.isoformat()}\n\n"
            f"{changes}\n\n{changelog[previous.start():].rstrip()}\n"
            f"[{version}]: docs/releases/v{version}.md\n"
        )
        next_version = version_source[:version_match.start(1)] + version + version_source[version_match.end(1):]
        with notes_path.open("x", encoding="utf-8", newline="\n") as notes:
            notes.write(next_notes)
        changelog_path.write_text(next_changelog, encoding="utf-8", newline="\n")
        version_path.write_text(next_version, encoding="utf-8", newline="\n")
    return version


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare the next TRAMA version for review")
    parser.add_argument("bump", choices=("patch", "minor", "major"))
    parser.add_argument("--dry-run", action="store_true", help="show the next version without writing files")
    args = parser.parse_args()
    try:
        version = prepare_release(ROOT, args.bump, date.today(), dry_run=args.dry_run)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"{'Would prepare' if args.dry_run else 'Prepared'} TRAMA {version}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

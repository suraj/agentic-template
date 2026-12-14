"""Conventional Commit and stable release-tag policy for the starter."""

import argparse
import re
import sys


COMMIT_HEADER = re.compile(
    r"^(?P<type>[a-z][a-z0-9-]*)(?:\((?P<scope>[a-z0-9][a-z0-9._/-]*)\))?"
    r"(?P<breaking>!)?: (?P<description>\S.*)$"
)
STABLE_TAG = re.compile(r"^v(?P<major>0|[1-9][0-9]*)\.(?P<minor>0|[1-9][0-9]*)\.(?P<patch>0|[1-9][0-9]*)$")


def commit_type(message: str) -> str:
    """Return the commit type or raise for a nonconforming message."""
    lines = message.strip().splitlines()
    header = COMMIT_HEADER.fullmatch(lines[0]) if lines else None
    if not header:
        raise ValueError("Use '<type>(<scope>): <description>' (scope optional; add ! for breaking changes).")
    if len(lines) > 1 and lines[1].strip():
        raise ValueError("Separate the commit body from the subject with a blank line.")
    for line in lines[2:]:
        for prefix in ("BREAKING CHANGE:", "BREAKING-CHANGE:"):
            if line.startswith(prefix) and not line.removeprefix(prefix).strip():
                raise ValueError(f"Describe the breaking change after '{prefix}'.")
    return header.group("type")


def version(tag: str) -> tuple[int, int, int]:
    match = STABLE_TAG.fullmatch(tag)
    if not match:
        raise ValueError("Release tags must be stable SemVer, such as v0.1.0 or v1.0.0.")
    return tuple(int(match.group(part)) for part in ("major", "minor", "patch"))


def check_tag(candidate: str, existing: list[str]) -> None:
    proposed = version(candidate)
    if proposed == (0, 0, 0):
        raise ValueError("v0.0.0 is reserved for an unreleased build.")
    stable = [version(tag) for tag in existing if STABLE_TAG.fullmatch(tag)]
    if stable and proposed <= max(stable):
        latest = "v" + ".".join(map(str, max(stable)))
        raise ValueError(f"{candidate} must be newer than the latest release tag {latest}.")


def next_tag(previous: str, messages: list[str]) -> str | None:
    """Choose the next tag from commits since the previous stable release."""
    major, minor, patch = version(previous) if previous else (0, 0, 0)
    level = 0
    for message in messages:
        message = message.strip()
        kind = commit_type(message)
        header = COMMIT_HEADER.fullmatch(message.splitlines()[0])
        assert header is not None
        if header.group("breaking") or any(
            line.startswith(("BREAKING CHANGE:", "BREAKING-CHANGE:"))
            for line in message.splitlines()[2:]
        ):
            level = max(level, 3)
        elif kind == "feat":
            level = max(level, 2)
        elif kind in ("fix", "perf"):
            level = max(level, 1)
    if level and not previous:
        return "v0.1.0"
    if level == 3:
        return f"v{major + 1}.0.0"
    if level == 2:
        return f"v{major}.{minor + 1}.0"
    if level == 1:
        return f"v{major}.{minor}.{patch + 1}"
    return None


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    subcommands = parser.add_subparsers(dest="command", required=True)
    subcommands.add_parser("commit", help="Validate a Conventional Commit message from stdin")
    tags = subcommands.add_parser("tag", help="Validate a proposed release tag against existing tags")
    tags.add_argument("candidate")
    tags.add_argument("existing", nargs="*")
    next_release = subcommands.add_parser("next", help="Print the next tag from NUL-separated commit messages on stdin")
    next_release.add_argument("previous")
    args = parser.parse_args()
    try:
        if args.command == "commit":
            commit_type(sys.stdin.read())
        elif args.command == "tag":
            check_tag(args.candidate, args.existing)
        else:
            messages = [message for message in sys.stdin.buffer.read().decode().split("\0") if message.strip()]
            print(next_tag(args.previous, messages) or "")
    except ValueError as error:
        print(f"Release policy: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

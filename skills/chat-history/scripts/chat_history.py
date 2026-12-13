#!/usr/bin/env python3
"""Search past agent conversations.

Exit status: 0 found, 1 nothing found, 2 error.
"""

import argparse
import os
import re
import sys
from collections.abc import Sequence
from datetime import date, datetime

from adapters import ADAPTERS
from history import Adapter, Message, Role, Session

FOUND, NOT_FOUND, ERROR = 0, 1, 2
HITS_PER_SESSION = 3
SNIPPET_BEFORE, SNIPPET_AFTER = 60, 100
# Transcript text is untrusted: never send its escape sequences to a terminal.
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]")


class HistoryError(Exception):
    """The history could not be read as expected."""


def _positive(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {number}")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    search = commands.add_parser("search", help="find messages with all TERMs")
    search.add_argument("terms", nargs="+", metavar="TERM")
    search.add_argument("--regex", action="store_true", help="TERMs are regexes")
    search.add_argument("--role", type=Role, choices=list(Role))
    search.add_argument("--project", help="substring of the session directory")
    search.add_argument("--since", type=date.fromisoformat, metavar="YYYY-MM-DD")
    search.add_argument("--exclude", action="append", default=[], metavar="ID")
    search.add_argument(
        "--include-current",
        action="store_true",
        help="also search the session running this command",
    )
    search.add_argument("--limit", type=_positive, default=20, help="sessions shown")

    show = commands.add_parser("show", help="print one session")
    show.add_argument("session_id", metavar="ID", help="id or unique prefix")

    for command in (search, show):
        command.add_argument("--agent", choices=sorted(ADAPTERS))
    return parser


def _adapters(name: str | None) -> list[Adapter]:
    wanted = [name] if name else list(ADAPTERS)
    found = [a for a in (ADAPTERS[n]() for n in wanted) if a.available()]
    if not found:
        raise HistoryError(f"no chat history found for: {', '.join(wanted)}")
    return found


def _load(adapter: Adapter) -> list[Session]:
    history = adapter.load()
    if history.transcripts and not history.sessions:
        raise HistoryError(
            f"{adapter.name}: {history.transcripts} transcripts but no message "
            "parsed; the storage format may have changed"
        )
    if history.bad_records:
        print(
            f"{adapter.name}: skipped {history.bad_records} unreadable records",
            file=sys.stderr,
        )
    return history.sessions


def _originals(sessions: list[Session]) -> list[tuple[Session, list[Message]]]:
    """Give each copied message to one session: the one it was written in.

    Resuming or forking copies earlier messages, so the source starts at the
    same time as its copy and stops earlier.
    """

    def age(session: Session) -> tuple[datetime, datetime, str]:
        return (min(m.time for m in session.messages), session.updated, session.id)

    seen: set[str] = set()
    owned = []
    for session in sorted(sessions, key=age):
        owned.append((session, [m for m in session.messages if m.id not in seen]))
        seen.update(m.id for m in session.messages)
    return owned


def _clean(text: str) -> str:
    return _CONTROL.sub("", text)


def _header(session: Session) -> str:
    fields = (
        session.updated.strftime("%Y-%m-%d %H:%M"),
        session.agent,
        session.id,
        session.cwd,
        session.title,
    )
    return _clean("  ".join(" ".join(f.split()) for f in fields if f))


def _snippet(text: str, pattern: re.Pattern[str]) -> str:
    match = pattern.search(text)
    start = max(match.start() - SNIPPET_BEFORE, 0) if match else 0
    end = (match.end() if match else 0) + SNIPPET_AFTER
    return _clean(" ".join(text[start:end].split()))


def _matches(
    message: Message, patterns: Sequence[re.Pattern[str]], args: argparse.Namespace
) -> bool:
    if args.role and message.role is not args.role:
        return False
    if args.since and message.time.date() < args.since:
        return False
    return all(pattern.search(message.text) for pattern in patterns)


def _search(args: argparse.Namespace) -> int:
    patterns = [
        re.compile(term if args.regex else re.escape(term), re.IGNORECASE)
        for term in args.terms
    ]
    results: list[tuple[Session, list[Message]]] = []
    for adapter in _adapters(args.agent):
        excluded = set(args.exclude)
        current = adapter.current_session_id()
        if current and not args.include_current:
            excluded.add(current)
        for session, messages in _originals(_load(adapter)):
            if session.id in excluded:
                continue
            if args.project and args.project.lower() not in session.cwd.lower():
                continue
            hits = [m for m in messages if _matches(m, patterns, args)]
            if hits:
                results.append((session, hits))

    results.sort(key=lambda result: result[0].updated, reverse=True)
    for session, hits in results[: args.limit]:
        print(_header(session))
        for message in hits[:HITS_PER_SESSION]:
            print(f"  {message.role}: {_snippet(message.text, patterns[0])}")
        if len(hits) > HITS_PER_SESSION:
            print(f"  (+{len(hits) - HITS_PER_SESSION} more)")
    if len(results) > args.limit:
        hidden = len(results) - args.limit
        print(f"{hidden} older sessions not shown; raise --limit", file=sys.stderr)
    return FOUND if results else NOT_FOUND


def _show(args: argparse.Namespace) -> int:
    sessions = [s for a in _adapters(args.agent) for s in _load(a)]
    matches = [s for s in sessions if s.id == args.session_id] or [
        s for s in sessions if s.id.startswith(args.session_id)
    ]
    if not matches:
        print(f"no session with id {args.session_id}", file=sys.stderr)
        return NOT_FOUND
    if len(matches) > 1:
        candidates = "\n".join(_header(s) for s in matches)
        raise HistoryError(f"ambiguous id {args.session_id}:\n{candidates}")
    print(_header(matches[0]))
    for message in matches[0].messages:
        print(f"\n[{message.time:%Y-%m-%d %H:%M}] {message.role}:")
        print(_clean(message.text))
    return FOUND


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        return _search(args) if args.command == "search" else _show(args)
    except BrokenPipeError:
        raise  # an OSError, but the reader closing early is not a failure
    except re.error as error:
        print(f"bad regex {error.pattern!r}: {error}", file=sys.stderr)
    except (HistoryError, OSError) as error:
        print(error, file=sys.stderr)
    return ERROR


if __name__ == "__main__":
    try:
        status = main()
        sys.stdout.flush()  # surface a closed pipe here, not at exit
        sys.exit(status)
    except BrokenPipeError:  # output piped into head and the like
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        sys.exit(FOUND)

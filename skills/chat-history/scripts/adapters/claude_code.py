"""Claude Code transcripts: <config dir>/projects/<cwd slug>/<session>.jsonl.

The record format is internal to Claude Code and undocumented, so unknown
record types and fields are ignored. Subagent transcripts live one directory
deeper and are not read.
"""

import json
import os
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from history import History, Message, Role, Session

# Blocks the harness writes into user records; nobody typed them.
_HARNESS_BLOCK = re.compile(
    r"<(system-reminder|local-command-stdout|local-command-caveat|bash-stdout"
    r"|bash-stderr|task-notification|command-message)\b[^>]*>.*?</\1>",
    re.DOTALL,
)
# The text inside was pasted by the user and stays; only the wrapper goes.
_PASTE_TAG = re.compile(r"</?pasted_content\b[^>]*>")
_COMMAND_NAME = re.compile(r"<command-name>(.*?)</command-name>", re.DOTALL)
_COMMAND_ARGS = re.compile(r"<command-args>(.*?)</command-args>", re.DOTALL)
_BASH_INPUT = re.compile(r"<bash-input>(.*?)</bash-input>", re.DOTALL)


@dataclass(slots=True)
class _Transcript:
    id: str
    cwd: str = ""
    custom_title: str = ""
    ai_title: str = ""
    messages: list[Message] = field(default_factory=list)
    bad_records: int = 0


class ClaudeCode:
    name = "claude-code"

    def __init__(self, env: Mapping[str, str] = os.environ) -> None:
        config = env.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"
        self._root = Path(config) / "projects"
        self._current = env.get("CLAUDE_CODE_SESSION_ID")

    def available(self) -> bool:
        return self._root.is_dir()

    def current_session_id(self) -> str | None:
        return self._current

    def load(self) -> History:
        transcripts = [_read(path) for path in self._root.glob("*/*.jsonl")]
        return History(
            sessions=[
                Session(
                    agent=self.name,
                    id=t.id,
                    cwd=t.cwd,
                    title=t.custom_title or t.ai_title,
                    messages=tuple(t.messages),
                )
                for t in transcripts
                if t.messages
            ],
            transcripts=len(transcripts),
            bad_records=sum(t.bad_records for t in transcripts),
        )


def _records(path: Path, transcript: _Transcript) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8", errors="replace") as lines:
        for line in lines:
            try:
                record = json.loads(line)
            except json.JSONDecodeError:
                # An unterminated line is a live session still being written.
                if line.endswith("\n"):
                    transcript.bad_records += 1
                continue
            if isinstance(record, dict):
                yield record
            else:
                transcript.bad_records += 1


def _read(path: Path) -> _Transcript:
    transcript = _Transcript(id=path.stem)
    for record in _records(path, transcript):
        transcript.cwd = transcript.cwd or str(record.get("cwd") or "")
        kind = record.get("type")
        if kind == "custom-title":
            transcript.custom_title = str(record.get("customTitle") or "")
        elif kind == "ai-title":
            transcript.ai_title = str(record.get("aiTitle") or "")
        elif kind in (Role.USER, Role.ASSISTANT) and _is_conversation(record):
            try:
                _add_message(transcript, Role(kind), record)
            except (KeyError, TypeError, ValueError, AttributeError):
                transcript.bad_records += 1
    return transcript


def _is_conversation(record: dict[str, Any]) -> bool:
    flags = ("isMeta", "isSidechain", "isCompactSummary")
    if any(record.get(flag) for flag in flags):
        return False
    # Peer and task messages arrive as user records with a non-human origin.
    # Many typed prompts carry no origin at all.
    origin = record.get("origin")
    if record["type"] == Role.USER and origin:
        return isinstance(origin, dict) and origin.get("kind") == "human"
    return True


def _add_message(transcript: _Transcript, role: Role, record: dict[str, Any]) -> None:
    content = record["message"]["content"]
    if isinstance(content, str):
        text = content
    else:
        text = "\n".join(b["text"] for b in content if b.get("type") == "text")
    if role is Role.USER:
        text = _typed_text(text)
    if not text.strip():
        return
    message = Message(
        id=record["uuid"],
        role=role,
        time=datetime.fromisoformat(record["timestamp"]).astimezone(),
        text=text.strip(),
    )
    transcript.messages.append(message)


def _typed_text(text: str) -> str:
    """Reduce a user record to what the person typed."""
    text = _PASTE_TAG.sub("", _HARNESS_BLOCK.sub("", text))
    if name := _COMMAND_NAME.search(text):
        args = _COMMAND_ARGS.search(text)
        return f"/{name[1].strip().lstrip('/')} {args[1] if args else ''}"
    return _BASH_INPUT.sub(r"! \1", text)

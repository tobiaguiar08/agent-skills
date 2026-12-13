"""Agent-neutral model of a chat history, and the contract an adapter meets."""

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class Role(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"


@dataclass(frozen=True, slots=True)
class Message:
    """Text a person typed or the agent answered; no tool traffic."""

    id: str  # equal ids in two sessions mark a copied message
    role: Role
    time: datetime  # timezone-aware
    text: str


@dataclass(frozen=True, slots=True)
class Session:
    agent: str
    id: str
    cwd: str  # directory the session was started in
    title: str  # empty when the agent recorded none
    messages: tuple[Message, ...]  # never empty

    @property
    def updated(self) -> datetime:
        return max(message.time for message in self.messages)


@dataclass(frozen=True, slots=True)
class History:
    sessions: list[Session]
    transcripts: int  # stored transcripts found, parsed or not
    bad_records: int


class Adapter(Protocol):
    """One agent's storage. Only the adapter knows where and how it is kept."""

    name: str

    def available(self) -> bool:
        """True when this agent has a history store on this machine."""
        ...

    def load(self) -> History:
        """Read every session. Raises OSError when the store is unreadable."""
        ...

    def current_session_id(self) -> str | None:
        """Id of the session this process runs inside, if any."""
        ...

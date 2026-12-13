"""Registry of supported agents: add one module and one entry per agent."""

from collections.abc import Callable

from adapters.claude_code import ClaudeCode
from history import Adapter

ADAPTERS: dict[str, Callable[[], Adapter]] = {ClaudeCode.name: ClaudeCode}

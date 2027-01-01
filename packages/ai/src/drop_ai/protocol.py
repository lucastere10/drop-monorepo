from __future__ import annotations

from typing import Any, Literal, NotRequired, Protocol, TypedDict

Role = Literal["system", "user", "assistant", "tool"]


class ToolCall(TypedDict):
    """The model wants a function to run. Answer with a `tool` message with the same id."""

    id: str
    name: str
    arguments: dict[str, Any]
    # What the provider needs back with the answer. Only its own adapter reads it.
    extra: NotRequired[Any]


class Message(TypedDict):
    role: Role
    content: str
    # In an `assistant` message.
    tool_calls: NotRequired[list[ToolCall]]
    # In a `tool` message: which call it answers.
    tool_call_id: NotRequired[str]
    name: NotRequired[str]


class Tool(TypedDict):
    name: str
    description: str
    # JSON Schema of the arguments.
    parameters: dict[str, Any]


UseCase = Literal[
    "overview",
    "insights",
    "chat",
    "charts",
    "report",
    "report_chat",
]


class CompletionRequest(TypedDict):
    use: UseCase
    messages: list[Message]
    max_tokens: NotRequired[int]
    response_format: NotRequired[dict[str, Any]]
    tools: NotRequired[list[Tool]]


class CompletionResult(TypedDict):
    content: str
    provider: str
    model: str
    input_tokens: NotRequired[int]
    output_tokens: NotRequired[int]
    tool_calls: NotRequired[list[ToolCall]]


class LLMProvider(Protocol):
    name: str

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        tools: list[Tool] | None = None,
    ) -> CompletionResult: ...

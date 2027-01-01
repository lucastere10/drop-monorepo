from __future__ import annotations

import json
from typing import Any

from drop_ai.errors import REQUEST_TIMEOUT_SECONDS, classify_http_error
from drop_ai.profiles import apply_max_tokens, filter_completion_kwargs
from drop_ai.protocol import CompletionResult, Message, Tool


def _input(messages: list[Message]) -> list[dict[str, Any]]:
    """The conversation as the Responses API takes it."""
    out: list[dict[str, Any]] = []
    for message in messages:
        calls = message.get("tool_calls", [])
        # What the model thought before the calls goes back with them, as it came.
        kept = next((c["extra"]["openai_items"] for c in calls if _has_items(c)), None)
        if message["role"] == "tool":
            out.append(
                {
                    "type": "function_call_output",
                    "call_id": message.get("tool_call_id", ""),
                    "output": message["content"],
                }
            )
        elif kept:
            out += kept
        else:
            if message["content"]:
                out.append({"role": message["role"], "content": message["content"]})
            out += [
                {
                    "type": "function_call",
                    "call_id": call["id"],
                    "name": call["name"],
                    "arguments": json.dumps(call["arguments"], ensure_ascii=False),
                }
                for call in calls
            ]
    return out


def _has_items(call: dict[str, Any]) -> bool:
    return bool((call.get("extra") or {}).get("openai_items"))


def _arguments(text: str) -> dict[str, Any]:
    """The model writes this JSON and may get it wrong. Whoever runs the tool will say so."""
    try:
        value = json.loads(text or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("OpenAI API key is required")
        # Imported here: the SDK costs over a second, and most requests never call an LLM.
        from openai import OpenAI

        # LLMClient already retries and falls back; SDK retries would multiply the wait.
        self._client = OpenAI(api_key=api_key, timeout=REQUEST_TIMEOUT_SECONDS, max_retries=0)

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        tools: list[Tool] | None = None,
    ) -> CompletionResult:
        if tools or any(m.get("tool_calls") for m in messages):
            return self._with_tools(model, messages, max_tokens, tools)
        kwargs = filter_completion_kwargs(
            {"model": model, "messages": messages},
            provider=self.name,
            model=model,
        )
        kwargs = apply_max_tokens(
            kwargs, provider=self.name, model=model, max_tokens=max_tokens
        )
        if response_format is not None:
            kwargs["response_format"] = response_format

        try:
            resp = self._client.chat.completions.create(**kwargs)
        except Exception as exc:  # noqa: BLE001 — classify SDK errors
            msg = str(exc).lower()
            if max_tokens is not None and "max_tokens" in msg and "max_completion_tokens" in msg:
                kwargs.pop("max_tokens", None)
                kwargs["max_completion_tokens"] = max_tokens
                try:
                    resp = self._client.chat.completions.create(**kwargs)
                except Exception as retry_exc:  # noqa: BLE001 — classify SDK errors
                    self._raise_classified(retry_exc, model)
            else:
                self._raise_classified(exc, model)

        choice = resp.choices[0].message
        usage = resp.usage
        content = choice.content or ""
        result: CompletionResult = {
            "content": content,
            "provider": self.name,
            "model": model,
        }
        if usage is not None:
            result["input_tokens"] = usage.prompt_tokens or 0
            result["output_tokens"] = usage.completion_tokens or 0
        return result

    def _with_tools(
        self, model: str, messages: list[Message], max_tokens: int | None, tools: list[Tool] | None
    ) -> CompletionResult:
        """Chat Completions refuses tools in models that reason, so this uses Responses."""
        kwargs: dict[str, Any] = {
            "model": model,
            "input": _input(messages),
            # Nothing is kept by the provider, so the reasoning comes sealed and goes back with
            # the next message.
            "store": False,
            "include": ["reasoning.encrypted_content"],
        }
        if max_tokens is not None:
            kwargs["max_output_tokens"] = max_tokens
        if tools:
            kwargs["tools"] = [{"type": "function", "strict": False, **tool} for tool in tools]
        try:
            resp = self._client.responses.create(**kwargs)
        except Exception as exc:  # noqa: BLE001 — classify SDK errors
            if "encrypted" not in str(exc).lower():
                self._raise_classified(exc, model)
            # A model that does not reason has nothing to seal.
            kwargs.pop("include")
            try:
                resp = self._client.responses.create(**kwargs)
            except Exception as retry_exc:  # noqa: BLE001 — classify SDK errors
                self._raise_classified(retry_exc, model)
        result: CompletionResult = {
            "content": resp.output_text or "",
            "provider": self.name,
            "model": model,
        }
        calls = [item for item in resp.output if item.type == "function_call"]
        if calls:
            items = [item.model_dump(exclude_none=True) for item in resp.output]
            result["tool_calls"] = [
                {
                    "id": call.call_id,
                    "name": call.name,
                    "arguments": _arguments(call.arguments),
                    # Once is enough: the calls of one answer go back together.
                    **({"extra": {"openai_items": items}} if i == 0 else {}),
                }
                for i, call in enumerate(calls)
            ]
        if resp.usage is not None:
            result["input_tokens"] = resp.usage.input_tokens or 0
            result["output_tokens"] = resp.usage.output_tokens or 0
        return result

    def _raise_classified(self, exc: Exception, model: str) -> None:
        status = getattr(exc, "status_code", None)
        wrapped = classify_http_error(exc, provider=self.name, model=model, status_code=status)
        if wrapped is not None:
            raise wrapped from exc
        raise exc

from __future__ import annotations

from typing import Any

from drop_ai.errors import REQUEST_TIMEOUT_SECONDS, classify_http_error
from drop_ai.profiles import apply_max_tokens, filter_completion_kwargs
from drop_ai.protocol import CompletionResult, Message, Tool

# Gemini refuses a call without the signature it came with. This is the documented value for a call
# that another model made, which happens when the chain falls back in the middle of a conversation.
_NO_SIGNATURE = b"skip_thought_signature_validator"


def _parts(message: Message, types) -> list:
    if message["role"] == "tool":
        response = {"result": message["content"]}
        return [types.Part.from_function_response(name=message.get("name", ""), response=response)]
    parts = [types.Part.from_text(text=message["content"])] if message["content"] else []
    for call in message.get("tool_calls", []):
        part = types.Part.from_function_call(name=call["name"], args=call["arguments"])
        signature = (call.get("extra") or {}).get("gemini_signature")
        part.thought_signature = signature or _NO_SIGNATURE
        parts.append(part)
    return parts or [types.Part.from_text(text=" ")]


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str):
        if not api_key:
            raise ValueError("Gemini API key is required")
        # Imported here: the SDK costs over a second, and most requests never call an LLM.
        from google import genai
        from google.genai import types

        self._client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_SECONDS * 1000),
        )

    def complete(
        self,
        *,
        model: str,
        messages: list[Message],
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
        tools: list[Tool] | None = None,
    ) -> CompletionResult:
        from google.genai import types

        system_parts = [m["content"] for m in messages if m["role"] == "system"]
        contents: list[types.Content] = []
        for m in messages:
            if m["role"] == "system":
                continue
            role = "model" if m["role"] == "assistant" else "user"
            parts = _parts(m, types)
            # The answers to calls made together must go back together.
            if m["role"] == "tool" and contents and contents[-1].parts[0].function_response:
                contents[-1].parts.extend(parts)
            else:
                contents.append(types.Content(role=role, parts=parts))

        config_kwargs = filter_completion_kwargs({}, provider=self.name, model=model)
        config_kwargs = apply_max_tokens(
            config_kwargs, provider=self.name, model=model, max_tokens=max_tokens
        )
        if system_parts:
            config_kwargs["system_instruction"] = "\n\n".join(system_parts)
        if response_format is not None:
            config_kwargs["response_mime_type"] = "application/json"
        if tools:
            config_kwargs["tools"] = [
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(
                            name=tool["name"],
                            description=tool["description"],
                            parameters_json_schema=tool["parameters"],
                        )
                        for tool in tools
                    ]
                )
            ]

        config = types.GenerateContentConfig(**config_kwargs) if config_kwargs else None
        try:
            resp = self._client.models.generate_content(
                model=model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            status = getattr(exc, "code", None)
            wrapped = classify_http_error(exc, provider=self.name, model=model, status_code=status)
            if wrapped is not None:
                raise wrapped from exc
            raise

        candidate = resp.candidates[0] if getattr(resp, "candidates", None) else None
        found = (candidate.content.parts if candidate and candidate.content else None) or []
        calls = [part for part in found if part.function_call]
        # With a call in the answer, `resp.text` would warn about the parts that are not text.
        text = (
            "".join(p.text for p in found if p.text and not p.thought) if calls else resp.text or ""
        )
        result: CompletionResult = {
            "content": text,
            "provider": self.name,
            "model": model,
        }
        if calls:
            result["tool_calls"] = [
                {
                    "id": part.function_call.id or f"call_{i}",
                    "name": part.function_call.name,
                    "arguments": dict(part.function_call.args or {}),
                    "extra": {"gemini_signature": part.thought_signature},
                }
                for i, part in enumerate(calls)
            ]
        usage = getattr(resp, "usage_metadata", None)
        if usage is not None:
            result["input_tokens"] = getattr(usage, "prompt_token_count", 0) or 0
            result["output_tokens"] = getattr(usage, "candidates_token_count", 0) or 0
        return result

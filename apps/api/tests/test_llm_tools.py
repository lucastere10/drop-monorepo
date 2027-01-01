"""Tool calls, as each provider takes them. Shapes only: nothing here calls a provider."""

import json
from types import SimpleNamespace as Obj

from drop_ai.providers.gemini_provider import GeminiProvider
from drop_ai.providers.openai_provider import OpenAIProvider

TOOL = {"name": "sum", "description": "Adds", "parameters": {"type": "object", "properties": {}}}


class _Item(Obj):
    def model_dump(self, **_):
        return dict(self.__dict__)


def _openai(*outputs):
    asked = []

    def create(**kwargs):
        asked.append(kwargs)
        return outputs[len(asked) - 1]

    provider = OpenAIProvider("key")
    provider._client = Obj(responses=Obj(create=create))
    return provider, asked


def test_openai_gives_back_what_the_model_thought():
    usage = Obj(input_tokens=5, output_tokens=2)
    thought = _Item(type="reasoning", id="r1", encrypted_content="sealed")
    call = _Item(type="function_call", call_id="c1", name="sum", arguments='{"a": 1}')
    provider, asked = _openai(
        Obj(output=[thought, call], output_text="", usage=usage),
        Obj(output=[], output_text="1", usage=usage),
    )
    messages = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]
    first = provider.complete(model="gpt-5.6-luna", messages=messages, tools=[TOOL])
    assert first["tool_calls"][0]["arguments"] == {"a": 1}
    assert asked[0]["store"] is False and asked[0]["tools"][0]["name"] == "sum"

    messages += [
        {"role": "assistant", "content": "", "tool_calls": first["tool_calls"]},
        {"role": "tool", "tool_call_id": "c1", "name": "sum", "content": "1"},
    ]
    last = provider.complete(model="gpt-5.6-luna", messages=messages)
    assert last["content"] == "1" and "tool_calls" not in last
    assert [i.get("type", i.get("role")) for i in asked[1]["input"]] == [
        "system", "user", "reasoning", "function_call", "function_call_output",
    ]
    assert "tools" not in asked[1]


def test_openai_survives_arguments_that_are_not_json():
    call = _Item(type="function_call", call_id="c1", name="sum", arguments="{oops")
    provider, _ = _openai(Obj(output=[call], output_text="", usage=None))
    made = provider.complete(model="m", messages=[{"role": "user", "content": "q"}], tools=[TOOL])
    assert made["tool_calls"][0]["arguments"] == {}


def test_openai_takes_a_call_that_another_provider_made():
    provider, asked = _openai(Obj(output=[], output_text="ok", usage=None))
    call = {"id": "c1", "name": "sum", "arguments": {"a": 1}, "extra": {"gemini_signature": b"x"}}
    provider.complete(
        model="m",
        messages=[
            {"role": "assistant", "content": "", "tool_calls": [call]},
            {"role": "tool", "tool_call_id": "c1", "name": "sum", "content": "1"},
        ],
    )
    sent = asked[0]["input"]
    assert json.loads(sent[0]["arguments"]) == {"a": 1} and sent[1]["output"] == "1"


def test_gemini_keeps_the_signature_and_groups_the_answers():
    from google.genai import types

    asked = []

    def generate(**kwargs):
        asked.append(kwargs)
        part = types.Part.from_function_call(name="sum", args={"a": 1})
        part.thought_signature = b"sig"
        content = types.Content(role="model", parts=[part, part])
        return types.GenerateContentResponse(candidates=[types.Candidate(content=content)])

    provider = GeminiProvider("key")
    provider._client = Obj(models=Obj(generate_content=generate))
    messages = [{"role": "user", "content": "q"}]
    made = provider.complete(model="gemini-3.5-flash", messages=messages, tools=[TOOL])
    assert [c["arguments"] for c in made["tool_calls"]] == [{"a": 1}, {"a": 1}]
    messages.append({"role": "assistant", "content": "", "tool_calls": made["tool_calls"]})
    messages += [
        {"role": "tool", "tool_call_id": c["id"], "name": "sum", "content": "1"}
        for c in made["tool_calls"]
    ]
    provider.complete(model="gemini-3.5-flash", messages=messages, tools=[TOOL])
    user, model, tools = asked[1]["contents"]
    assert (user.role, model.role, tools.role) == ("user", "model", "user")
    assert model.parts[0].thought_signature == b"sig"
    assert len(tools.parts) == 2 and tools.parts[1].function_response.name == "sum"

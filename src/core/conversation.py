"""Chat message assembly and OpenAI tool-call protocol validation.

The conversation keeps two views:

* raw messages: exactly what the provider returned, including reasoning fields
  and unknown extensions;
* wire messages: the sanitized view sent back to the provider.

Reasoning text is never destroyed in the raw view. Whether it is replayed to
the provider is controlled by `reasoning_replay`.
"""

from __future__ import annotations

import copy
import json
from collections.abc import Iterable, Mapping
from typing import Any

from .errors import InvalidArgument
from .models import ReasoningReplay
from ..utils import json_dumps

REASONING_KEYS = ("reasoning_content", "reasoning")
ASSISTANT_WIRE_KEYS = {"role", "content", "name", "tool_calls", "function_call", "refusal", "audio"}


def _as_mapping(message: Any) -> dict[str, Any]:
    if isinstance(message, Mapping):
        return copy.deepcopy(dict(message))
    if hasattr(message, "model_dump"):
        dumped = message.model_dump(exclude_none=True)
        if isinstance(dumped, dict):
            return copy.deepcopy(dumped)
    raise InvalidArgument(f"unsupported chat message type: {type(message).__name__}")


def _sanitize_tool_call(tool_call: Any) -> dict[str, Any]:
    if isinstance(tool_call, Mapping):
        data = dict(tool_call)
    elif hasattr(tool_call, "model_dump"):
        data = tool_call.model_dump(exclude_none=True)
    else:
        raise InvalidArgument(f"unsupported tool_call type: {type(tool_call).__name__}")

    call_id = data.get("id")
    if not isinstance(call_id, str) or not call_id:
        raise InvalidArgument("tool_call.id must be a non-empty string")
    if "type" not in data:
        raise InvalidArgument("tool_call.type is required and must be 'function'")
    call_type = data.get("type")
    if call_type != "function":
        raise InvalidArgument(f"unsupported tool_call.type: {call_type!r}")

    function = data.get("function")
    if not isinstance(function, Mapping):
        raise InvalidArgument("tool_call.function must be an object")
    name = function.get("name")
    if not isinstance(name, str) or not name:
        raise InvalidArgument("tool_call.function.name must be a non-empty string")
    arguments = function.get("arguments", "")
    if not isinstance(arguments, str):
        arguments = json_dumps(arguments)
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def _assistant_tool_calls(message: Mapping[str, Any]) -> list[dict[str, Any]]:
    raw = message.get("tool_calls") or []
    if not isinstance(raw, Iterable):
        raise InvalidArgument("assistant.tool_calls must be an array")
    return [_sanitize_tool_call(item) for item in raw]


def _normalize_assistant(message: Mapping[str, Any]) -> dict[str, Any]:
    role = message.get("role")
    if role != "assistant":
        raise InvalidArgument("assistant message must have role='assistant'")
    content = message.get("content")
    if content is not None and not isinstance(content, str):
        content = str(content)
    tool_calls = _assistant_tool_calls(message)
    normalized: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls:
        normalized["tool_calls"] = tool_calls
    if message.get("name") is not None:
        normalized["name"] = message["name"]
    if message.get("function_call") is not None:
        normalized["function_call"] = message["function_call"]
    if message.get("refusal") is not None:
        normalized["refusal"] = message["refusal"]
    if message.get("audio") is not None:
        normalized["audio"] = message["audio"]
    for key in REASONING_KEYS:
        if message.get(key) is not None:
            normalized[key] = message[key]
    # Preserve unknown provider extension fields in the raw view only.
    for key, value in message.items():
        if key not in normalized:
            normalized[key] = value
    return normalized


def _wire_tool_content(payload: Any) -> str:
    if isinstance(payload, str):
        return payload
    return json_dumps(payload)


def validate_messages(messages: Iterable[Mapping[str, Any]]) -> None:
    """Validate the OpenAI tool-call sequence.

    Rules:
    * every assistant tool call must be answered by exactly one tool message;
    * tool messages must match a pending tool_call_id;
    * no assistant/user/system message may appear while calls are pending;
    * duplicate tool_call_ids in one assistant message are rejected.
    """

    pending: set[str] = set()
    for index, message in enumerate(messages):
        role = message.get("role")
        if role in {"system", "user"}:
            if pending:
                raise InvalidArgument(
                    f"message {index}: {role} message arrived before tool results {sorted(pending)}"
                )
            content = message.get("content")
            if not isinstance(content, str):
                raise InvalidArgument(f"message {index}: {role}.content must be a string")
            continue

        if role == "assistant":
            if pending:
                raise InvalidArgument(
                    f"message {index}: assistant message arrived before tool results {sorted(pending)}"
                )
            content = message.get("content")
            if content is not None and not isinstance(content, str):
                raise InvalidArgument(f"message {index}: assistant.content must be string or null")
            raw_calls = message.get("tool_calls") or []
            if not isinstance(raw_calls, Iterable) or isinstance(raw_calls, (str, bytes)):
                raise InvalidArgument(f"message {index}: assistant.tool_calls must be an array")
            ids: list[str] = []
            for call in raw_calls:
                if not isinstance(call, Mapping):
                    raise InvalidArgument(f"message {index}: tool_call must be an object")
                call_id = call.get("id")
                if not isinstance(call_id, str) or not call_id:
                    raise InvalidArgument(f"message {index}: tool_call.id must be a non-empty string")
                if "type" not in call:
                    raise InvalidArgument(
                        f"message {index}: tool_call.type is required and must be 'function'"
                    )
                if call.get("type") != "function":
                    raise InvalidArgument(f"message {index}: unsupported tool_call.type")
                function = call.get("function")
                if not isinstance(function, Mapping):
                    raise InvalidArgument(f"message {index}: tool_call.function must be an object")
                if not isinstance(function.get("name"), str) or not function["name"]:
                    raise InvalidArgument(f"message {index}: tool_call.function.name is required")
                arguments = function.get("arguments", "")
                if not isinstance(arguments, str):
                    raise InvalidArgument(f"message {index}: tool_call.function.arguments must be a string")
                ids.append(call_id)
            if len(ids) != len(set(ids)):
                raise InvalidArgument(f"message {index}: duplicate tool_call_id in assistant message")
            pending.update(ids)
            continue

        if role == "tool":
            if not pending:
                raise InvalidArgument(f"message {index}: orphan tool message")
            call_id = message.get("tool_call_id")
            if not isinstance(call_id, str) or not call_id:
                raise InvalidArgument(f"message {index}: tool.tool_call_id must be a non-empty string")
            if call_id not in pending:
                raise InvalidArgument(
                    f"message {index}: tool_call_id {call_id!r} does not match pending calls {sorted(pending)}"
                )
            content = message.get("content")
            if not isinstance(content, str):
                raise InvalidArgument(f"message {index}: tool.content must be a string")
            pending.remove(call_id)
            continue

        raise InvalidArgument(f"message {index}: unsupported role {role!r}")

    if pending:
        raise InvalidArgument(f"conversation ended with unanswered tool calls: {sorted(pending)}")


class Conversation:
    def __init__(self, system_prompt: str | None = None) -> None:
        self._messages: list[dict[str, Any]] = []
        if system_prompt:
            self.add_system(system_prompt)

    def add_system(self, content: str) -> None:
        if not isinstance(content, str):
            raise InvalidArgument("system content must be a string")
        self._messages.append({"role": "system", "content": content})

    def add_user(self, content: str) -> None:
        if not isinstance(content, str):
            raise InvalidArgument("user content must be a string")
        self._messages.append({"role": "user", "content": content})

    def add_assistant(self, message: Any) -> None:
        self._messages.append(_normalize_assistant(_as_mapping(message)))

    def add_tool_result(self, tool_call_id: str, payload: Any) -> None:
        if not isinstance(tool_call_id, str) or not tool_call_id:
            raise InvalidArgument("tool_call_id must be a non-empty string")
        self._messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "content": _wire_tool_content(payload),
            }
        )

    @property
    def messages(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._messages)

    def raw_messages(self) -> list[dict[str, Any]]:
        return copy.deepcopy(self._messages)

    def validate(self) -> None:
        validate_messages(self._messages)

    def build_wire_messages(self, reasoning_mode: ReasoningReplay = "tool_loop") -> list[dict[str, Any]]:
        self.validate()
        last_user_index = -1
        for index, message in enumerate(self._messages):
            if message.get("role") == "user":
                last_user_index = index

        wire: list[dict[str, Any]] = []
        for index, message in enumerate(self._messages):
            role = message.get("role")
            if role in {"system", "user"}:
                wire.append({"role": role, "content": message["content"]})
                continue
            if role == "tool":
                wire.append(
                    {
                        "role": "tool",
                        "tool_call_id": message["tool_call_id"],
                        "content": message["content"],
                    }
                )
                continue
            if role == "assistant":
                item: dict[str, Any] = {"role": "assistant", "content": message.get("content")}
                for key in ("name", "tool_calls", "function_call", "refusal", "audio"):
                    if message.get(key) is not None:
                        item[key] = copy.deepcopy(message[key])
                if "tool_calls" not in item and item.get("content") is None:
                    item["content"] = ""
                replay_reasoning = reasoning_mode == "always" or (
                    reasoning_mode == "tool_loop" and index >= last_user_index
                )
                if replay_reasoning:
                    for key in REASONING_KEYS:
                        if message.get(key) is not None:
                            item[key] = message[key]
                wire.append(item)
                continue
            raise InvalidArgument(f"unsupported role in conversation: {role!r}")

        validate_messages(wire)
        return wire

    def __len__(self) -> int:
        return len(self._messages)

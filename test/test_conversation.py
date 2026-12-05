from __future__ import annotations

import pytest

from src.core.conversation import Conversation, validate_messages
from src.core.errors import InvalidArgument


def _assistant_call(call_id: str = "call_1") -> dict:
    return {
        "role": "assistant",
        "content": None,
        "tool_calls": [
            {
                "id": call_id,
                "type": "function",
                "function": {"name": "echo", "arguments": "{}"},
            }
        ],
    }


def test_valid_tool_call_sequence() -> None:
    messages = [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "hello"},
        _assistant_call(),
        {"role": "tool", "tool_call_id": "call_1", "content": "{}"},
        {"role": "assistant", "content": "done"},
    ]
    validate_messages(messages)


def test_orphan_tool_message_is_rejected() -> None:
    with pytest.raises(InvalidArgument):
        validate_messages([{"role": "tool", "tool_call_id": "missing", "content": "{}"}])


def test_missing_tool_result_is_rejected() -> None:
    with pytest.raises(InvalidArgument):
        validate_messages(
            [
                {"role": "user", "content": "hello"},
                _assistant_call(),
            ]
        )


def test_duplicate_tool_call_id_is_rejected() -> None:
    message = _assistant_call()
    message["tool_calls"] = [message["tool_calls"][0], message["tool_calls"][0]]
    with pytest.raises(InvalidArgument):
        validate_messages([{"role": "user", "content": "hello"}, message])


def test_reasoning_replayed_within_tool_loop() -> None:
    conversation = Conversation("system")
    conversation.add_user("first")
    conversation.add_assistant({**_assistant_call(), "reasoning_content": "r1"})
    conversation.add_tool_result("call_1", {"ok": True})
    wire = conversation.build_wire_messages("tool_loop")
    assert wire[-2]["role"] == "assistant"
    assert wire[-2]["reasoning_content"] == "r1"


def test_reasoning_stripped_across_user_turns_but_kept_raw() -> None:
    conversation = Conversation("system")
    conversation.add_user("first")
    conversation.add_assistant({**_assistant_call(), "reasoning_content": "r1"})
    conversation.add_tool_result("call_1", {"ok": True})
    conversation.add_user("second")
    conversation.add_assistant({"role": "assistant", "content": "done", "reasoning_content": "r2"})

    wire = conversation.build_wire_messages("tool_loop")
    assert "reasoning_content" not in wire[2]
    assert wire[-1]["reasoning_content"] == "r2"

    raw = conversation.raw_messages()
    assert raw[2]["reasoning_content"] == "r1"
    assert raw[-1]["reasoning_content"] == "r2"


def test_never_mode_does_not_replay_reasoning_but_keeps_raw() -> None:
    conversation = Conversation("system")
    conversation.add_user("first")
    conversation.add_assistant({**_assistant_call(), "reasoning_content": "r1"})
    conversation.add_tool_result("call_1", {"ok": True})

    wire = conversation.build_wire_messages("never")
    assert all("reasoning_content" not in message for message in wire)
    assert conversation.raw_messages()[2]["reasoning_content"] == "r1"

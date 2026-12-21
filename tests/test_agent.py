"""The agent loop with a fake Groq client: no API key and no internet needed."""

import copy
from types import SimpleNamespace

import groq
import httpx
import pytest

import agent


def text_reply(text):
    return SimpleNamespace(content=text, tool_calls=None)


def tool_reply(*calls):
    """Build a model reply with one or more (tool name, JSON arguments) calls."""
    return SimpleNamespace(
        content=None,
        tool_calls=[
            SimpleNamespace(id=f"call_{i}", function=SimpleNamespace(name=name, arguments=arguments))
            for i, (name, arguments) in enumerate(calls)
        ],
    )


def api_error(error_class, status, headers=None):
    request = httpx.Request("POST", "https://example.test")
    response = httpx.Response(status, headers=headers, request=request)
    return error_class("fake error", response=response, body=None)


class FakeGroq:
    """Returns the given replies in order and remembers the messages it received."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.requests = []
        self.chat = SimpleNamespace(completions=self)

    def create(self, messages, **kwargs):
        self.requests.append(copy.deepcopy(messages))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(choices=[SimpleNamespace(message=reply)])


@pytest.fixture
def waits(monkeypatch):
    """Record the waiting times instead of really sleeping."""
    recorded = []
    monkeypatch.setattr(agent.time, "sleep", recorded.append)
    return recorded


def test_answer_without_tools():
    result = agent.run_agent("Hi", [], FakeGroq(text_reply("Hello!")))
    assert result == {"answer": "Hello!", "status": "ok", "tools_used": [], "retries": 0}


def test_two_tool_calls_in_one_reply():
    client = FakeGroq(
        tool_reply(
            ("get_ticket_price", '{"destination_city": "London"}'),
            ("check_flight_status", '{"flight_no": "ZZ102"}'),
        ),
        text_reply("Done"),
    )
    result = agent.run_agent("Price to London and status of ZZ102?", [], client)

    assert result["tools_used"] == ["get_ticket_price", "check_flight_status"]
    second_request = client.requests[1]
    # The assistant message appears once, followed by one result per tool call.
    assert [m["role"] for m in second_request] == ["system", "user", "assistant", "tool", "tool"]
    assert [m["tool_call_id"] for m in second_request[3:]] == ["call_0", "call_1"]
    assert "$650" in second_request[3]["content"]
    assert "Delayed" in second_request[4]["content"]


def test_second_round_of_tool_calls():
    client = FakeGroq(
        tool_reply(("get_ticket_price", '{"destination_city": "London"}')),
        tool_reply(("book_flight", '{"name": "Asha", "flight_no": "ZZ101", "passengers": 1}')),
        text_reply("Booked"),
    )
    result = agent.run_agent("Book the London flight for Asha", [], client)
    assert result["answer"] == "Booked"
    assert result["tools_used"] == ["get_ticket_price", "book_flight"]


@pytest.mark.parametrize(
    "name, arguments, expected",
    [
        ("fly_to_moon", "{}", "unknown tool"),
        ("get_ticket_price", "not json", "invalid arguments"),
        ("get_ticket_price", '{"wrong": "London"}', "invalid arguments"),
        ("get_ticket_price", "[1]", "invalid arguments"),
    ],
)
def test_bad_tool_call_is_reported_to_the_model(name, arguments, expected):
    client = FakeGroq(tool_reply((name, arguments)), text_reply("Sorry"))
    result = agent.run_agent("Hello", [], client)
    assert result["answer"] == "Sorry"
    assert expected in client.requests[1][-1]["content"]


def test_tool_loop_stops_after_max_rounds():
    call = tool_reply(("check_flight_status", '{"flight_no": "ZZ101"}'))
    client = FakeGroq(*[call] * 10)
    result = agent.run_agent("Loop", [], client)
    assert len(client.requests) == agent.MAX_TOOL_ROUNDS
    assert "could not finish" in result["answer"]


def test_history_is_trimmed_to_last_turns():
    history = []
    for i in range(15):
        history.append({"role": "user", "content": f"question {i}"})
        history.append({"role": "assistant", "content": f"answer {i}", "tools_used": []})
    client = FakeGroq(text_reply("ok"))
    agent.run_agent("new question", history, client)

    sent = client.requests[0]
    assert len(sent) == 1 + 2 * agent.MAX_TURNS + 1  # system + 10 turns + new message
    assert sent[1] == {"role": "user", "content": "question 5"}
    assert sent[-2] == {"role": "assistant", "content": "answer 14"}
    assert sent[-1]["content"] == "new question"


def test_short_history_is_not_changed():
    history = [{"role": "user", "content": "hi"}, {"role": "assistant", "content": "hello"}]
    assert agent.trim_history(history) == history


def test_rate_limit_is_retried_then_works(waits):
    limit = api_error(groq.RateLimitError, 429, {"retry-after": "3"})
    result = agent.run_agent("Hi", [], FakeGroq(limit, text_reply("Hello!")))
    assert result["answer"] == "Hello!"
    assert result["retries"] == 1
    assert waits == [3]


def test_rate_limit_gives_friendly_message_after_two_retries(waits):
    limit = api_error(groq.RateLimitError, 429)
    client = FakeGroq(limit, limit, limit)
    result = agent.run_agent("Hi", [], client)
    assert result["answer"] == agent.BUSY_MESSAGE
    assert result["status"] == "rate_limited"
    assert len(client.requests) == 3
    assert len(waits) == 2


def test_long_rate_limit_is_not_retried(waits):
    limit = api_error(groq.RateLimitError, 429, {"retry-after": "900"})
    result = agent.run_agent("Hi", [], FakeGroq(limit))
    assert result["answer"] == agent.BUSY_MESSAGE
    assert waits == []


@pytest.mark.parametrize(
    "error_class, code, status",
    [
        (groq.BadRequestError, 400, "bad_request"),
        (groq.AuthenticationError, 401, "api_error"),
        (groq.NotFoundError, 404, "api_error"),
    ],
)
def test_api_errors_do_not_crash(error_class, code, status):
    result = agent.run_agent("Hi", [], FakeGroq(api_error(error_class, code)))
    assert result["status"] == status


def test_missing_secrets_file_does_not_crash(monkeypatch):
    monkeypatch.delenv("SOME_MISSING_SETTING", raising=False)
    assert agent.get_setting("SOME_MISSING_SETTING", "default") == "default"

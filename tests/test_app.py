"""The Streamlit page, run without a browser."""

import pytest
from streamlit.testing.v1 import AppTest

import agent


@pytest.fixture
def fake_agent(monkeypatch):
    """Replace the real agent and record the history it receives."""
    calls = []

    def fake_run_agent(message, history):
        calls.append((message, len(history)))
        return {"answer": "It costs $650", "tools_used": ["get_ticket_price"], "status": "ok"}

    monkeypatch.setenv("GROQ_API_KEY", "fake-key")
    monkeypatch.setattr(agent, "run_agent", fake_run_agent)
    return calls


def open_app():
    app = AppTest.from_file("../streamlit_app.py", default_timeout=30).run()
    assert not app.exception
    return app


def test_missing_key_shows_setup_message(monkeypatch):
    monkeypatch.setattr(agent, "get_setting", lambda name, default=None: default)
    app = open_app()
    assert "GROQ_API_KEY is missing" in app.warning[0].value
    assert not app.chat_input


def test_chat_keeps_history_and_shows_tools(fake_agent):
    app = open_app()
    app.chat_input[0].set_value("Price to London?").run()
    app.chat_input[0].set_value("And Paris?").run()
    assert not app.exception
    assert fake_agent == [("Price to London?", 0), ("And Paris?", 2)]
    assert len(app.chat_message) == 4
    assert app.caption[0].value == "Tools used: get_ticket_price"
    assert app.chat_message[1].markdown[0].value == "It costs \\$650"


def test_example_and_clear_buttons(fake_agent):
    app = open_app()
    app.sidebar.button[0].click().run()
    assert fake_agent == [("How much is a ticket to London?", 0)]
    assert len(app.chat_message) == 2
    app.sidebar.button[-1].click().run()
    assert len(app.chat_message) == 0

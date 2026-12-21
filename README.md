# Airline Support Agent

[![CI](https://github.com/prat2411/airline-support-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/prat2411/airline-support-agent/actions/workflows/ci.yml)

An AI customer support agent for a demo airline. You chat with it in plain English, and it looks up fares, checks flights, makes and cancels bookings, explains baggage rules and opens support cases. It remembers the conversation, so follow-ups like "book it for 2 people" work.

**Live demo:** https://airline-support-agent.streamlit.app/

<!-- Screenshot: save one as docs/screenshot.png, then replace this line with ![Screenshot](docs/screenshot.png) -->

## How it works

```mermaid
flowchart LR
    UI["Streamlit chat UI"] --> Agent["Agent loop"]
    Agent <--> LLM["Groq LLM"]
    Agent <--> Tools["6 Python tools"]
    Tools <--> DB[("SQLite")]
```

1. The UI sends the new message and the chat history to the agent.
2. The agent asks the language model what to do. The model either answers or asks for one or more tools.
3. The agent runs those tools and gives the results back to the model. This repeats for up to 5 rounds.
4. The final answer appears in the chat, with the names of the tools that were used.

The model decides **which** tool to call, but the facts (prices, flight status, references) come from the database, not from the model.

## The 6 tools

| Tool | What it does |
|---|---|
| `get_ticket_price` | Finds the fare to a city and the flights that go there |
| `check_flight_status` | Returns the route, date and status of a flight |
| `book_flight` | Saves a booking and returns its reference |
| `cancel_booking` | Cancels a booking and explains the refund rule |
| `get_baggage_policy` | Returns the baggage allowance for a cabin class |
| `create_support_case` | Opens a case for a refund, complaint, lost bag or accessibility request |

## Memory

The chat history is kept in Streamlit's session state. With each new message, the agent sends the last 10 turns to the model. Older turns are dropped to stay inside the token limit. "Clear chat" or a page refresh starts a new conversation.

## Tech stack

Python 3.11, Streamlit, Groq API (`openai/gpt-oss-120b`) with tool calling, SQLite, pytest and GitHub Actions.

## Run locally

You need a free [Groq API key](https://console.groq.com/keys).

```bash
git clone https://github.com/prat2411/airline-support-agent.git
cd airline-support-agent
python -m venv .venv
.venv\Scripts\activate          # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env          # Mac/Linux: cp .env.example .env
streamlit run streamlit_app.py
```

Put your key in `.env` before the last step. The database is created automatically.

## Tests

The tests use a fake Groq client, so they need no API key or internet. They also run on every push with GitHub Actions.

```bash
pip install -r requirements-dev.txt
pytest
```

## Evaluation

[`eval/cases.jsonl`](eval/cases.jsonl) has 25 hand-written conversations. For each one, the script checks whether the agent used the right tools and whether the answer contains the expected fact.

```bash
python -m eval.run_eval
```

It calls the real Groq API and writes the scores to `eval/results.md`. No scores are published here yet.

## Project structure

```
streamlit_app.py   chat UI
agent.py           system prompt, memory, tool loop, rate-limit handling
tools.py           the 6 tools and their JSON schemas
db.py              SQLite tables and demo data
eval/              test conversations and scoring script
tests/             pytest tests
```

## Limitations

- All flights, fares and bookings are fake demo data.
- The Groq free tier has per-minute and daily limits. When they are reached, the app asks the user to try again later.
- Visitors to the live demo share one database, and it is reset when the app restarts.
- There is no login. Anyone who has a booking reference can cancel that booking.

import json
import os
import time
from datetime import date

import groq
import streamlit as st
from dotenv import load_dotenv

from tools import TOOL_REGISTRY, TOOL_SCHEMAS

load_dotenv()

DEFAULT_MODEL = "openai/gpt-oss-120b"
MAX_TURNS = 10
MAX_TOOL_ROUNDS = 5
MAX_RETRIES = 2
MAX_WAIT_SECONDS = 20

SYSTEM_PROMPT = """You are a polite customer support agent for a demo airline.
Today's date is {today}.

Rules:
- Only help with airline topics: fares, flights, bookings, baggage and support cases. Politely refuse anything else.
- Always use a tool for prices, flight status, bookings and baggage rules. Never guess or invent them.
- Before booking you need the passenger name, the flight number and the number of passengers. Ask for what is missing.
- Before cancelling you need the booking reference.
- For refunds, complaints, lost baggage and accessibility needs, open a support case and give the customer its reference.
- Keep answers short and include the exact numbers and references that the tools return."""

BUSY_MESSAGE = "The service is busy right now. Please try again in a minute."
ERROR_MESSAGE = "Sorry, I could not reach the AI service. Please try again later."
REPHRASE_MESSAGE = "Sorry, I could not process that. Could you say it in a different way?"


def get_setting(name, default=None):
    if os.getenv(name):
        return os.getenv(name)
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


def trim_history(history, max_turns=MAX_TURNS):
    user_positions = [i for i, message in enumerate(history) if message["role"] == "user"]
    if len(user_positions) <= max_turns:
        return history
    return history[user_positions[-max_turns]:]


def run_tool(name, arguments):
    if name not in TOOL_REGISTRY:
        return f"Error: unknown tool '{name}'. Available tools: {', '.join(TOOL_REGISTRY)}."
    try:
        return TOOL_REGISTRY[name](**json.loads(arguments))
    except (json.JSONDecodeError, TypeError):
        return f"Error: invalid arguments for {name}. Send a JSON object that matches the schema."


def call_groq(client, messages, stats):
    for attempt in range(MAX_RETRIES + 1):
        try:
            return client.chat.completions.create(
                model=get_setting("GROQ_MODEL", DEFAULT_MODEL),
                messages=messages,
                tools=TOOL_SCHEMAS,
                temperature=0,
            )
        except groq.RateLimitError as error:
            try:
                wait = float(error.response.headers.get("retry-after", 2))
            except ValueError:
                wait = 2
            if attempt == MAX_RETRIES or wait > MAX_WAIT_SECONDS:
                raise
            stats["retries"] += 1
            time.sleep(wait)


def run_agent(user_message, history, client=None):
    if client is None:
        client = groq.Groq(api_key=get_setting("GROQ_API_KEY"), max_retries=0, timeout=60)

    messages = [{"role": "system", "content": SYSTEM_PROMPT.format(today=date.today())}]
    messages += [{"role": m["role"], "content": m["content"]} for m in trim_history(history)]
    messages.append({"role": "user", "content": user_message})

    stats = {"tools_used": [], "retries": 0}
    try:
        answer = _tool_loop(client, messages, stats)
        status = "ok"
    except groq.RateLimitError:
        answer, status = BUSY_MESSAGE, "rate_limited"
    except groq.BadRequestError:
        answer, status = REPHRASE_MESSAGE, "bad_request"
    except groq.APIError:
        answer, status = ERROR_MESSAGE, "api_error"
    return {"answer": answer, "status": status, **stats}


def _tool_loop(client, messages, stats):
    for _ in range(MAX_TOOL_ROUNDS):
        reply = call_groq(client, messages, stats).choices[0].message
        if not reply.tool_calls:
            return reply.content or REPHRASE_MESSAGE

        messages.append({
            "role": "assistant",
            "content": reply.content or "",
            "tool_calls": [
                {
                    "id": call.id,
                    "type": "function",
                    "function": {
                        "name": call.function.name,
                        "arguments": call.function.arguments,
                    },
                }
                for call in reply.tool_calls
            ],
        })
        for call in reply.tool_calls:
            result = run_tool(call.function.name, call.function.arguments)
            messages.append({"role": "tool", "tool_call_id": call.id, "content": result})
            if call.function.name in TOOL_REGISTRY:
                stats["tools_used"].append(call.function.name)

    return "Sorry, I could not finish this request. Please try asking in smaller steps."

"""Streamlit chat UI for the airline support agent."""

import streamlit as st

from agent import get_setting, run_agent
from db import init_db

EXAMPLES = [
    "How much is a ticket to London?",
    "What is the status of flight ZZ102?",
    "Book flight ZZ101 for Asha Rao, 2 passengers",
    "What is the baggage allowance in economy?",
    "My bag did not arrive after flight ZZ108",
]

st.set_page_config(page_title="Airline Support Agent", page_icon="✈️")


@st.cache_resource  # runs once per app start, not on every click
def setup_database():
    init_db()


def show_message(message):
    with st.chat_message(message["role"]):
        # Streamlit treats text between two $ signs as maths, so escape them.
        st.markdown(message["content"].replace("$", "\\$"))
        if message.get("tools_used"):
            st.caption("Tools used: " + ", ".join(message["tools_used"]))


setup_database()
if "messages" not in st.session_state:
    st.session_state.messages = []

st.title("✈️ Airline Support Agent")
st.write("Ask about fares, flight status, bookings, baggage or refunds. All data is fake demo data.")

if not get_setting("GROQ_API_KEY"):
    st.warning(
        "GROQ_API_KEY is missing. Locally: copy .env.example to .env and add your free key "
        "from console.groq.com/keys. On Streamlit Cloud: add it under Settings > Secrets."
    )
    st.stop()

clicked_example = None
with st.sidebar:
    st.subheader("Try an example")
    for example in EXAMPLES:
        if st.button(example, width="stretch"):
            clicked_example = example
    st.divider()
    if st.button("Clear chat", type="primary", width="stretch"):
        st.session_state.messages = []

for message in st.session_state.messages:
    show_message(message)

prompt = st.chat_input("Type your question...") or clicked_example
if prompt:
    show_message({"role": "user", "content": prompt})
    with st.spinner("Checking..."):
        result = run_agent(prompt, st.session_state.messages)
    reply = {
        "role": "assistant",
        "content": result["answer"],
        "tools_used": result["tools_used"],
    }
    show_message(reply)
    st.session_state.messages += [{"role": "user", "content": prompt}, reply]

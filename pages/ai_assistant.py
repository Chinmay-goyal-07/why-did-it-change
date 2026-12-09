import streamlit as st

from ui.components import page_header

page_header("AI Business Assistant", "Ask why something changed in your shop.")

SUGGESTIONS = [
    "Why did my sales decrease this month?",
    "Which products are not selling?",
    "Which products should I restock?",
    "What caused my profit margin to decrease?",
]


def answer_question(question: str) -> str:
    """Stub answer. Replace with a call into analysis/insights.py later."""
    return (
        "*(Placeholder answer)*\n\n"
        f"You asked: **{question}**\n\n"
        "Once the analysis engine is connected, this will show what changed, "
        "which products or categories drove it, and the numbers behind it."
    )


if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Hi! Ask me why a number in your shop changed, or pick a question below.",
        }
    ]

st.write("Try asking:")
cols = st.columns(len(SUGGESTIONS))
for col, suggestion in zip(cols, SUGGESTIONS):
    if col.button(suggestion):
        st.session_state.pending = suggestion

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

prompt = st.chat_input("Ask about your sales, profit or stock...")
prompt = prompt or st.session_state.pop("pending", None)

if prompt:
    with st.chat_message("user"):
        st.markdown(prompt)
    reply = answer_question(prompt)
    with st.chat_message("assistant"):
        st.markdown(reply)
    st.session_state.messages.append({"role": "user", "content": prompt})
    st.session_state.messages.append({"role": "assistant", "content": reply})

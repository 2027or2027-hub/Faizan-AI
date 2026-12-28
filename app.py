import streamlit as st
from google import genai

st.set_page_config(
    page_title="FAIZAN AI",
    page_icon="🤖"
)

st.title("🤖 FAIZAN AI")
st.caption("Your Personal AI Assistant")

try:
    client = genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )
except Exception:
    st.error("API Key missing. Check Streamlit Secrets.")
    st.stop()

SYSTEM_PROMPT = """
You are FAIZAN AI, a helpful intelligent assistant.
Understand Urdu, Roman Urdu and English.
Reply in the user's language.
Help with coding, Python, maths and general knowledge.
Remember previous messages in the conversation.
Be clear, friendly and accurate.
"""

if "messages" not in st.session_state:
    st.session_state.messages = []

if st.button("🗑️ New Chat"):
    st.session_state.messages = []
    st.rerun()

for msg in st.session_state.messages:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask FAIZAN AI anything...")

if prompt:

    st.session_state.messages.append({
        "role": "user",
        "content": prompt
    })

    with st.chat_message("user"):
        st.markdown(prompt)

    history = [
        {
            "role": "user" if m["role"] == "user" else "model",
            "parts": [{"text": m["content"]}]
        }
        for m in st.session_state.messages
    ]

    with st.chat_message("assistant"):
        with st.spinner("FAIZAN AI is thinking..."):

            try:
                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=history,
                    config={
                        "system_instruction": SYSTEM_PROMPT,
                        "temperature": 0.7,
                        "max_output_tokens": 2048
                    }
                )

                answer = response.text

                if not answer:
                    answer = "Please try again."

                st.markdown(answer)

                st.session_state.messages.append({
                    "role": "assistant",
                    "content": answer
                })

            except Exception as e:
                st.error(f"Error: {e}")
                st.session_state.messages.pop()

st.divider()
st.caption("⚡ FAIZAN AI | Powered by Gemini")

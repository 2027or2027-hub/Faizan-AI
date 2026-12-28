import streamlit as st
from google import genai
from supabase import create_client
import uuid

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

    supabase = create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_SECRET_KEY"]
    )

except Exception as e:
    st.error(f"Connection Error: {e}")
    st.stop()

SYSTEM_PROMPT = """
You are FAIZAN AI, a helpful intelligent assistant.
Understand Urdu, Roman Urdu and English.
Reply in the user's language.
Help with coding, Python, maths and general knowledge.
Remember previous messages in the conversation.
Be clear, friendly and accurate.
"""

# Persistent chat ID
if "chat_id" not in st.session_state:

    chat_id = st.query_params.get("chat_id")

    if not chat_id:
        chat_id = str(uuid.uuid4())
        st.query_params["chat_id"] = chat_id

    st.session_state.chat_id = chat_id

# Load chat history
if "messages" not in st.session_state:

    try:
        result = (
            supabase.table("chat_history")
            .select("*")
            .eq("session_id", st.session_state.chat_id)
            .order("created_at")
            .execute()
        )

        st.session_state.messages = [
            {
                "role": m["role"],
                "content": m["content"]
            }
            for m in result.data
        ]

    except Exception as e:
        st.error(f"History Error: {e}")
        st.stop()

# New chat
if st.button("🗑️ New Chat"):

    st.session_state.chat_id = str(uuid.uuid4())
    st.session_state.messages = []

    st.query_params["chat_id"] = st.session_state.chat_id

    st.rerun()

# Display messages
for msg in st.session_state.messages:

    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

prompt = st.chat_input("Ask FAIZAN AI anything...")

if prompt:

    try:
        # Save user message
        supabase.table("chat_history").insert({
            "session_id": st.session_state.chat_id,
            "role": "user",
            "content": prompt
        }).execute()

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

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=history,
                    config={
                        "system_instruction": SYSTEM_PROMPT,
                        "temperature": 0.7,
                        "max_output_tokens": 2048
                    }
                )

                answer = response.text or "Please try again."

                st.markdown(answer)

        # Save AI response
        supabase.table("chat_history").insert({
            "session_id": st.session_state.chat_id,
            "role": "assistant",
            "content": answer
        }).execute()

        st.session_state.messages.append({
            "role": "assistant",
            "content": answer
        })

    except Exception as e:
        st.error(f"Error: {e}")

st.divider()
st.caption("⚡ FAIZAN AI | Powered by Gemini")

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

# Connections
try:
    if "supabase" not in st.session_state:
        st.session_state.supabase = create_client(
            st.secrets["SUPABASE_URL"],
            st.secrets["SUPABASE_KEY"]
        )

    supabase = st.session_state.supabase

    client = genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )

except Exception as e:
    st.error(f"Connection Error: {e}")
    st.stop()


# Authentication
if "user_id" not in st.session_state:

    st.subheader("Welcome to FAIZAN AI")

    login_tab, signup_tab = st.tabs(
        ["Login", "Sign Up"]
    )

    with login_tab:

        with st.form("login_form"):

            email = st.text_input("Email")
            password = st.text_input(
                "Password",
                type="password"
            )

            login = st.form_submit_button("Login")

            if login:

                try:
                    result = supabase.auth.sign_in_with_password({
                        "email": email,
                        "password": password
                    })

                    st.session_state.user_id = result.user.id

                    st.rerun()

                except Exception as e:
                    st.error(f"Login Error: {e}")

    with signup_tab:

        with st.form("signup_form"):

            email = st.text_input("Email", key="signup_email")

            password = st.text_input(
                "Password",
                type="password",
                key="signup_password"
            )

            signup = st.form_submit_button("Create Account")

            if signup:

                try:
                    result = supabase.auth.sign_up({
                        "email": email,
                        "password": password
                    })

                    if result.session:

                        st.session_state.user_id = result.user.id
                        st.success("Account created!")
                        st.rerun()

                    else:
                        st.success(
                            "Account created! Please verify your email, "
                            "then log in."
                        )

                except Exception as e:
                    st.error(f"Signup Error: {e}")

    st.stop()


# Logged-in user
user_id = st.session_state.user_id

if st.button("Logout"):

    supabase.auth.sign_out()

    for key in [
        "user_id",
        "chat_id",
        "messages",
        "loaded_chat_id"
    ]:
        st.session_state.pop(key, None)

    st.rerun()


SYSTEM_PROMPT = """
You are FAIZAN AI, a helpful intelligent assistant.
Understand Urdu, Roman Urdu and English.
Reply in the user's language.
Help with coding, Python, maths and general knowledge.
Remember previous messages in the conversation.
Be clear, friendly and accurate.
"""


# Chat ID
if "chat_id" not in st.session_state:

    chat_id = st.query_params.get("chat_id")

    if not chat_id:
        chat_id = str(uuid.uuid4())

    st.session_state.chat_id = chat_id
    st.query_params["chat_id"] = chat_id


# Load user-specific history
if st.session_state.get("loaded_chat_id") != st.session_state.chat_id:

    try:

        result = (
            supabase.table("chat_history")
            .select("*")
            .eq("user_id", user_id)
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

        st.session_state.loaded_chat_id = st.session_state.chat_id

    except Exception as e:
        st.error(f"History Error: {e}")
        st.stop()


# New Chat
if st.button("➕ New Chat"):

    st.session_state.chat_id = str(uuid.uuid4())
    st.session_state.messages = []

    st.query_params["chat_id"] = st.session_state.chat_id

    st.rerun()


# Display messages
for msg in st.session_state.messages:

    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])


# Chat input
prompt = st.chat_input("Ask FAIZAN AI anything...")

if prompt:

    try:

        supabase.table("chat_history").insert({
            "user_id": user_id,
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

        supabase.table("chat_history").insert({
            "user_id": user_id,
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

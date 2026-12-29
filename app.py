from urllib.parse import urlencode
import uuid

import streamlit as st
from google import genai
from supabase import create_client, ClientOptions
from supabase_auth import SyncSupportedStorage
from streamlit_cookies_manager import EncryptedCookieManager


# PAGE CONFIG

st.set_page_config(
    page_title="FAIZAN AI",
    page_icon="🤖",
    layout="wide"
)


# COOKIE STORAGE

cookies = EncryptedCookieManager(
    prefix="faizan-ai/",
    password=st.secrets["COOKIES_PASSWORD"]
)

if not cookies.ready():
    st.stop()


class CookieStorage(SyncSupportedStorage):

    def get_item(self, key: str) -> str | None:
        return cookies.get(key)

    def set_item(self, key: str, value: str) -> None:
        cookies[key] = value
        cookies.save()

    def remove_item(self, key: str) -> None:
        if key in cookies:
            del cookies[key]
            cookies.save()


# CONNECTIONS

try:
    if "supabase" not in st.session_state:

        options = ClientOptions(
            storage=CookieStorage(),
            flow_type="pkce"
        )

        st.session_state.supabase = create_client(
            st.secrets["SUPABASE_URL"],
            st.secrets["SUPABASE_KEY"],
            options=options
        )

    supabase = st.session_state.supabase

    client = genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )

except Exception as e:
    st.error(f"Connection Error: {type(e).__name__}: {e}")
    st.stop()


# GOOGLE OAUTH CALLBACK

if "code" in st.query_params:

    try:
        callback_url = (
            "https://faizan-ai.streamlit.app/?"
            + urlencode(dict(st.query_params))
        )

        supabase.auth.initialize_from_url(callback_url)

        session = supabase.auth.get_session()

        if session is None or session.user is None:
            st.error("Google Login failed. Session not found.")
            st.stop()

        st.session_state.user_id = session.user.id

        st.query_params.clear()

        st.success("Google Login Successful!")
        st.rerun()

    except Exception as e:
        st.error(
            f"Google Login Error: {type(e).__name__}: {e}"
        )
        st.stop()


# RESTORE LOGIN SESSION

if "user_id" not in st.session_state:

    try:
        session = supabase.auth.get_session()

        if session and session.user:
            st.session_state.user_id = session.user.id

    except Exception as e:
        st.warning(f"Session Restore Error: {e}")


# APP TITLE

st.title("🤖 FAIZAN AI")
st.caption("Your Personal AI Assistant")


# AUTHENTICATION

if "user_id" not in st.session_state:

    st.subheader("Welcome to FAIZAN AI")

    login_tab, signup_tab = st.tabs(
        ["Login", "Sign Up"]
    )

    with login_tab:

        if st.button(
            "Continue with Google",
            use_container_width=True
        ):

            try:
                result = supabase.auth.sign_in_with_oauth({
                    "provider": "google",
                    "options": {
                        "redirect_to": "https://faizan-ai.streamlit.app/"
                    }
                })

                st.link_button(
                    "Continue to Google",
                    result.url,
                    use_container_width=True
                )

            except Exception as e:
                st.error(
                    f"Google Error: {type(e).__name__}: {e}"
                )

        with st.form("login_form"):

            email = st.text_input("Email")

            password = st.text_input(
                "Password",
                type="password"
            )

            login = st.form_submit_button(
                "Login",
                use_container_width=True
            )

            if login:

                try:
                    result = supabase.auth.sign_in_with_password({
                        "email": email,
                        "password": password
                    })

                    if result.user:
                        st.session_state.user_id = result.user.id
                        st.rerun()
                    else:
                        st.error("Login failed. User not found.")

                except Exception as e:
                    st.error(f"Login Error: {e}")

    with signup_tab:

        with st.form("signup_form"):

            email = st.text_input(
                "Email",
                key="signup_email"
            )

            password = st.text_input(
                "Password",
                type="password",
                key="signup_password"
            )

            signup = st.form_submit_button(
                "Create Account",
                use_container_width=True
            )

            if signup:

                try:
                    result = supabase.auth.sign_up({
                        "email": email,
                        "password": password
                    })

                    if result.session and result.user:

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


# USER ID

user_id = st.session_state.user_id


# CHAT HISTORY

try:
    history_result = (
        supabase.table("chat_history")
        .select("*")
        .eq("user_id", user_id)
        .order("created_at")
        .execute()
    )

    all_messages = history_result.data or []

except Exception as e:
    st.error(f"History Error: {e}")
    all_messages = []


# GET AVAILABLE CHATS

chat_ids = []

for message in all_messages:

    chat_id = message["session_id"]

    if chat_id not in chat_ids:
        chat_ids.append(chat_id)


# SIDEBAR

with st.sidebar:

    st.title("💬 FAIZAN AI")

    if st.button("➕ New Chat", use_container_width=True):

        st.session_state.chat_id = str(uuid.uuid4())
        st.rerun()

    st.divider()

    st.subheader("Chat History")

    for index, saved_chat_id in enumerate(reversed(chat_ids)):

        if st.button(
            f"Chat {len(chat_ids) - index}",
            key=f"chat_{saved_chat_id}",
            use_container_width=True
        ):

            st.session_state.chat_id = saved_chat_id
            st.rerun()

    st.divider()

    if st.button("Logout", use_container_width=True):

        try:
            supabase.auth.sign_out()

        except Exception as e:
            st.warning(f"Logout warning: {e}")

        st.session_state.clear()
        st.rerun()


# CURRENT CHAT

if "chat_id" not in st.session_state:

    if chat_ids:
        st.session_state.chat_id = chat_ids[-1]

    else:
        st.session_state.chat_id = str(uuid.uuid4())


chat_id = st.session_state.chat_id


# LOAD CURRENT CHAT

current_messages = [
    message
    for message in all_messages
    if message["session_id"] == chat_id
]


# DISPLAY MESSAGES

for message in current_messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# SYSTEM PROMPT

SYSTEM_PROMPT = """
You are FAIZAN AI, a helpful personal AI assistant.

You can communicate in:
- English
- Urdu
- Roman Urdu

Reply in the language used by the user.

Give clear, accurate and helpful answers.
Keep answers easy to understand.
"""


# CHAT INPUT

prompt = st.chat_input("Message FAIZAN AI...")

if prompt:

    # SAVE USER MESSAGE

    try:
        supabase.table("chat_history").insert({
            "session_id": chat_id,
            "user_id": user_id,
            "role": "user",
            "content": prompt
        }).execute()

    except Exception as e:
        st.error(f"Message Save Error: {e}")
        st.stop()

    with st.chat_message("user"):
        st.markdown(prompt)


    # PREPARE GEMINI HISTORY

    gemini_history = []

    for message in current_messages:

        gemini_role = (
            "model"
            if message["role"] == "assistant"
            else "user"
        )

        gemini_history.append({
            "role": gemini_role,
            "parts": [
                {"text": message["content"]}
            ]
        })

    gemini_history.append({
        "role": "user",
        "parts": [
            {"text": prompt}
        ]
    })


    # GENERATE AI RESPONSE

    with st.chat_message("assistant"):

        try:
            with st.spinner("FAIZAN AI is thinking..."):

                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=gemini_history,
                    config={
                        "system_instruction": SYSTEM_PROMPT
                    }
                )

                answer = (
                    response.text
                    or "Sorry, I could not generate a response."
                )

                st.markdown(answer)


            # SAVE AI RESPONSE

            supabase.table("chat_history").insert({
                "session_id": chat_id,
                "user_id": user_id,
                "role": "assistant",
                "content": answer
            }).execute()

        except Exception as e:
            st.error(f"AI Error: {type(e).__name__}: {e}")

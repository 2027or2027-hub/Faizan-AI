from urllib.parse import urlencode
import uuid

import streamlit as st
from google import genai
from supabase import create_client, ClientOptions
from supabase_auth import SyncSupportedStorage
from streamlit_cookies_manager import EncryptedCookieManager


# PAGE CONFIG

st.set_page_config(
    page_title="FAIZAN AI - Free AI Assistant",
    page_icon="🤖",
    layout="wide"
)


# GEMINI CONNECTION

try:
    client = genai.Client(
        api_key=st.secrets["GEMINI_API_KEY"]
    )
except Exception as e:
    st.error(f"Gemini Connection Error: {e}")
    st.stop()


# GUEST SESSION

if "guest_mode" not in st.session_state:
    st.session_state.guest_mode = False

if "guest_messages" not in st.session_state:
    st.session_state.guest_messages = []

if "chat_id" not in st.session_state:
    st.session_state.chat_id = str(uuid.uuid4())


# COOKIE STORAGE
# Wait for the browser cookie component before creating Supabase.
# This is important because PKCE stores its verifier in this storage.

try:
    cookies = EncryptedCookieManager(
        prefix="faizan-ai/",
        password=st.secrets["COOKIES_PASSWORD"]
    )
except Exception as e:
    st.error(f"Cookie Storage Error: {e}")
    st.stop()

if not cookies.ready():
    st.info("Preparing secure login storage. Please wait...")
    st.stop()


class CookieStorage(SyncSupportedStorage):
    """
    Browser-cookie storage for Supabase Auth.

    Supabase can write several auth keys during one operation. Saving from
    every set_item/remove_item call creates duplicate Streamlit component
    keys, so changes are flushed once per script run instead.
    """

    def __init__(self, cookie_manager):
        self.cookie_manager = cookie_manager
        self.dirty = False
        self.verifier_read = False

    def get_item(self, key: str) -> str | None:
        value = self.cookie_manager.get(key)
        if "verifier" in key.lower() and value:
            self.verifier_read = True
        return value

    def set_item(self, key: str, value: str) -> None:
        self.cookie_manager[key] = value
        self.dirty = True

    def remove_item(self, key: str) -> None:
        if key in self.cookie_manager:
            del self.cookie_manager[key]
            self.dirty = True


cookie_storage = CookieStorage(cookies)


def flush_auth_cookies():
    """Persist Supabase auth-storage changes using one save call."""
    if cookie_storage.dirty:
        cookies.save()
        cookie_storage.dirty = False


# SUPABASE CONNECTION
# A fresh client on each Streamlit run ensures it uses the currently
# synchronized browser CookieManager, not a stale instance from an old run.

try:
    options = ClientOptions(
        storage=cookie_storage,
        flow_type="pkce"
    )

    supabase = create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"],
        options=options
    )

except Exception as e:
    st.error(f"Supabase Connection Error: {type(e).__name__}: {e}")
    st.stop()


# GOOGLE OAUTH CALLBACK

if not st.session_state.guest_mode and "code" in st.query_params:

    try:
        callback_url = (
            "https://faizan-ai.streamlit.app/?"
            + urlencode(dict(st.query_params))
        )

        # Complete the PKCE code exchange using the verifier saved in
        # the browser cookie when Google login was initiated.
        supabase.auth.initialize_from_url(callback_url)
        session = supabase.auth.get_session()

        # Save the new Supabase session before rerunning the app.
        flush_auth_cookies()

        if session is not None and getattr(session, "user", None) is not None:
            st.session_state.user_id = session.user.id
            st.query_params.clear()
            st.rerun()
        else:
            verifier_status = (
                "found"
                if cookie_storage.verifier_read
                else "not found"
            )
            st.error(
                "Google returned to FAIZAN AI, but Supabase did not restore "
                "a session. PKCE verifier was "
                f"{verifier_status} in browser storage."
            )

    except Exception as e:
        flush_auth_cookies()
        st.error(f"Google Login Error: {type(e).__name__}: {e}")


# RESTORE LOGIN

if (
    not st.session_state.guest_mode
    and "user_id" not in st.session_state
):

    try:
        session = supabase.auth.get_session()

        if session and session.user:
            st.session_state.user_id = session.user.id

    except Exception:
        pass

# Persist any token refresh/session restoration performed above.
flush_auth_cookies()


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


# APP TITLE AND INTRODUCTION

st.title("🤖 FAIZAN AI")
st.caption("Your Personal AI Assistant")

st.markdown(
    "FAIZAN AI is a free AI assistant for helpful conversations "
    "in English, Urdu, and Roman Urdu."
)


# AUTHENTICATION

if (
    "user_id" not in st.session_state
    and not st.session_state.guest_mode
):

    st.subheader("Welcome to FAIZAN AI")

    st.info("Choose how you want to continue.")

    # GUEST MODE

    if st.button(
        "🚀 Continue as Guest",
        use_container_width=True
    ):

        st.session_state.guest_mode = True
        st.session_state.chat_id = str(uuid.uuid4())
        st.session_state.guest_messages = []

        st.rerun()

    st.divider()

    login_tab, signup_tab = st.tabs(
        ["Login", "Sign Up"]
    )

    with login_tab:

        # GOOGLE LOGIN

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

                flush_auth_cookies()

                st.link_button(
                    "Open Google Login",
                    result.url,
                    use_container_width=True
                )

            except Exception as e:
                st.error(
                    f"Google Login Error: {type(e).__name__}: {e}"
                )

        # EMAIL LOGIN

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
                    flush_auth_cookies()
                    st.rerun()

                except Exception as e:
                    st.error(f"Login Error: {e}")

    # SIGN UP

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

            signup = st.form_submit_button("Create Account")

            if signup:

                try:
                    result = supabase.auth.sign_up({
                        "email": email,
                        "password": password
                    })

                    if result.session and result.user:

                        st.session_state.user_id = result.user.id
                        flush_auth_cookies()
                        st.rerun()

                    else:
                        st.success(
                            "Account created! Please verify your email."
                        )

                except Exception as e:
                    st.error(f"Signup Error: {e}")

    flush_auth_cookies()
    st.stop()


# USER MODE

is_guest = st.session_state.guest_mode

user_id = st.session_state.get("user_id")


# CHAT HISTORY

all_messages = []

if not is_guest:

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


# AVAILABLE CHATS

chat_ids = []

for message in all_messages:

    saved_id = message["session_id"]

    if saved_id not in chat_ids:
        chat_ids.append(saved_id)


# SIDEBAR

with st.sidebar:

    st.title("💬 FAIZAN AI")

    if is_guest:
        st.info("Guest Mode")

    else:
        st.success("Logged In")

    if st.button("➕ New Chat", use_container_width=True):

        st.session_state.chat_id = str(uuid.uuid4())

        if is_guest:
            st.session_state.guest_messages = []

        st.rerun()

    st.divider()

    # LOGGED-IN CHAT HISTORY

    if not is_guest:

        st.subheader("Chat History")

        for index, saved_chat_id in enumerate(reversed(chat_ids)):

            if st.button(
                f"Chat {len(chat_ids) - index}",
                key=f"chat_{saved_chat_id}",
                use_container_width=True
            ):

                st.session_state.chat_id = saved_chat_id
                st.rerun()

    else:
        st.caption("Guest chats are not permanently saved.")

    st.divider()

    # EXIT GUEST

    if is_guest:

        if st.button("Exit Guest Mode", use_container_width=True):

            st.session_state.clear()
            st.rerun()

    # LOGOUT

    else:

        if st.button("Logout", use_container_width=True):

            try:
                supabase.auth.sign_out()
            except Exception:
                pass

            flush_auth_cookies()
            st.session_state.clear()
            st.rerun()


# CURRENT CHAT

chat_id = st.session_state.chat_id


# LOAD MESSAGES

if is_guest:

    current_messages = st.session_state.guest_messages

else:

    current_messages = [
        message
        for message in all_messages
        if message["session_id"] == chat_id
    ]


# DISPLAY MESSAGES

for message in current_messages:

    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# CHAT INPUT

prompt = st.chat_input("Message FAIZAN AI...")


if prompt:

    # SAVE USER MESSAGE

    user_message = {
        "role": "user",
        "content": prompt
    }

    if is_guest:

        st.session_state.guest_messages.append(user_message)

    else:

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


    # GEMINI HISTORY

    gemini_history = []

    for message in current_messages:

        role = (
            "model"
            if message["role"] == "assistant"
            else "user"
        )

        gemini_history.append({
            "role": role,
            "parts": [{"text": message["content"]}]
        })

    gemini_history.append({
        "role": "user",
        "parts": [{"text": prompt}]
    })


    # GENERATE RESPONSE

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


            # SAVE ASSISTANT MESSAGE

            assistant_message = {
                "role": "assistant",
                "content": answer
            }

            if is_guest:

                st.session_state.guest_messages.append(
                    assistant_message
                )

            else:

                supabase.table("chat_history").insert({
                    "session_id": chat_id,
                    "user_id": user_id,
                    "role": "assistant",
                    "content": answer
                }).execute()

        except Exception as e:
            st.error(f"AI Error: {type(e).__name__}: {e}")

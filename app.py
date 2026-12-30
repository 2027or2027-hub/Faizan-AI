from urllib.parse import urlencode
import threading
import uuid

import streamlit as st
from google import genai
from supabase import create_client, ClientOptions
from supabase_auth import SyncSupportedStorage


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
    st.error(f"Gemini Connection Error: {type(e).__name__}: {e}")
    st.stop()


# GUEST SESSION

if "guest_mode" not in st.session_state:
    st.session_state.guest_mode = False

if "guest_messages" not in st.session_state:
    st.session_state.guest_messages = []

if "chat_id" not in st.session_state:
    st.session_state.chat_id = str(uuid.uuid4())


# SHARED AUTH STORAGE
#
# Supabase Python stores the PKCE verifier in its auth session storage.
# Streamlit reruns the script and OAuth returns in a new Streamlit session,
# so the verifier must live in storage shared across those script sessions.
#
# Each browser login gets a random namespace ID in the callback URL. The ID
# contains no access token; it only selects that login's server-side storage.

AUTH_PARAM = "faizan_auth"


def normalize_auth_id(value):
    if not value:
        return None
    try:
        return uuid.UUID(str(value)).hex
    except (ValueError, TypeError, AttributeError):
        return None


auth_storage_id = normalize_auth_id(
    st.query_params.get(AUTH_PARAM)
)

if auth_storage_id is None:
    auth_storage_id = normalize_auth_id(
        st.session_state.get("auth_storage_id")
    )

if auth_storage_id is None:
    auth_storage_id = uuid.uuid4().hex

st.session_state.auth_storage_id = auth_storage_id

# Keep the namespace in the page URL so a callback/new browser session can
# reconnect to the same server-side storage. It is not an access token.
if st.query_params.get(AUTH_PARAM) != auth_storage_id:
    st.query_params[AUTH_PARAM] = auth_storage_id


@st.cache_resource
def get_shared_auth_store():
    # One process-wide store, namespaced separately for each browser login.
    return {
        "values": {},
        "lock": threading.RLock()
    }


class SharedAuthStorage(SyncSupportedStorage):

    def __init__(self, shared_store, namespace):
        self.shared_store = shared_store
        self.prefix = f"{namespace}:"

    def get_item(self, key: str) -> str | None:
        full_key = self.prefix + key
        with self.shared_store["lock"]:
            return self.shared_store["values"].get(full_key)

    def set_item(self, key: str, value: str) -> None:
        full_key = self.prefix + key
        with self.shared_store["lock"]:
            self.shared_store["values"][full_key] = value

    def remove_item(self, key: str) -> None:
        full_key = self.prefix + key
        with self.shared_store["lock"]:
            self.shared_store["values"].pop(full_key, None)

    def clear_namespace(self) -> None:
        with self.shared_store["lock"]:
            keys = [
                key for key in self.shared_store["values"]
                if key.startswith(self.prefix)
            ]
            for key in keys:
                del self.shared_store["values"][key]


@st.cache_resource
def get_supabase_bundle(storage_namespace):
    shared_store = get_shared_auth_store()
    auth_storage = SharedAuthStorage(
        shared_store,
        storage_namespace
    )

    options = ClientOptions(
        storage=auth_storage,
        flow_type="pkce"
    )

    supabase_client = create_client(
        st.secrets["SUPABASE_URL"],
        st.secrets["SUPABASE_KEY"],
        options=options
    )

    return supabase_client, auth_storage


try:
    supabase, auth_storage = get_supabase_bundle(auth_storage_id)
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

        # This client uses the same shared auth storage namespace that was
        # used when Google login was started, so the PKCE verifier is present.
        supabase.auth.initialize_from_url(callback_url)

        session = supabase.auth.get_session()

        if session is not None and getattr(session, "user", None) is not None:
            st.session_state.user_id = session.user.id

            # Remove only the one-time authorization code. Keep faizan_auth
            # in the URL so the session can be restored after a page refresh.
            if "code" in st.query_params:
                del st.query_params["code"]

            st.rerun()

        else:
            st.error(
                "Google login returned to FAIZAN AI, but Supabase did not "
                "return a session. Please copy the complete error shown "
                "below, if one appears in Streamlit logs."
            )

    except Exception as e:
        st.error(f"Google Login Error: {type(e).__name__}: {e}")


# RESTORE LOGIN

if (
    not st.session_state.guest_mode
    and "user_id" not in st.session_state
):

    try:
        session = supabase.auth.get_session()

        if session is not None and getattr(session, "user", None) is not None:
            st.session_state.user_id = session.user.id

    except Exception:
        pass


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
                redirect_url = (
                    "https://faizan-ai.streamlit.app/"
                    f"?{AUTH_PARAM}={auth_storage_id}"
                )

                result = supabase.auth.sign_in_with_oauth({
                    "provider": "google",
                    "options": {
                        "redirect_to": redirect_url
                    }
                })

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
                    st.rerun()

                except Exception as e:
                    st.error(f"Login Error: {type(e).__name__}: {e}")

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
                        st.rerun()

                    else:
                        st.success(
                            "Account created! Please verify your email."
                        )

                except Exception as e:
                    st.error(f"Signup Error: {type(e).__name__}: {e}")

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

            auth_storage.clear_namespace()
            st.session_state.clear()
            st.query_params.clear()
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

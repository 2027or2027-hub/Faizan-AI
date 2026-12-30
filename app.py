from urllib.parse import urlencode
import uuid

import streamlit as st
from google import genai
from supabase import create_client, ClientOptions
from supabase_auth import SyncSupportedStorage


# PAGE CONFIG
st.set_page_config(
    page_title="FAIZAN AI - Free AI Assistant",
    page_icon="🤖",
    layout="wide",
)


# GEMINI CONNECTION
try:
    client = genai.Client(api_key=st.secrets["GEMINI_API_KEY"])
except Exception as e:
    st.error(f"Gemini Connection Error: {type(e).__name__}: {e}")
    st.stop()


# REQUIRED SUPABASE SETTINGS
try:
    SUPABASE_URL = st.secrets["SUPABASE_URL"]
    SUPABASE_PUBLIC_KEY = st.secrets["SUPABASE_KEY"]
    SUPABASE_SECRET_KEY = st.secrets["SUPABASE_SECRET_KEY"]
except Exception as e:
    st.error(
        "Supabase Secrets missing. Required: SUPABASE_URL, SUPABASE_KEY, "
        f"SUPABASE_SECRET_KEY. Details: {type(e).__name__}: {e}"
    )
    st.stop()


# GUEST SESSION
if "guest_mode" not in st.session_state:
    st.session_state.guest_mode = False
if "guest_messages" not in st.session_state:
    st.session_state.guest_messages = []
if "chat_id" not in st.session_state:
    st.session_state.chat_id = str(uuid.uuid4())


# AUTH FLOW NAMESPACE
AUTH_PARAM = "faizan_auth"


def normalize_auth_id(value):
    if not value:
        return None
    try:
        return uuid.UUID(str(value)).hex
    except (ValueError, TypeError, AttributeError):
        return None


auth_storage_id = normalize_auth_id(st.query_params.get(AUTH_PARAM))
if auth_storage_id is None:
    auth_storage_id = normalize_auth_id(st.session_state.get("auth_storage_id"))
if auth_storage_id is None:
    auth_storage_id = uuid.uuid4().hex

st.session_state.auth_storage_id = auth_storage_id
if st.query_params.get(AUTH_PARAM) != auth_storage_id:
    st.query_params[AUTH_PARAM] = auth_storage_id


# SERVER-SIDE DATABASE STORAGE FOR SUPABASE AUTH
# The secret key is used only by this server-side app. Never expose it in client code.
@st.cache_resource
def get_auth_storage_admin_client():
    return create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)


class DatabaseAuthStorage(SyncSupportedStorage):
    def __init__(self, admin_client, namespace):
        self.admin_client = admin_client
        self.prefix = f"{namespace}:"
        self.table_name = "faizan_auth_storage"

    def get_item(self, key: str) -> str | None:
        full_key = self.prefix + key
        result = (
            self.admin_client.table(self.table_name)
            .select("storage_value")
            .eq("storage_key", full_key)
            .limit(1)
            .execute()
        )
        rows = result.data or []
        return rows[0]["storage_value"] if rows else None

    def set_item(self, key: str, value: str) -> None:
        full_key = self.prefix + key
        self.admin_client.table(self.table_name).upsert(
            {
                "storage_key": full_key,
                "storage_value": value,
            },
            on_conflict="storage_key",
        ).execute()

    def remove_item(self, key: str) -> None:
        full_key = self.prefix + key
        (
            self.admin_client.table(self.table_name)
            .delete()
            .eq("storage_key", full_key)
            .execute()
        )

    def has_pkce_verifier(self) -> bool:
        result = (
            self.admin_client.table(self.table_name)
            .select("storage_key")
            .like("storage_key", f"{self.prefix}%")
            .execute()
        )
        return any(
            str(row.get("storage_key", "")).endswith("code-verifier")
            for row in (result.data or [])
        )

    def clear_namespace(self) -> None:
        (
            self.admin_client.table(self.table_name)
            .delete()
            .like("storage_key", f"{self.prefix}%")
            .execute()
        )


try:
    auth_admin_client = get_auth_storage_admin_client()
    auth_storage = DatabaseAuthStorage(auth_admin_client, auth_storage_id)

    # The normal app client continues to use the publishable/anon key.
    options = ClientOptions(storage=auth_storage, flow_type="pkce")
    supabase = create_client(
        SUPABASE_URL,
        SUPABASE_PUBLIC_KEY,
        options=options,
    )
except Exception as e:
    st.error(f"Supabase Connection Error: {type(e).__name__}: {e}")
    st.stop()


# GOOGLE OAUTH CALLBACK
if not st.session_state.guest_mode and "code" in st.query_params:
    oauth_code = st.query_params.get("code")
    print(
        "[FAIZAN AI AUTH] OAuth callback received; "
        f"namespace_present={bool(auth_storage_id)}; "
        f"pkce_verifier_present={auth_storage.has_pkce_verifier()}"
    )

    try:
        if not oauth_code:
            raise RuntimeError("OAuth callback did not contain an authorization code.")

        if not auth_storage.has_pkce_verifier():
            raise RuntimeError(
                "PKCE verifier was not found in the persistent Supabase storage. "
                "Start a fresh Google login and check the Supabase storage table."
            )

        exchange_result = supabase.auth.exchange_code_for_session(
            {"auth_code": oauth_code}
        )

        session = getattr(exchange_result, "session", None)
        user = getattr(exchange_result, "user", None)
        if user is None and session is not None:
            user = getattr(session, "user", None)

        if user is None:
            raise RuntimeError(
                "Supabase exchanged the code but returned no user session."
            )

        st.session_state.user_id = user.id
        # Keep the auth namespace URL parameter; it is harmless and helps
        # retain the same namespace if the app reruns.
        del st.query_params["code"]
        st.rerun()

    except Exception as e:
        print(f"[FAIZAN AI AUTH] Code exchange failed: {type(e).__name__}: {e}")
        st.error(f"Google Login Error: {type(e).__name__}: {e}")


# RESTORE LOGIN
if not st.session_state.guest_mode and "user_id" not in st.session_state:
    try:
        session = supabase.auth.get_session()
        if session is not None and getattr(session, "user", None) is not None:
            st.session_state.user_id = session.user.id
    except Exception as e:
        print(f"[FAIZAN AI AUTH] Session restore failed: {type(e).__name__}: {e}")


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
if "user_id" not in st.session_state and not st.session_state.guest_mode:
    st.subheader("Welcome to FAIZAN AI")
    st.info("Choose how you want to continue.")

    if st.button("🚀 Continue as Guest", use_container_width=True):
        st.session_state.guest_mode = True
        st.session_state.chat_id = str(uuid.uuid4())
        st.session_state.guest_messages = []
        st.rerun()

    st.divider()
    login_tab, signup_tab = st.tabs(["Login", "Sign Up"])

    with login_tab:
        if st.button("Continue with Google", use_container_width=True):
            try:
                redirect_url = (
                    "https://faizan-ai.streamlit.app/"
                    f"?{AUTH_PARAM}={auth_storage_id}"
                )
                result = supabase.auth.sign_in_with_oauth({
                    "provider": "google",
                    "options": {"redirect_to": redirect_url},
                })
                verifier_present = auth_storage.has_pkce_verifier()
                print(
                    "[FAIZAN AI AUTH] OAuth started; "
                    f"pkce_verifier_persisted={verifier_present}"
                )
                if not verifier_present:
                    st.error(
                        "Supabase did not persist the PKCE verifier. "
                        "Check the Streamlit logs and Supabase table."
                    )
                else:
                    st.link_button(
                        "Open Google Login",
                        result.url,
                        use_container_width=True,
                    )
            except Exception as e:
                st.error(f"Google Login Error: {type(e).__name__}: {e}")

        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            login = st.form_submit_button("Login")
            if login:
                try:
                    result = supabase.auth.sign_in_with_password({
                        "email": email,
                        "password": password,
                    })
                    st.session_state.user_id = result.user.id
                    st.rerun()
                except Exception as e:
                    st.error(f"Login Error: {type(e).__name__}: {e}")

    with signup_tab:
        with st.form("signup_form"):
            email = st.text_input("Email", key="signup_email")
            password = st.text_input(
                "Password", type="password", key="signup_password"
            )
            signup = st.form_submit_button("Create Account")
            if signup:
                try:
                    result = supabase.auth.sign_up({
                        "email": email,
                        "password": password,
                    })
                    if result.session and result.user:
                        st.session_state.user_id = result.user.id
                        st.rerun()
                    else:
                        st.success("Account created! Please verify your email.")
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
    if not is_guest:
        st.subheader("Chat History")
        for index, saved_chat_id in enumerate(reversed(chat_ids)):
            if st.button(
                f"Chat {len(chat_ids) - index}",
                key=f"chat_{saved_chat_id}",
                use_container_width=True,
            ):
                st.session_state.chat_id = saved_chat_id
                st.rerun()
    else:
        st.caption("Guest chats are not permanently saved.")

    st.divider()
    if is_guest:
        if st.button("Exit Guest Mode", use_container_width=True):
            st.session_state.clear()
            st.rerun()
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
        message for message in all_messages
        if message["session_id"] == chat_id
    ]


# DISPLAY MESSAGES
for message in current_messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])


# CHAT INPUT
prompt = st.chat_input("Message FAIZAN AI...")
if prompt:
    user_message = {"role": "user", "content": prompt}
    if is_guest:
        st.session_state.guest_messages.append(user_message)
    else:
        try:
            supabase.table("chat_history").insert({
                "session_id": chat_id,
                "user_id": user_id,
                "role": "user",
                "content": prompt,
            }).execute()
        except Exception as e:
            st.error(f"Message Save Error: {e}")
            st.stop()

    with st.chat_message("user"):
        st.markdown(prompt)

    gemini_history = []
    for message in current_messages:
        role = "model" if message["role"] == "assistant" else "user"
        gemini_history.append({
            "role": role,
            "parts": [{"text": message["content"]}],
        })
    gemini_history.append({
        "role": "user",
        "parts": [{"text": prompt}],
    })

    with st.chat_message("assistant"):
        try:
            with st.spinner("FAIZAN AI is thinking..."):
                response = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=gemini_history,
                    config={"system_instruction": SYSTEM_PROMPT},
                )
                answer = response.text or "Sorry, I could not generate a response."
                st.markdown(answer)

            assistant_message = {"role": "assistant", "content": answer}
            if is_guest:
                st.session_state.guest_messages.append(assistant_message)
            else:
                supabase.table("chat_history").insert({
                    "session_id": chat_id,
                    "user_id": user_id,
                    "role": "assistant",
                    "content": answer,
                }).execute()
        except Exception as e:
            st.error(f"AI Error: {type(e).__name__}: {e}")

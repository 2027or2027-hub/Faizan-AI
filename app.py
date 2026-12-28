
import streamlit as st

st.title("🤖 FAIZAN AI")

st.write("Welcome to FAIZAN AI!")

message = st.chat_input("Ask me anything")

if message:
    st.write("You:", message)
    st.write("FAIZAN AI: Hello! I received your message.")

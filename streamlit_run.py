import streamlit as st
from crew import RentalPropertyResearchRecommendationSystemCrew
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize the Crew only once
@st.cache_resource
def init_crew():
    return RentalPropertyResearchRecommendationSystemCrew().crew()

crew = init_crew()

# Streamlit Chat UI
st.set_page_config(page_title="🏠 Rental Property Research Assistant", page_icon="🏡", layout="centered")

st.title("🏠 Rental Property Research Assistant")
st.markdown("Chat with the assistant to get rental recommendations based on your preferences.")

# Initialize chat history in session state
if "messages" not in st.session_state:
    st.session_state["messages"] = [
        {"role": "assistant", "content": "Hi! 👋 Tell me your rental preferences (location, budget, requirements)."}
    ]

# Display chat messages
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# User input (chat-style)
if prompt := st.chat_input("Type your rental requirements here..."):
    # Add user message
    st.session_state["messages"].append({"role": "user", "content": prompt})

    # Extract structured inputs (simple parsing here)
    # In real use-case, you may want NLP parsing or structured input widgets
    inputs = {
        "location": "Bangalore, Indiranagar",   # default fallback
        "budget_range": "20000-30000",
        "preferences": prompt
    }

    # Show user message
    with st.chat_message("user"):
        st.markdown(prompt)

    # Generate response
    with st.chat_message("assistant"):
        with st.spinner("🔎 Finding best rental options..."):
            try:
                result = crew.kickoff(inputs=inputs)  # Run crew
                if isinstance(result, dict):
                    response_text = result.get("final_result", str(result))
                else:
                    response_text = str(result)
            except Exception as e:
                response_text = f"⚠️ Error: {e}"

            st.markdown(response_text)
            st.session_state["messages"].append({"role": "assistant", "content": response_text})

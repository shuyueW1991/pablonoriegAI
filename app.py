import streamlit as st
import time
import threading
from meeting_agent import MeetingAgent

# Set page config
st.set_page_config(
    page_title="PabloNoriegAI - Meeting Agent",
    page_icon="🎙️",
    layout="wide"
)

# Initialize session state for the agent
if 'agent' not in st.session_state:
    st.session_state.agent = MeetingAgent()
if 'is_listening' not in st.session_state:
    st.session_state.is_listening = False
if 'messages' not in st.session_state:
    st.session_state.messages = []

def start_agent():
    if not st.session_state.is_listening:
        st.session_state.agent.start_listening()
        st.session_state.is_listening = True

def stop_agent():
    if st.session_state.is_listening:
        st.session_state.agent.stop_listening()
        st.session_state.is_listening = False

# Sidebar for controls and transcript
with st.sidebar:
    st.title("Controls")
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("Start 🟢", disabled=st.session_state.is_listening, use_container_width=True):
            start_agent()
            st.rerun()
            
    with col2:
        if st.button("Stop 🔴", disabled=not st.session_state.is_listening, use_container_width=True):
            stop_agent()
            st.rerun()
            
    st.divider()
    
    status = "Listening..." if st.session_state.is_listening else "Idle"
    st.metric("Status", status)
    
    # Token Usage
    st.subheader("Token Usage")
    usage = st.session_state.agent.token_usage
    col_t1, col_t2, col_t3 = st.columns(3)
    col_t1.metric("Total", usage["total_tokens"])
    col_t2.metric("Input", usage["input_tokens"])
    col_t3.metric("Output", usage["output_tokens"])
    
    st.divider()
    
    # Voice Trigger Settings
    st.subheader("Settings")
    
    # Callback for Voice Cue
    def on_voice_cue_change():
        new_val = st.session_state.voice_cue_toggle
        st.session_state.agent.voice_cue_enabled = new_val
        st.toast(f"Voice Cue {'Enabled' if new_val else 'Disabled'}")

    # Toggle for Voice Cue
    st.checkbox("Enable Voice Cue", 
                value=st.session_state.agent.voice_cue_enabled, 
                key="voice_cue_toggle",
                on_change=on_voice_cue_change,
                help="If checked, the agent listens for the cue phrase.")

    # Callback for Voice Output
    def toggle_voice_output():
        new_state = not st.session_state.agent.voice_output_enabled
        st.session_state.agent.voice_output_enabled = new_state
        if not new_state:
            st.session_state.agent.stop_speaking()
            st.toast("Voice Output Muted")
        else:
            st.toast("Voice Output Enabled")

    # Voice Output Control (Play/Pause)
    voice_btn_label = "🔊 Voice Output: ON" if st.session_state.agent.voice_output_enabled else "🔇 Voice Output: OFF"
    st.button(voice_btn_label, use_container_width=True, on_click=toggle_voice_output)

    trigger_phrase = st.text_input("Cue Phrase", value=st.session_state.agent.trigger_phrase)
    if trigger_phrase != st.session_state.agent.trigger_phrase:
        st.session_state.agent.set_trigger_phrase(trigger_phrase)
        st.success(f"Trigger updated to: '{trigger_phrase}'")
    
    st.divider()
    
    # Live Transcript in Sidebar (Smaller)
    st.subheader("Live Transcript")
    
    # CSS for auto-scrolling container
    st.markdown("""
        <style>
        .transcript-box {
            height: 300px;
            overflow-y: auto;
            display: flex;
            flex-direction: column-reverse; /* Keep newest at bottom if using list */
        }
        </style>
    """, unsafe_allow_html=True)
    
    transcript_container = st.container(height=300)
    
    current_transcript = st.session_state.agent.transcript[st.session_state.agent.last_summarized_index:]
    with transcript_container:
        if not current_transcript and not st.session_state.agent.partial_transcript:
             st.info("No speech detected yet.")
        else:
            # Display full history in this view to show flow, or just recent? 
            # Request says "every new text appear at the bottom", implying a log.
            # Let's show all unsummarized transcript
            for text in current_transcript:
                st.text(f"• {text}")
            
            # Display partial result at the bottom
            if st.session_state.agent.partial_transcript:
                st.markdown(f"**... {st.session_state.agent.partial_transcript} ...**")
                
            # Auto-scroll hack using empty element
            st.empty()
            
    st.info("The agent listens to the meeting in the background. Ask questions below to interact.")

# Main Layout
st.title("🎙️ PabloNoriegAI Meeting Agent")

# Two columns: Summary | Interaction
col_summary, col_interaction = st.columns([1, 1])

with col_summary:
    st.subheader("Clean Summary")
    summary_container = st.container(height=600)
    
    with summary_container:
        if st.session_state.agent.summarized_context:
            st.markdown(st.session_state.agent.summarized_context)
        else:
            st.info("Waiting for summarization (updates every 30s)...")

with col_interaction:
    st.subheader("Chat with Pablo")
    
    # Show status if voice query is being processed
    if st.session_state.agent.processing_voice_query:
        with st.status("Pablo is thinking about your voice query...", state="running", expanded=True):
            st.write("Processing audio...")
            st.write("Consulting LLM...")
    
    # Chat interface
    chat_container = st.container(height=500)
    
    # Display chat history
    with chat_container:
        for message in st.session_state.messages:
            with st.chat_message(message["role"]):
                st.markdown(message["content"])

    # Input area
    if prompt := st.chat_input("Ask a question about the meeting..."):
        # Add user message to history
        st.session_state.messages.append({"role": "user", "content": prompt})
        with chat_container:
            with st.chat_message("user"):
                st.markdown(prompt)

        # Get response from agent
        with chat_container:
            with st.chat_message("assistant"):
                with st.spinner("Thinking..."):
                    response = st.session_state.agent.ask(prompt)
                    st.markdown(response)
        
        st.session_state.messages.append({"role": "assistant", "content": response})

# Auto-refresh logic for real-time transcript updates
if st.session_state.is_listening:
    # Check for voice responses
    if st.session_state.agent.pending_voice_responses:
        # Move pending responses to chat history
        while st.session_state.agent.pending_voice_responses:
            item = st.session_state.agent.pending_voice_responses.pop(0)
            st.session_state.messages.append({"role": "user", "content": f"🎤 {item['query']}"})
            st.session_state.messages.append({"role": "assistant", "content": item['response']})
        st.rerun()
    
    time.sleep(1)
    st.rerun()

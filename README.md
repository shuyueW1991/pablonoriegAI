# pablonoriegAI
pablonoriegAI is an AI that can interrupt and thinking in the meeting, based on aliyun ecosystem. 
pablo noriegAI gets its name from  Rick Ross oeuvre. You can check it out yourself. 
The repo requires aliyun dashscope key. You can have it in file like dashscope_key.secret.

The first stage is linguisitc, text and audio.
the images may be invovled later.

## Weixin

![Weixin Image](Weixin%20Image_20260219205842_214_77.jpg)

## Interaction

### Text Interaction
Use the chat input in the UI or terminal to ask questions about the meeting.

### Voice Interaction
You can cue the agent vocally during the meeting. 
The default trigger phrase is **"Pablo, my man"**, but this can be customized in the UI sidebar.

Example:
> "Pablo, my man, what do you think about the marketing strategy?"

### Features
- **Real-time Transcription**: Uses `qwen3-asr-flash-realtime` for fast and accurate speech-to-text.
  - *Speed Boost*: Now supports streaming partial results, so you see text appear instantly as you speak.
- **Live Summarization**: A dedicated "Clean Summary" window updates every 30 seconds with a concise overview.
- **Pablo Persona**: The agent interacts as "Pablo", a smart and helpful colleague.
- **Interactive Controls**:
  - **Enable Voice Cue**: Toggle whether the agent listens for the trigger phrase ("Pablo, my man").
  - **Enable Voice Output**: Toggle whether Pablo speaks his answers aloud.
- **Token Usage Tracking**: Real-time token consumption metrics in the sidebar.
- **Customizable Trigger**: Change the voice activation phrase on the fly.

## Voice Output (TTS)
The agent uses the system's built-in text-to-speech engine to read answers aloud.
- **Enabled by Default**: Pablo will speak whenever he answers a question (via text or voice cue).
- **Technology**: Uses `pyttsx3` python library to interface with the local OS speech engine (e.g., `NSSpeechSynthesizer` on macOS).

*Note: For a more premium experience, you can later upgrade to a cloud-based TTS model like CosyVoice.*

## Usage

1. **Set up Virtual Environment**:
   It is recommended to use a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install Dependencies**:
   Ensure you have `portaudio` installed (required for PyAudio on macOS):
   ```bash
   brew install portaudio
   ```
   Then install Python packages:
   ```bash
   pip install -r requirements.txt
   ```

3. **Run the Agent**:
   You can run the agent in two modes:

   **Mode 1: UI Interface (Recommended)**
   Launch the web interface to control the agent, view live transcript, and ask questions.
   
   Make sure to activate the virtual environment first:
   ```bash
   source .venv/bin/activate
   streamlit run app.py
   ```
   
   Or run directly using the virtual environment's executable:
   ```bash
   ./.venv/bin/streamlit run app.py
   ```
   
   **Mode 2: CLI Mode**
   Run the agent directly in the terminal.
   ```bash
   python meeting_agent.py
   ```

   The agent will start listening to your microphone.
   - Speak during the meeting. The agent transcribes in real-time.
   - Type a question in the terminal and press Enter to ask the agent about the meeting content.
   - Type `exit` or `quit` to stop the agent.


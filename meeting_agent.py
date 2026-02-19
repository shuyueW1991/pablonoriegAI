import os
import sys
import subprocess
import threading
import queue
import time
import signal
import base64
import pyaudio
import dashscope
from dashscope.audio.qwen_omni import OmniRealtimeConversation, MultiModality, OmniRealtimeCallback
from dashscope.audio.qwen_omni.omni_realtime import TranscriptionParams
from dashscope.audio.qwen_tts_realtime import QwenTtsRealtime, QwenTtsRealtimeCallback, AudioFormat
import requests
import tempfile

# Setup logging
import logging
logging.basicConfig(format='%(asctime)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

# Load API Key
def load_api_key():
    try:
        with open("dashscope_key.secret", "r") as f:
            content = f.read().strip()
            # Handle potential export format or just key
            if "DASHSCOPE_API_KEY=" in content:
                key = content.split("=")[1].strip().strip('"')
                return key
            return content
    except Exception as e:
        logger.error(f"Failed to load API key: {e}")
        sys.exit(1)

class TTSCallback(QwenTtsRealtimeCallback):
    def __init__(self, agent):
        self.agent = agent
        self.p = pyaudio.PyAudio()
        self.stream = self.p.open(format=pyaudio.paInt16,
                                  channels=1,
                                  rate=24000,
                                  output=True)
        self.complete_event = threading.Event()
        self.is_closed = False
        
    def on_open(self):
        logger.info("TTS Connection opened.")
        
    def on_close(self, code, msg):
        logger.info(f"TTS Connection closed: {code} {msg}")
        self.cleanup()
        
    def on_event(self, response):
        if self.is_closed:
            return
            
        try:
            event_type = response.get('type')
            if event_type == 'response.audio.delta':
                audio_b64 = response.get('delta')
                if audio_b64:
                    audio_data = base64.b64decode(audio_b64)
                    if self.agent.voice_output_enabled:
                        self.stream.write(audio_data)
            elif event_type == 'response.done':
                logger.info("TTS Response done.")
            elif event_type == 'session.finished':
                logger.info("TTS Session finished.")
                self.complete_event.set()
            elif event_type == 'error':
                logger.error(f"TTS Error: {response.get('message')}")
        except Exception as e:
            logger.error(f"Error handling TTS event: {e}")
            
    def wait_for_finished(self):
        self.complete_event.wait()
        
    def cleanup(self):
        if self.is_closed:
            return
            
        try:
            self.is_closed = True
            if self.stream.is_active():
                self.stream.stop_stream()
            self.stream.close()
            self.p.terminate()
        except Exception:
            pass
        finally:
            # Ensure any waiting threads are unblocked
            self.complete_event.set()

class MeetingAgentCallback(OmniRealtimeCallback):
    def __init__(self, agent):
        self.agent = agent
    
    def on_open(self):
        logger.info("ASR Connection opened.")
    
    def on_close(self, code, msg):
        logger.info(f"ASR Connection closed: {code} {msg}")
        
    def on_event(self, response):
        try:
            event_type = response.get('type')
            if event_type == 'conversation.item.input_audio_transcription.completed':
                text = response.get('transcript') or response.get('text')
                if text:
                    self.agent.add_transcript(text)
            elif event_type == 'conversation.item.input_audio_transcription.text': # Partial result (Aliyun specific)
                text = response.get('stash') or response.get('text')
                if text:
                    self.agent.update_partial_transcript(text)
            elif event_type == 'session.created':
                logger.info(f"Session created: {response['session']['id']}")
            elif event_type == 'error':
                 logger.error(f"ASR Error: {response.get('message')}")
        except Exception as e:
            logger.error(f"Error handling event: {e}")

class MeetingAgent:
    def __init__(self):
        self.api_key = load_api_key()
        dashscope.api_key = self.api_key
        self.transcript = []
        self.running = False
        self.conversation = None
        self.voice_response_callback = None
        self.pending_voice_responses = []
        self.trigger_phrase = "pablo, my man"
        self.partial_transcript = ""  # Store streaming/partial results
        self.summarized_context = ""
        self.last_summarized_index = 0
        self.summary_lock = threading.Lock()
        self.token_usage = {"total_tokens": 0, "input_tokens": 0, "output_tokens": 0}
        
        # Flags for controls
        self.voice_cue_enabled = False # Default off as requested
        self.voice_output_enabled = True
        self.processing_voice_query = 0 # Counter for active voice queries
        
        # Keep track of TTS process to kill it if needed
        self.current_tts_process = None
        self.current_tts_callback = None
        
        # Start background summarization thread
        self.summary_thread = threading.Thread(target=self._summary_loop)
        self.summary_thread.daemon = True
        self.summary_thread.start()
        
        # Initialize TTS engine for this process (Note: pyttsx3 might have issues in threads, using local init in speak method is safer or a dedicated thread)

    def stop_speaking(self):
        """Immediately stop any current speech output."""
        if self.current_tts_callback:
            try:
                self.current_tts_callback.cleanup()
                logger.info("Stopped TTS stream.")
            except Exception as e:
                logger.error(f"Error stopping TTS stream: {e}")
            finally:
                self.current_tts_callback = None

    def speak(self, text):
        """Speak the text using system voice."""
        # Stop any previous speech first
        self.stop_speaking()

        if not self.voice_output_enabled:
            return
            
        def _speak_worker(text_to_speak):
            try:
                # Initialize Realtime TTS
                callback = TTSCallback(self)
                self.current_tts_callback = callback
                synthesizer = QwenTtsRealtime(
                    model='qwen3-tts-flash-realtime',
                    callback=callback,
                )
                
                # Connect and start
                synthesizer.connect()
                synthesizer.update_session(
                    voice='Cherry',
                    response_format=AudioFormat.PCM_24000HZ_MONO_16BIT,
                    mode='server_commit'
                )
                
                # Send text
                # Split if very long, but realtime handles streaming text usually.
                # Just sending whole text for now as it's a response.
                synthesizer.append_text(text_to_speak)
                
                # Finish and wait
                synthesizer.finish()
                callback.wait_for_finished()
                
            except Exception as e:
                logger.error(f"TTS Error: {e}")
                
        # Start a new thread for speech to avoid blocking
        self.current_tts_process = threading.Thread(target=_speak_worker, args=(text,), daemon=True)
        self.current_tts_process.start()

    def set_trigger_phrase(self, phrase):
        self.trigger_phrase = phrase.lower().strip()

    def set_voice_response_callback(self, callback):
        self.voice_response_callback = callback

    def update_partial_transcript(self, text):
        """Update the streaming partial transcript."""
        self.partial_transcript = text
        sys.stdout.write(f"\r[Listening - Partial]: {text}")
        sys.stdout.flush()

    def add_transcript(self, text):
        self.partial_transcript = ""  # Clear partial when finalized
        self.transcript.append(text)
        sys.stdout.write(f"\r[Listening]: {text}\n> ")
        sys.stdout.flush()
        
        # Check for trigger phrase
        if self.voice_cue_enabled:
            # Normalize text for checking
            normalized_text = text.lower()
            trigger_phrase_clean = self.trigger_phrase.replace(",", "").replace(".", "").strip()
            
            if self.trigger_phrase in normalized_text or trigger_phrase_clean in normalized_text:
                logger.info("Trigger phrase detected!")
                # Extract the query
                # Find the position of the trigger
                idx = normalized_text.find(self.trigger_phrase)
                if idx == -1:
                    idx = normalized_text.find(trigger_phrase_clean)
                    length = len(trigger_phrase_clean)
                else:
                    length = len(self.trigger_phrase)
                
                # Get the content after the trigger
                query = text[idx + length:].strip()
                # Remove leading punctuation
                query = query.lstrip(",.!? ")
                
                if query:
                    logger.info(f"Voice query detected: {query}")
                    # Process the query in a separate thread to avoid blocking the ASR callback
                    self.processing_voice_query += 1
                    threading.Thread(target=self._process_voice_query, args=(query,)).start()
                else:
                    logger.info("Trigger detected but no query found.")

    def _summary_loop(self):
        while True:
            time.sleep(30)
            if self.running and self.transcript:
                self._summarize_transcript()

    def _summarize_transcript(self):
        with self.summary_lock:
            if len(self.transcript) <= self.last_summarized_index:
                return
            
            # Get new content to summarize
            new_content = "\n".join(self.transcript[self.last_summarized_index:])
            self.last_summarized_index = len(self.transcript)
        
        logger.info("Summarizing recent meeting content...")
        
        messages = [
            {'role': 'system', 'content': 'You are Pablo, a concise meeting summarizer. Provide a clean, updated summary of the meeting so far, incorporating the new segment into the existing summary. Keep it structured and easy to read.'},
            {'role': 'user', 'content': f"Existing Summary:\n{self.summarized_context}\n\nNew Segment:\n{new_content}"}
        ]
        
        try:
            response = dashscope.Generation.call(
                model="qwen-plus",
                messages=messages,
                result_format='message'
            )
            
            if response.status_code == 200:
                self.summarized_context = response.output.choices[0].message.content
                self._update_token_usage(response.usage)
                logger.info("Transcript summarized successfully.")
            else:
                logger.error(f"Summarization failed: {response.code} - {response.message}")
        except Exception as e:
            logger.error(f"Error during summarization: {e}")

    def _update_token_usage(self, usage):
        if usage:
            self.token_usage["total_tokens"] += usage.total_tokens
            self.token_usage["input_tokens"] += usage.input_tokens
            self.token_usage["output_tokens"] += usage.output_tokens
            logger.info(f"Token Usage Updated: {self.token_usage}")

    def _process_voice_query(self, query):
        try:
            response = self.ask(query)
            # Add to pending responses for polling consumers
            self.pending_voice_responses.append({
                "query": query,
                "response": response,
                "timestamp": time.time()
            })
            # Execute callback if set
            if self.voice_response_callback:
                try:
                    self.voice_response_callback(query, response)
                except Exception as e:
                    logger.error(f"Error in voice response callback: {e}")
        finally:
            if self.processing_voice_query > 0:
                self.processing_voice_query -= 1

    def start_listening(self):
        self.conversation = OmniRealtimeConversation(
            model='qwen3-asr-flash-realtime',
            url='wss://dashscope.aliyuncs.com/api-ws/v1/realtime',
            callback=MeetingAgentCallback(self)
        )
        
        self.running = True
        self.conversation.connect()
        
        transcription_params = TranscriptionParams(
            language='zh', 
            sample_rate=16000,
            input_audio_format="pcm"
        )
        
        self.conversation.update_session(
            output_modalities=[MultiModality.TEXT],
            enable_input_audio_transcription=True,
            transcription_params=transcription_params
        )
        
        self.audio_thread = threading.Thread(target=self._audio_loop)
        self.audio_thread.daemon = True
        self.audio_thread.start()
        logger.info("Meeting Agent started listening...")

    def _audio_loop(self):
        p = pyaudio.PyAudio()
        try:
            stream = p.open(format=pyaudio.paInt16,
                            channels=1,
                            rate=16000,
                            input=True,
                            frames_per_buffer=3200)
        except Exception as e:
            logger.error(f"Failed to open microphone: {e}")
            self.running = False
            return

        logger.info("Microphone stream started.")
        
        while self.running:
            try:
                data = stream.read(3200, exception_on_overflow=False)
                audio_b64 = base64.b64encode(data).decode('ascii')
                self.conversation.append_audio(audio_b64)
            except Exception as e:
                logger.error(f"Audio read error: {e}")
                break
        
        stream.stop_stream()
        stream.close()
        p.terminate()

    def stop_listening(self):
        self.running = False
        if self.conversation:
            self.conversation.close()

    def ask(self, question):
        # if not self.transcript:
        #    return "I haven't heard anything yet."
            
        # Use summarized context + recent transcript
        recent_transcript = "\n".join(self.transcript[self.last_summarized_index:])
        
        # Log summary usage for verification
        if self.summarized_context:
            logger.info(f"Using summarized context (length {len(self.summarized_context)}) for answer generation.")
        else:
            logger.info("No summarized context available yet; using only recent transcript.")
            
        full_context = f"Previous Summary:\n{self.summarized_context}\n\nRecent Transcript:\n{recent_transcript}"
        
        messages = [
            {'role': 'system', 'content': 'You are Pablo, a smart, helpful, and slightly witty meeting assistant. You speak in a casual but professional tone, like a helpful colleague. Summarize and understand the meeting content provided in the transcript to answer the user\'s question. Keep your answer concise and under 200 words.'},
            {'role': 'user', 'content': f"Meeting Context:\n{full_context}\n\nUser Question: {question}"}
        ]
        
        try:
            response = dashscope.Generation.call(
                model="qwen-plus",
                messages=messages,
                result_format='message'
            )
            
            if response.status_code == 200:
                self._update_token_usage(response.usage)
                answer = response.output.choices[0].message.content
                # Trigger voice output
                self.speak(answer)
                return answer
            else:
                return f"LLM Error: {response.code} - {response.message}"
        except Exception as e:
            return f"Error calling LLM: {e}"

def main():
    agent = MeetingAgent()
    try:
        agent.start_listening()
        
        print("\n=== Meeting Agent Initialized ===")
        print("The agent is listening to the meeting.")
        print("Type your question and press Enter to cue the agent.")
        print("Type 'exit' or 'quit' to stop.\n")
        
        while True:
            try:
                user_input = input("> ")
                if user_input.strip().lower() in ['exit', 'quit']:
                    break
                
                if user_input.strip():
                    print("\nAgent is thinking...")
                    answer = agent.ask(user_input)
                    print(f"\nAgent: {answer}\n")
            except KeyboardInterrupt:
                break
                
    finally:
        print("\nStopping agent...")
        agent.stop_listening()
        print("Agent stopped.")

if __name__ == "__main__":
    main()

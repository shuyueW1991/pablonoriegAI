import os
import dashscope
from dashscope.audio.tts import SpeechSynthesizer

def load_api_key():
    try:
        with open("dashscope_key.secret", "r") as f:
            content = f.read().strip()
            if "DASHSCOPE_API_KEY=" in content:
                key = content.split("=")[1].strip().strip('"')
                return key
            return content
    except Exception as e:
        print(f"Failed to load API key: {e}")
        return None

dashscope.api_key = load_api_key()

text = "Hello, this is a test of the Qwen TTS synthesizer."

try:
    # Try the standard SpeechSynthesizer
    # Note: qwen3-tts-flash might not be supported by this class if it's new, or it might be.
    # The comment in the template mentioned dashscope.audio.qwen_tts.SpeechSynthesizer
    # Let's try that one if it exists.
    try:
        from dashscope.audio.qwen_tts import SpeechSynthesizer as QwenSpeechSynthesizer
        print("Using QwenSpeechSynthesizer")
        synthesizer = QwenSpeechSynthesizer
    except ImportError:
        print("Using standard SpeechSynthesizer")
        synthesizer = SpeechSynthesizer

    result = synthesizer.call(
        model='qwen3-tts-flash',
        text=text,
        voice='Cherry'
    )
    
    print("Result type:", type(result))
    # print("Result:", result) # Might be binary
    if hasattr(result, 'get_audio_data'):
        audio_data = result.get_audio_data()
        print(f"Got audio data, length: {len(audio_data)}")
    elif isinstance(result, bytes):
         print(f"Got bytes, length: {len(result)}")
    else:
        print("Result attributes:", dir(result))

except Exception as e:
    print(f"Error: {e}")

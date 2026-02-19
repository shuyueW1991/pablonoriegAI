import os
import dashscope
import json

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

text = "Hello, this is a test of the Qwen TTS system."

try:
    # Try the method from the template
    response = dashscope.MultiModalConversation.call(
        model="qwen3-tts-flash",
        api_key=dashscope.api_key,
        text=text,
        voice="Cherry"
    )
    
    print("Response type:", type(response))
    print("Response:", response)
    
    if hasattr(response, 'output'):
        print("Output:", response.output)
        if response.output.choices:
            print("Choice 0:", response.output.choices[0])
            
except Exception as e:
    print(f"Error: {e}")

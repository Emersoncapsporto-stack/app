"""One-time generator: poker action callouts (Fold/Check/Call/Raise/All-in) via OpenAI TTS. Not used at runtime."""
import asyncio
import os

from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "assets", "sounds")
WORDS = {"fold": "Fold!", "check": "Check!", "call": "Call!", "raise": "Raise!", "allin": "All in!"}


async def main():
    from emergentintegrations.llm.openai import OpenAITextToSpeech
    tts = OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"])
    for name, text in WORDS.items():
        audio = await tts.generate_speech(
            text=text, model="gpt-4o-mini-tts", voice="nova", response_format="mp3",
            instructions="Energetic casino poker dealer announcing the player's action, short and clear.")
        with open(os.path.join(OUT, f"p_{name}.mp3"), "wb") as f:
            f.write(audio)
        print("ok", name, len(audio))


asyncio.run(main())

"""One-time generator: truco voice lines v2 (pt-BR, playful) in a male and a female synthetic voice.
Synthetic OpenAI TTS voices only (no imitation of any real person). Output: frontend/assets/sounds/tv_<id>_<m|f>.mp3"""
import asyncio
import os

from dotenv import load_dotenv
from emergentintegrations.llm.openai import OpenAITextToSpeech

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "assets", "sounds")
LINES = {
    "tofora": "Tô fora!",
    "vounada": "Vou nada!",
    "desce": "Desce aí, parceiro!",
    "podejogar": "Pode jogar, ladrão!",
    "truco": "Truco mêmo, ladrão!",
    "seis": "Só com seis é seis, ladrão!",
    "fecha": "Truco fecha!",
    "podefechar": "Pode fechar!",
}
VOICES = {"m": "ash", "f": "coral"}
STYLE = ("Fale em português do Brasil com sotaque brasileiro paulista, como um jogador animado numa mesa de truco de bar, "
         "tom brincalhão e provocador, enérgico, falando alto e rápido. Frase curta, sem pausa no começo.")


async def main():
    tts = OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"])
    for g, v in VOICES.items():
        for k, text in LINES.items():
            path = os.path.join(OUT, f"tv_{k}_{g}.mp3")
            audio = await tts.generate_speech(text=text, model="gpt-4o-mini-tts", voice=v, instructions=STYLE, response_format="mp3")
            with open(path, "wb") as f:
                f.write(audio)
            print("ok", path, len(audio))


asyncio.run(main())

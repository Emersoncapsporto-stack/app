"""One-time generator: truco voice lines v4 (pt-BR, fast and aggressive, final list) in a male and a female synthetic voice.
Synthetic OpenAI TTS voices only (no imitation of any real person). Output: frontend/assets/sounds/tv_<id>_<m|f>.mp3"""
import asyncio
import os

from dotenv import load_dotenv
from emergentintegrations.llm.openai import OpenAITextToSpeech

load_dotenv(os.path.join(os.path.dirname(__file__), "..", ".env"))
OUT = os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "assets", "sounds")
LINES = {
    "truco": "Truco mêmo ladrão!",
    "seis": "Só com seis ladrão!",
    "nove": "Pode jogar com nove!",
    "doze": "É doze pra fechar!",
    "tofora": "Tô fora!",
    "vounada": "Vou nada.",
    "xo": "Xô!",
    "desce": "Desce aí parceiro!",
    "podejogar": "Pode jogar ladrão!",
    "fecha": "Truco fecha!",
    "podefechar": "Pode fechar!",
}
VOICES = {"m": "ash", "f": "coral"}
STYLE = ("Fale em português do Brasil, sotaque paulista, como um jogador de truco provocando o rival na mesa: voz firme, forte e agressiva, "
         "muita energia, bem rápido. Diga a frase inteira uma única vez, corrida, de uma vez só, sem nenhuma pausa no meio e sem respirar, "
         "sem alongar a última sílaba, sem repetir nada. Comece a falar imediatamente.")


async def main():
    tts = OpenAITextToSpeech(api_key=os.environ["EMERGENT_LLM_KEY"])
    for g, v in VOICES.items():
        for k, text in LINES.items():
            path = os.path.join(OUT, f"tv_{k}_{g}.mp3")
            audio = await tts.generate_speech(text=text, model="gpt-4o-mini-tts", voice=v, speed=1.2, instructions=STYLE, response_format="mp3")
            with open(path, "wb") as f:
                f.write(audio)
            print("ok", path, len(audio))


asyncio.run(main())

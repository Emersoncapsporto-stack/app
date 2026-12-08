"""One-time generator for the Truco voice pack (recorded pt-BR lines bundled with the app).
Run: cd /app/backend && python scripts/gen_truco_voices.py"""
import asyncio
import os
from pathlib import Path

from dotenv import load_dotenv
from emergentintegrations.llm.openai import OpenAITextToSpeech

load_dotenv(Path(__file__).resolve().parents[1] / ".env")
OUT = Path("/app/frontend/assets/sounds")
STYLE = ("Fale em português do Brasil, com sotaque brasileiro. Você é um jogador animado numa mesa de truco de boteco, "
         "gritando alto, cheio de energia e malícia brincalhona, como uma provocação entre amigos no bar. Curto e explosivo.")
LINES = {
    "truco": "TRUCO!",
    "seis": "SEIS!",
    "nove": "NOVE!",
    "dez": "DEZ!",
    "doze": "DOZE!",
    "v_correu": "Correu! Hahaha, correu!",
    "v_aceito": "Desce! Aceito!",
    "v_vitoria": "Vitória! É nóis!",
    "v_malandro": "Truco, seu malandro!",
    "v_vaitu": "Vai tu!",
    "v_pato": "Pato!",
    "v_nada": "Não tenho nada!",
    "v_beleza": "Beleza!",
    "v_melhor": "Melhor jogo!",
    "v_bom": "Bom!",
    "v_ufa": "Ufa!",
    "v_zap": "Tô com zap!",
    "v_corre": "Corre!",
}


async def main():
    tts = OpenAITextToSpeech(api_key=os.getenv("EMERGENT_LLM_KEY"))
    for name, text in LINES.items():
        for attempt in range(2):
            try:
                audio = await tts.generate_speech(text=text, model="gpt-4o-mini-tts", voice="ash",
                                                  instructions=STYLE, speed=1.1)
                (OUT / f"{name}.mp3").write_bytes(audio)
                print("ok", name, len(audio))
                break
            except Exception as e:  # retry once, then report
                print("fail", name, attempt, e)


asyncio.run(main())

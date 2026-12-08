"""One-time generator: Truco callout mascot badge (Nano Banana). Not used at runtime."""
import asyncio
import base64
import os

from dotenv import load_dotenv

load_dotenv("/app/backend/.env")


async def mascot():
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id="truco-mascot-1", system_message="You are an illustrator")
    chat.with_model("gemini", "gemini-3.1-flash-image-preview").with_params(modalities=["image", "text"])
    msg = UserMessage(text=(
        "Mobile card game mascot, bold 3D cartoon style. A cheeky Brazilian countryside card player man with "
        "a straw hat and a thin mustache, shouting excitedly with one fist raised, holding three playing cards "
        "fanned in the other hand, head and shoulders, facing the viewer, centered, vibrant colors, thick outline. "
        "Plain solid magenta (#FF00FF) background so it can be cut out. No text, no logos."))
    _, images = await chat.send_message_multimodal_response(msg)
    with open("/tmp/mascot_raw.png", "wb") as f:
        f.write(base64.b64decode(images[0]["data"]))


def cutout():
    from PIL import Image
    im = Image.open("/tmp/mascot_raw.png").convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if r > 170 and b > 150 and g < 110:
                px[x, y] = (0, 0, 0, 0)
    im = im.crop(im.getbbox())
    im.thumbnail((360, 360))
    im.save("/app/frontend/assets/images/mascot.png", optimize=True)
    print("mascot", im.size)


if __name__ == "__main__":
    asyncio.run(mascot())
    cutout()

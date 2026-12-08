"""One-time generator: casino dealer illustration (Nano Banana) + upbeat lobby music. Not used at runtime."""
import asyncio
import base64
import os
import sys

from dotenv import load_dotenv

load_dotenv("/app/backend/.env")


async def dealer():
    from emergentintegrations.llm.chat import LlmChat, UserMessage
    chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id="dealer-art-1", system_message="You are an illustrator")
    chat.with_model("gemini", "gemini-3.1-flash-image-preview").with_params(modalities=["image", "text"])
    msg = UserMessage(text=(
        "Mobile casino game art, semi-realistic 3D cartoon style. A friendly smiling female casino dealer, "
        "dark hair in a ponytail, black blazer with white shirt and black bow tie, elegant and fully covered, "
        "waist-up, hands resting together in front of her, facing the viewer, centered. "
        "Plain solid magenta (#FF00FF) background so it can be cut out. No text, no logos, no cards."))
    _, images = await chat.send_message_multimodal_response(msg)
    data = base64.b64decode(images[0]["data"])
    with open("/tmp/dealer_raw.png", "wb") as f:
        f.write(data)
    print("dealer ok", len(data))


def cutout():
    from PIL import Image
    im = Image.open("/tmp/dealer_raw.png").convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if r > 170 and b > 150 and g < 110:  # magenta key
                px[x, y] = (0, 0, 0, 0)
    bbox = im.getbbox()
    im = im.crop(bbox)
    im.thumbnail((420, 420))
    im.save("/app/frontend/assets/images/dealer.png", optimize=True)
    print("cutout", im.size)


if __name__ == "__main__":
    if "art" in sys.argv:
        asyncio.run(dealer())
        cutout()

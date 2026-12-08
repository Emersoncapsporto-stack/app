"""One-time generator: original slot art (mascots, symbols, backgrounds) for Tigre da Sorte and Dragão Dourado.
Run: cd /app/backend && python scripts/gen_slot_art.py [name ...]
Images are generated on a flat magenta background and chroma-keyed to transparent PNGs."""
import asyncio
import base64
import io
import os
import sys

from dotenv import load_dotenv
from emergentintegrations.llm.chat import LlmChat, UserMessage
from PIL import Image

load_dotenv("/app/backend/.env")
OUT = "/app/frontend/assets/slots"
os.makedirs(OUT, exist_ok=True)

STYLE = ("Original artwork, premium mobile casino game asset, glossy 3D cartoon render, bold gold outline, rich saturated "
         "colors, soft studio lighting, centered, single object, no text, no letters, no watermark, "
         "on a perfectly flat solid pure magenta (#FF00FF) background with no shadow on the background.")
BG_STYLE = ("Original artwork, premium mobile slot game background, vertical portrait 9:16, rich detailed illustration, "
            "no characters, no text, no UI, soft depth of field, center area calm and darker so reels can sit on top.")

ITEMS = {
    # Tigre da Sorte — festive golden-red lucky tiger theme
    "tiger_mascot": ("A cute chubby original cartoon tiger mascot, waist-up, big friendly smile, arms raised in celebration, "
                     "wearing a red silk vest with gold trim, holding a shiny gold coin, sparkles around. " + STYLE, True),
    "tiger_wild": ("Head of a cute original cartoon tiger, joyful expression, inside a round gold medallion with red ribbon. " + STYLE, True),
    "tiger_gold": ("A stack of three shiny gold ingots (gold bars) with sparkles. " + STYLE, True),
    "tiger_bag": ("A red cloth sack overflowing with shiny gold coins, tied with gold rope. " + STYLE, True),
    "tiger_envelope": ("A red gift envelope with an ornate gold pattern and a gold coin seal (no letters). " + STYLE, True),
    "tiger_fireworks": ("A bundle of red firecrackers with golden caps and a little spark on the fuse. " + STYLE, True),
    "tiger_orange": ("A shiny ripe mandarin orange with two green leaves. " + STYLE, True),
    "tiger_coin": ("A single round shiny gold coin with a square hole in the middle and engraved decorative rim. " + STYLE, True),
    "tiger_bg": ("Festive night scene with deep red and gold tones, glowing red paper lanterns, ornate golden clouds, "
                 "blossoming branches at the edges, warm bokeh lights. " + BG_STYLE, False),
    # Dragão Dourado — jade teal & gold dragon theme
    "dragon_mascot": ("A cute friendly original cartoon baby dragon mascot, waist-up, teal-green scales with gold belly and small gold horns, "
                      "big happy eyes, holding a glowing golden pearl in both hands, sparkles around. " + STYLE, True),
    "dragon_wild": ("Head of a cute original cartoon teal dragon with gold horns, smiling, inside a round gold medallion. " + STYLE, True),
    "dragon_crown": ("An ornate golden crown with jade and ruby gems. " + STYLE, True),
    "dragon_lantern": ("A glowing round red paper lantern with gold caps and a gold tassel. " + STYLE, True),
    "dragon_koi": ("A shiny orange and white koi fish jumping, gold fins. " + STYLE, True),
    "dragon_bell": ("A shiny golden bell with a red ribbon bow. " + STYLE, True),
    "dragon_cherry": ("Two glossy red cherries with a green stem and leaf. " + STYLE, True),
    "dragon_clover": ("A shiny emerald four-leaf clover with gold edges. " + STYLE, True),
    # Carnaval da Sorte — Brazilian carnival theme (purple, green, yellow)
    "carnaval_mascot": ("A cute original cartoon blue-and-yellow macaw (arara) mascot, waist-up, wearing a colorful Brazilian carnival "
                        "feather headdress with sequins, wings open in a samba dance pose, big joyful smile, confetti around. " + STYLE, True),
    "carnaval_wild": ("Head of a cute original cartoon blue-and-yellow macaw with a small carnival feather crown, inside a round gold medallion. " + STYLE, True),
    "carnaval_mascara": ("An ornate Venetian-style carnival eye mask in purple and gold with green feathers and sequins. " + STYLE, True),
    "carnaval_pandeiro": ("A Brazilian pandeiro tambourine with shiny gold jingles and a colorful ribbon. " + STYLE, True),
    "carnaval_coco": ("A fresh green coconut with a straw and a little yellow paper umbrella. " + STYLE, True),
    "carnaval_abacaxi": ("A shiny ripe golden pineapple with green leaves. " + STYLE, True),
    "carnaval_caju": ("A shiny red-yellow cashew fruit (caju) with its nut on top. " + STYLE, True),
    "carnaval_confete": ("A colorful burst of carnival confetti and streamers in yellow, green, blue and pink around a small gold star. " + STYLE, True),
    "carnaval_bg": ("Rio de Janeiro carnival night: colorful sambadrome lights, Sugarloaf mountain silhouette in the distance, "
                    "fireworks, palm trees at the edges, purple green and yellow palette, festive bokeh. " + BG_STYLE, False),
    # big-win celebration poses
    "tiger_win": ("The same style cute chubby cartoon tiger mascot in a red silk vest, full body, jumping in the air with joy, "
                  "both fists up, mouth open cheering, surrounded by flying gold coins and sparkles. " + STYLE, True),
    "dragon_win": ("The same style cute baby teal-green dragon mascot with gold belly and gold horns, full body, flying upward "
                   "and cheering with arms wide open, golden pearl glowing above its head, gold coins flying around. " + STYLE, True),
    "carnaval_win": ("The same style cute blue-and-yellow macaw mascot with carnival feather headdress, full body, dancing samba "
                     "excitedly with wings up, mouth open cheering, confetti and gold coins flying around. " + STYLE, True),
    "dragon_bg": ("Mystical night sky over misty jade mountains and a calm teal lake, golden clouds, floating glowing lanterns, "
                  "deep teal and gold palette. " + BG_STYLE, False),
}


def key_out(raw: bytes, size: int) -> Image.Image:
    """Magenta chroma key -> transparent PNG, with a soft edge and de-spill, trimmed and fit to size x size."""
    im = Image.open(io.BytesIO(raw)).convert("RGBA")
    px = im.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            mag = min(r, b) - g  # how "magenta" the pixel is
            if mag > 90:
                px[x, y] = (0, 0, 0, 0)
            elif mag > 40:
                k = (mag - 40) / 50
                px[x, y] = (int(r - (r - g) * k), g, int(b - (b - g) * k), int(255 * (1 - k)))
    bbox = im.getbbox()
    if bbox:
        im = im.crop(bbox)
    im.thumbnail((size, size), Image.LANCZOS)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(im, ((size - im.width) // 2, (size - im.height) // 2), im)
    return canvas


async def gen(name, prompt, transparent):
    for attempt in range(3):
        try:
            chat = LlmChat(api_key=os.environ["EMERGENT_LLM_KEY"], session_id=f"slotart-{name}-{attempt}",
                           system_message="You create original game art.")
            chat.with_model("gemini", "gemini-3.1-flash-image-preview").with_params(modalities=["image", "text"])
            _, images = await chat.send_message_multimodal_response(UserMessage(text=prompt))
            if not images:
                continue
            raw = base64.b64decode(images[0]["data"])
            if transparent:
                img = key_out(raw, 512 if "mascot" in name or "_win" in name else 256)
                img.save(f"{OUT}/{name}.png", optimize=True)
            else:
                img = Image.open(io.BytesIO(raw)).convert("RGB")
                img.thumbnail((720, 1280), Image.LANCZOS)
                img.save(f"{OUT}/{name}.jpg", quality=80, optimize=True)
            print("ok", name)
            return
        except Exception as e:  # noqa: BLE001
            print("retry", name, type(e).__name__, str(e)[:120])
    print("FAILED", name)


async def main():
    names = sys.argv[1:] or list(ITEMS)
    sem = asyncio.Semaphore(6)

    async def run(n):
        async with sem:
            await gen(n, *ITEMS[n])
    await asyncio.gather(*(run(n) for n in names))


asyncio.run(main())

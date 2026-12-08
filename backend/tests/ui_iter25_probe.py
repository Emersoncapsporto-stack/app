# shared poker layout probe for iter25 (exec'd inside browser_automation)
async def rect(sel):
    el = page.locator(sel).first
    if await el.count() == 0 or not await el.is_visible():
        return None
    b = await el.bounding_box()
    return b

def ov(a, b):
    if not a or not b:
        return False
    return not (a["x"] + a["width"] <= b["x"] or b["x"] + b["width"] <= a["x"] or a["y"] + a["height"] <= b["y"] or b["y"] + b["height"] <= a["y"])

def fmtb(b):
    return None if not b else f"x={b['x']:.0f} y={b['y']:.0f} w={b['width']:.0f} h={b['height']:.0f}"

async def probe(tag):
    hole = await rect('[data-testid="poker-my-hole"]')
    board = await rect('[data-testid="poker-board"]')
    me = await rect('[data-testid="poker-seat-me"]')
    fab = await rect('[data-testid="poker-chat-fab"]')
    hand = await rect('[data-testid="poker-my-hand"]')
    draw = await rect('[data-testid="poker-draw-hint"]')
    print(tag, "hole", fmtb(hole), "| board", fmtb(board), "| me", fmtb(me), "| fab", fmtb(fab), "| handpill", fmtb(hand), "| draw", fmtb(draw))
    # hero card children sizes
    sizes = await page.evaluate("""() => { const h=document.querySelector('[data-testid="poker-my-hole"]'); if(!h) return null;
        return Array.from(h.children).map(c=>{const r=c.getBoundingClientRect(); return [Math.round(r.width),Math.round(r.height)]}) }""")
    print(tag, "hole children sizes", sizes)
    if hole and me:
        hc = hole["x"] + hole["width"] / 2; mc = me["x"] + me["width"] / 2
        print(tag, f"hole center {hc:.0f} vs seat center {mc:.0f}; hole bottom {hole['y']+hole['height']:.0f} vs seat top {me['y']:.0f}")
    print(tag, "hole∩board", ov(hole, board), "hole∩seat-me(name/stack)", ov(hole, me), "pill∩board", ov(hand, board), "pill∩hole", ov(hand, hole))
    for b in ["poker-fold-button", "poker-check-button", "poker-call-button", "poker-raise-button", "poker-quick-toggle", "poker-size-toggle"]:
        r = await rect(f'[data-testid="{b}"]')
        if r:
            print(tag, b, fmtb(r), "fab overlap:", ov(fab, r), "hole overlap:", ov(hole, r))
    # other seats overlapping hole
    for s in range(9):
        r = await rect(f'[data-testid="poker-seat-{s}"]')
        if r and ov(r, hole):
            print(tag, "!! hole overlaps seat", s, fmtb(r))
        if r and ov(r, fab):
            print(tag, "!! fab overlaps seat", s, fmtb(r))

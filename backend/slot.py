"""Slots (Tigre da Sorte, Dragão Dourado) — 3x3, 5 paylines, server-authoritative RNG (secrets), fictional chips only."""
import random
import secrets
from datetime import datetime, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

import governance as gov

router = APIRouter()
CTX: dict = {}
SP = ZoneInfo("America/Sao_Paulo")

# symbol id -> (name, reel weight, payout in multiples of the total bet for 3 on a line); first symbol = wild
GAMES = {
    "tiger": {"name": "Tigre da Sorte", "feature": "respin", "symbols": {
        "tiger": ("Tigre Wild", 2, 50),
        "gold": ("Lingote de Ouro", 3, 25),
        "bag": ("Saco de Moedas", 4, 12),
        "envelope": ("Envelope Vermelho", 6, 8),
        "fireworks": ("Fogos", 8, 5),
        "orange": ("Laranja", 11, 3),
        "coin": ("Moeda Chinesa", 14, 1),
    }},
    "dragon": {"name": "Dragão Dourado", "feature": "multiplier", "symbols": {
        "dragon": ("Dragão Wild", 2, 50),
        "crown": ("Coroa", 3, 25),
        "lantern": ("Lanterna", 4, 12),
        "koi": ("Peixe Koi", 6, 8),
        "bell": ("Sino", 8, 5),
        "cherry": ("Cereja", 11, 3),
        "clover": ("Trevo", 14, 1),
    }},
    "carnaval": {"name": "Carnaval da Sorte", "feature": "respin", "symbols": {
        "arara": ("Arara Wild", 2, 50),
        "mascara": ("Máscara de Carnaval", 3, 25),
        "pandeiro": ("Pandeiro", 4, 12),
        "coco": ("Água de Coco", 6, 8),
        "abacaxi": ("Abacaxi", 8, 5),
        "caju": ("Caju", 11, 3),
        "confete": ("Confete", 14, 1),
    }},
}
MULTS = [2, 2, 2, 3, 3, 5, 10]  # Dragão Dourado: multiplier rolled on a win when the feature triggers
for _g in GAMES.values():
    _g["ids"] = list(_g["symbols"])
    _g["weights"] = [_g["symbols"][k][1] for k in _g["ids"]]
    _g["wild"] = _g["ids"][0]
# 3 horizontal + 2 diagonal; cell index = row * 3 + col
LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 4, 8), (6, 4, 2)]
BETS = [1, 2, 5, 10, 25, 50, 100, 200, 500, 1000]
FULL_MULT = 10
MAX_RESPINS = 12
_rng = secrets.SystemRandom()


def init(**kw):
    CTX.update(kw)


def cfg():
    return {**gov.DEFAULTS["slot"], **(gov.SETTINGS.get("slot") or {})}


PROFILES = {  # quick presets for the owner (fictitious chips): rtp %, win frequency %, prize size %
    "solto": {"rtp": 97, "win_freq": 100, "prize_size": 100},
    "normal": {"rtp": 95, "win_freq": 100, "prize_size": 100},
    "apertado": {"rtp": 88, "win_freq": 75, "prize_size": 75},
}


def game_over(gid):
    return (gov.SETTINGS.get("slot_games") or {}).get(gid) or {}


def game(gid):
    """Game definition with the owner's per-slot paytable applied."""
    g = GAMES.get(gid)
    if not g:
        raise HTTPException(404, "Slot não encontrado")
    pays = game_over(gid).get("pays") or {}
    if not pays:
        return g
    return {**g, "symbols": {k: (v[0], v[1], pays.get(k, v[2])) for k, v in g["symbols"].items()}}


def game_cfg(gid):
    """Global slot settings + this slot's own rtp / win frequency / prize size."""
    o = game_over(gid)
    return {**cfg(), **{k: o[k] for k in ("rtp", "win_freq", "prize_size") if k in o}}


def pay_key(g):
    return tuple(g["symbols"][s][2] for s in g["ids"])


def estimate(gid):
    """Expected long-run return (%) with the current settings: min(RTP target, raw reels) x frequency x size."""
    g, c = game(gid), game_cfg(gid)
    base = base_rtp(float(c["respin_chance"]), gid, pay_key(g))
    return round(min(c["rtp"] / 100, base) * c["win_freq"] / 100 * c["prize_size"] / 100 * 100, 1)


def draw(g, rng, n=9):
    return rng.choices(g["ids"], weights=g["weights"], k=n)


def line_wins(g, grid):
    """[(line index, symbol, multiplier)] — the wild substitutes for every symbol."""
    wild = g["wild"]
    out = []
    for li, cells in enumerate(LINES):
        syms = [grid[i] for i in cells]
        if "blank" in syms:
            continue
        base = next((s for s in syms if s != wild), wild)
        if all(s in (base, wild) for s in syms):
            out.append((li, base, g["symbols"][base][2]))
    return out


def full_grid(g, grid):
    if "blank" in grid:
        return False
    wild = g["wild"]
    base = next((s for s in grid if s != wild), wild)
    return all(s in (base, wild) for s in grid)


def evaluate(g, grid, boost=1):
    wins = line_wins(g, grid)
    mult = sum(w[2] for w in wins)
    full = bool(wins) and full_grid(g, grid)
    return wins, mult * (FULL_MULT if full else 1) * (boost if wins else 1), full


STACK_CHANCE = 0.05  # "WILD empilhado": a whole reel turns wild


def stack_roll(g, rng, grid):
    if rng.random() >= STACK_CHANCE:
        return grid, 1, None
    col = rng.randrange(3)
    for r in range(3):
        grid[r * 3 + col] = g["wild"]
    return grid, 1, {"type": "stack", "col": col}


def respin_feature(g, rng):
    """'Tigre Soltou a Carta': one symbol is locked; only it and wilds land, re-spinning until a line wins."""
    sym = rng.choices(g["ids"][1:], weights=g["weights"][1:])[0]
    wild = g["wild"]
    grid = [None] * 9
    frames = []
    for k in range(MAX_RESPINS):
        for i in range(9):
            if grid[i] is None:
                r = rng.random()
                grid[i] = sym if r < 0.3 else wild if r < 0.38 else None
        shown = [g or "blank" for g in grid]
        frames.append(shown)
        if line_wins(g, shown):
            return sym, frames, shown
    # guaranteed finish: complete the middle line
    for i in LINES[1]:
        grid[i] = grid[i] or sym
    shown = [g or "blank" for g in grid]
    frames.append(shown)
    return sym, frames, shown


def feature_roll(g, rng, pct):
    """-> (grid, boost, feature dict | None) before the RTP gate."""
    if g["feature"] == "respin":
        if rng.random() * 100 < pct:
            sym, frames, grid = respin_feature(g, rng)
            return grid, 1, {"type": "respin", "symbol": sym, "frames": frames}
        return stack_roll(g, rng, draw(g, rng))
    grid, _b, stack = stack_roll(g, rng, draw(g, rng))
    if stack:
        return grid, 1, stack
    # Dragão Dourado: winning spins may get a multiplier (chance scales with the configured feature %)
    if line_wins(g, grid) and rng.random() * 100 < min(30.0, pct * 3):
        m = rng.choice(MULTS)
        return grid, m, {"type": "multiplier", "mult": m}
    return grid, 1, None


@lru_cache(maxsize=64)
def base_rtp(respin_pct: float, gid: str = "tiger", pays: tuple = (), samples: int = 120_000) -> float:
    """Monte-Carlo return of the raw reels (before the RTP gate), cached per game, feature chance and paytable."""
    g = GAMES[gid]
    if pays:
        g = {**g, "symbols": {k: (v[0], v[1], pays[i]) for i, (k, v) in enumerate(g["symbols"].items())}}
    rng = random.Random(20261201)
    total = 0.0
    for _ in range(samples):
        grid, boost, _f = feature_roll(g, rng, respin_pct)
        total += evaluate(g, grid, boost)[1]
    return total / samples


def spin_outcome(c, g, gid="tiger"):
    """Raw reels are generous; a secure 'lose gate' brings the long-run return to the configured RTP."""
    rtp = c["rtp"] / 100
    keep = min(1.0, rtp / base_rtp(float(c["respin_chance"]), gid, pay_key(g)))
    grid, boost, feature = feature_roll(g, _rng, c["respin_chance"])
    wins, mult, full = evaluate(g, grid, boost)
    if mult and _rng.random() > keep:  # gate: replace with a losing board
        feature = None
        while True:
            grid = draw(g, _rng)
            if not line_wins(g, grid):
                break
        wins, mult, full = [], 0, False
    # admin controls on top of the RTP gate: how often spins win and how big the prizes are
    if mult and _rng.random() * 100 >= c.get("win_freq", 100):
        feature = None
        while True:
            grid = draw(g, _rng)
            if not line_wins(g, grid):
                break
        wins, mult, full = [], 0, False
    if mult:
        mult = mult * c.get("prize_size", 100) / 100
    return grid, wins, mult, full, feature


def sp_day():
    return datetime.now(SP).strftime("%Y-%m-%d")


class SpinIn(BaseModel):
    bet: int = Field(ge=1, le=1_000_000)
    game: str = "tiger"
    free: bool = False  # the daily free spin (one per player per day, any slot)

FREE_BET = 1


async def free_available(uid):
    d = await CTX["db"].slot_daily.find_one({"user_id": uid, "day": sp_day()}, {"_id": 0, "free_used": 1})
    return not (d or {}).get("free_used")


async def claim_free(uid):
    """Atomically consume today's free spin; False when already used."""
    try:
        r = await CTX["db"].slot_daily.update_one({"user_id": uid, "day": sp_day(), "free_used": {"$ne": True}},
                                                  {"$set": {"free_used": True}, "$setOnInsert": {"won": 0}}, upsert=True)
        return bool(r.modified_count or r.upserted_id)
    except Exception:  # row exists with free_used=True -> the upsert collides on the unique index
        return False


async def daily(uid):
    d = await CTX["db"].slot_daily.find_one({"user_id": uid, "day": sp_day()}, {"_id": 0})
    return (d or {}).get("won", 0)


@router.get("/slot/config")
async def slot_config(game_id: str = "tiger", user=Depends(gov._user)):
    g = game(game_id)
    c = cfg()
    won = await daily(user["user_id"])
    cap = c["daily_win_cap"]
    return {"enabled": gov.SETTINGS["features"].get("slot", True), "bets": [b for b in BETS if c["min_bet"] <= b <= c["max_bet"]],
            "min_bet": c["min_bet"], "max_bet": c["max_bet"], "max_win": c["max_win"], "daily_win_cap": cap,
            "won_today": won, "daily_left": None if not cap else max(0, cap - won), "full_mult": FULL_MULT,
            "free_spin": await free_available(user["user_id"]), "free_bet": FREE_BET,
            "game": game_id, "name": g["name"], "feature": g["feature"], "wild": g["wild"],
            "symbols": [{"id": s, "name": g["symbols"][s][0], "pay": g["symbols"][s][2]} for s in g["ids"]], "lines": LINES,
            "balance": user.get("balance", 0) + (user.get("cents") or 0) / 100}


@router.post("/slot/spin")
async def slot_spin(body: SpinIn, request: Request, user=Depends(gov._user)):
    gov.feature("slot")
    CTX["need_cpf"](user)
    g = game(body.game)
    c = game_cfg(body.game)
    uid = user["user_id"]
    if body.free:
        body.bet = FREE_BET
    elif not c["min_bet"] <= body.bet <= c["max_bet"]:
        raise HTTPException(400, f"Aposta entre {c['min_bet']} e {c['max_bet']} fichas")
    if c["daily_win_cap"] and await daily(uid) >= c["daily_win_cap"]:
        raise HTTPException(400, "Limite diário de ganhos no Slot atingido por hoje. Volte amanhã!")
    if body.free:
        if not await claim_free(uid):
            raise HTTPException(400, "Seu giro grátis de hoje já foi usado. Volte amanhã!")
    elif not await CTX["debit"](uid, body.bet, "slot_bet", note=g["name"]):
        raise HTTPException(400, "Saldo insuficiente")
    try:
        grid, wins, mult, full, feature = spin_outcome(c, g, body.game)
        raw = int(body.bet * mult)
        paid = min(raw, c["max_win"]) if c["max_win"] else raw
        cap = c["daily_win_cap"]
        capped_daily = False
        if cap and paid:
            db = CTX["db"]
            # atomically reserve the allowance so parallel spins can't pass the daily ceiling
            try:
                doc = await db.slot_daily.find_one_and_update({"user_id": uid, "day": sp_day()}, {"$setOnInsert": {"won": 0}},
                                                              upsert=True, return_document=True)
            except Exception:  # concurrent first insert hit the unique index: the row now exists
                doc = await db.slot_daily.find_one({"user_id": uid, "day": sp_day()})
            left = max(0, cap - doc["won"])
            if paid > left:
                paid, capped_daily = left, True
            if paid:
                r = await db.slot_daily.update_one({"user_id": uid, "day": sp_day(), "won": {"$lte": cap - paid}}, {"$inc": {"won": paid}})
                if not r.modified_count:
                    paid, capped_daily = 0, True
        elif paid:
            await CTX["db"].slot_daily.update_one({"user_id": uid, "day": sp_day()}, {"$inc": {"won": paid}}, upsert=True)
        tcap = (gov.SETTINGS.get("slot_limits") or {}).get("daily_total_cap", 0)
        if tcap and paid:  # all players together, per day (Brasília)
            tdoc = await CTX["db"].slot_daily.find_one({"user_id": "__total__", "day": sp_day()}) or {}
            left_t = max(0, tcap - tdoc.get("won", 0))
            if paid > left_t:
                paid, capped_daily = left_t, True
        if paid:
            await CTX["db"].slot_daily.update_one({"user_id": "__total__", "day": sp_day()}, {"$inc": {"won": paid}}, upsert=True)
            await CTX["credit"](uid, paid, "slot_win", note=g["name"] + (" · giro grátis" if body.free else ""))
        rec = {"user_id": uid, "game": body.game, "free": body.free, "player_number": user.get("player_number"), "bet": body.bet, "mult": mult, "raw_win": raw,
               "paid": paid, "capped": raw != paid, "capped_daily": capped_daily, "full": full, "feature": bool(feature),
               "grid": grid, "at": datetime.now(timezone.utc), "agent_id": user.get("agent_id")}
        await CTX["db"].slot_spins.insert_one(rec)
        if raw != paid and (paid or not capped_daily):
            await gov.audit(user, "slot.win_capped", uid, {"bruto": raw, "pago": paid, "limite_diario": capped_daily,
                                                         "teto_por_giro": c["max_win"]})
        elif full:
            await gov.audit(user, "slot.mega_win", uid, {"jogo": g["name"], "aposta": body.bet, "pago": paid})
        u = await CTX["db"].users.find_one({"user_id": uid}, {"_id": 0, "balance": 1, "cents": 1})
        won = await daily(uid)
        return {"grid": grid, "wins": [{"line": w[0], "symbol": w[1], "mult": w[2]} for w in wins], "mult": mult,
                "full": full, "feature": feature, "raw_win": raw, "win": paid, "capped": raw != paid,
                "capped_daily": capped_daily, "balance": u["balance"] + (u.get("cents") or 0) / 100, "won_today": won,
                "daily_left": None if not cap else max(0, cap - won), "free": body.free, "free_spin": await free_available(uid)}
    except Exception:
        if body.free:  # give the daily free spin back when the spin itself failed
            await CTX["db"].slot_daily.update_one({"user_id": uid, "day": sp_day()}, {"$set": {"free_used": False}})
        raise


@router.get("/slot/history")
async def slot_history(user=Depends(gov._user)):
    rows = await CTX["db"].slot_spins.find({"user_id": user["user_id"]}, {"_id": 0, "grid": 0}).sort("at", -1).to_list(20)
    return rows


@router.get("/admin/slot/stats")
async def slot_stats(user=Depends(gov.need("monitor"))):
    async def agg(match):
        r = await CTX["db"].slot_spins.aggregate([{"$match": match}, {"$group": {
            "_id": None, "spins": {"$sum": 1}, "bets": {"$sum": {"$cond": [{"$eq": ["$free", True]}, 0, "$bet"]}}, "paid": {"$sum": "$paid"},
            "capped": {"$sum": {"$subtract": ["$raw_win", "$paid"]}}}}]).to_list(1)
        d = r[0] if r else {"spins": 0, "bets": 0, "paid": 0, "capped": 0}
        d.pop("_id", None)
        d["house"] = d["bets"] - d["paid"]
        d["rtp_real"] = round(d["paid"] / d["bets"] * 100, 2) if d["bets"] else None
        return d
    s = gov.SETTINGS
    total = await agg({})
    day_start = datetime.now(SP).replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    h = max(0, total["house"])
    return {"total": total, "today": await agg({"at": {"$gte": day_start}}), "config": cfg(),
            "split": {"owner": h * s["split_owner"] // 100, "agents": h * s["split_agents"] // 100, "promo": h * s["split_promo"] // 100}}


# ---------------------------------------------------------------- owner: detailed slot payment control
class SlotGameIn(BaseModel):
    rtp: float = Field(ge=50, le=99)
    win_freq: float = Field(ge=10, le=100)
    prize_size: float = Field(ge=30, le=100)
    pays: dict[str, int]


class SlotLimitsIn(BaseModel):
    daily_win_cap: int = Field(ge=0, le=1_000_000_000)    # per player per day
    daily_total_cap: int = Field(ge=0, le=1_000_000_000)  # all players together per day


def _admin_view(gid):
    g, c = game(gid), game_cfg(gid)
    return {"game": gid, "name": g["name"], "rtp": c["rtp"], "win_freq": c["win_freq"], "prize_size": c["prize_size"],
            "symbols": [{"id": s, "name": g["symbols"][s][0], "pay": g["symbols"][s][2], "default": GAMES[gid]["symbols"][s][2]} for s in g["ids"]],
            "estimate": estimate(gid), "profiles": PROFILES}


async def _save_game(user, gid, new, action):
    old = game_over(gid)
    allg = dict(gov.SETTINGS.get("slot_games") or {})
    if new is None:
        allg.pop(gid, None)
    else:
        allg[gid] = new
    await CTX["db"].settings.update_one({"_id": "platform"}, {"$set": {"slot_games": allg}}, upsert=True)
    gov.SETTINGS["slot_games"] = allg
    await gov.audit(user, action, f"slot:{gid}", {"de": old, "para": new or "padrão", "retorno_estimado": estimate(gid)})
    return _admin_view(gid)


@router.get("/admin/slot/games")
async def admin_slot_games(user=Depends(gov.need("settings"))):
    lim = gov.SETTINGS.get("slot_limits") or {}
    log = await CTX["db"].audit.find({"target": {"$regex": "^slot:"}}, {"_id": 0}).sort("at", -1).to_list(15)
    return {"games": [_admin_view(k) for k in GAMES], "limits": {"daily_win_cap": cfg()["daily_win_cap"], "daily_total_cap": lim.get("daily_total_cap", 0)},
            "log": [{"at": x.get("at"), "by": x.get("actor") or x.get("actor_id"), "action": x.get("action"), "target": x.get("target")} for x in log]}


@router.put("/admin/slot/games/{gid}")
async def admin_slot_game_put(gid: str, body: SlotGameIn, user=Depends(gov.need("settings", critical=True))):
    g = GAMES.get(gid) or game(gid)
    pays = {k: int(v) for k, v in body.pays.items() if k in g["symbols"]}
    if any(v < 0 or v > 1000 for v in pays.values()):
        raise HTTPException(400, "Valor do símbolo deve ficar entre 0 e 1000x")
    return await _save_game(user, gid, {"rtp": body.rtp, "win_freq": body.win_freq, "prize_size": body.prize_size, "pays": pays}, "slot.game.update")


@router.post("/admin/slot/games/{gid}/profile/{name}")
async def admin_slot_profile(gid: str, name: str, user=Depends(gov.need("settings", critical=True))):
    game(gid)
    if name not in PROFILES:
        raise HTTPException(400, "Perfil inválido")
    return await _save_game(user, gid, {**PROFILES[name], "pays": game_over(gid).get("pays") or {}, "profile": name}, f"slot.game.profile.{name}")


@router.post("/admin/slot/games/{gid}/reset")
async def admin_slot_reset(gid: str, user=Depends(gov.need("settings", critical=True))):
    game(gid)
    return await _save_game(user, gid, None, "slot.game.reset")


@router.put("/admin/slot/limits")
async def admin_slot_limits(body: SlotLimitsIn, user=Depends(gov.need("settings", critical=True))):
    old = {"daily_win_cap": cfg()["daily_win_cap"], **(gov.SETTINGS.get("slot_limits") or {})}
    slot_s = {**gov.SETTINGS.get("slot", {}), "daily_win_cap": body.daily_win_cap}
    lim = {"daily_total_cap": body.daily_total_cap}
    await CTX["db"].settings.update_one({"_id": "platform"}, {"$set": {"slot": slot_s, "slot_limits": lim}}, upsert=True)
    gov.SETTINGS["slot"], gov.SETTINGS["slot_limits"] = slot_s, lim
    await gov.audit(user, "slot.limits.update", "slot:limites", {"de": old, "para": body.model_dump()})
    return {"ok": True}

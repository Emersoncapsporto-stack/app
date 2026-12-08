import asyncio
import logging
import os
import re
import secrets
import string
import time
import uuid
from contextlib import suppress
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal, Optional

import httpx
from dotenv import load_dotenv
from fastapi import APIRouter, Depends, FastAPI, File, HTTPException, Query, Request, Response, UploadFile
from starlette.concurrency import run_in_threadpool
import requests
from fastapi.responses import HTMLResponse
import html as html_lib
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field
from pymongo.errors import DuplicateKeyError
from pymongo import ASCENDING, DESCENDING, IndexModel, ReturnDocument
from starlette.middleware.cors import CORSMiddleware

import poker
from moderation import is_offensive
import truco

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

client = AsyncIOMotorClient(os.environ['MONGO_URL'])
db = client[os.environ['DB_NAME']]
PROMOTER_EMAILS = {e.strip().lower() for e in os.environ.get('PROMOTER_EMAILS', '').split(',') if e.strip()}
logger = logging.getLogger(__name__)

INDEXES: dict[str, list[IndexModel]] = {
    "users": [IndexModel([("email", ASCENDING)], name="email", unique=True),
              IndexModel([("user_id", ASCENDING)], name="user_id", unique=True),
              IndexModel([("name", ASCENDING)], name="name")],
    "user_sessions": [IndexModel([("session_token", ASCENDING)], name="token", unique=True),
                      IndexModel([("user_id", ASCENDING)], name="user_id"),
                      IndexModel([("expires_at", ASCENDING)], name="ttl", expireAfterSeconds=0)],
    "transactions": [IndexModel([("user_id", ASCENDING), ("created_at", DESCENDING)], name="user_created"),
                     IndexModel([("created_at", DESCENDING)], name="created")],
    "rooms": [IndexModel([("code", ASCENDING)], name="code", unique=True),
              IndexModel([("status", ASCENDING)], name="status"),
              IndexModel([("seats.user_id", ASCENDING), ("status", ASCENDING)], name="seat_user")],
    "reward_claims": [IndexModel([("user_id", ASCENDING), ("day", ASCENDING), ("task", ASCENDING)],
                                 name="claim_once", unique=True)],
    "friends": [IndexModel([("user_id", ASCENDING), ("friend_id", ASCENDING)], name="pair", unique=True)],
    "invites": [IndexModel([("to", ASCENDING), ("created_at", DESCENDING)], name="to_created")],
    "tournaments": [IndexModel([("tid", ASCENDING)], name="tid", unique=True),
                    IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="status_created")],
}


async def ensure_indexes() -> None:
    for collection, models in INDEXES.items():
        for model in models:
            try:
                await db[collection].create_indexes([model])
            except Exception as exc:
                logger.error("ensure_indexes(%s.%s): %s", collection, model.document["name"], exc)


app = FastAPI()


@app.get("/health", include_in_schema=False)
@app.head("/health", include_in_schema=False)
async def health():
    return {"status": "ok"}


api = APIRouter(prefix="/api")
now_utc = lambda: datetime.now(timezone.utc)  # noqa: E731


# ---------------------------------------------------------------- auth
class SessionIn(BaseModel):
    session_id: str


def public_user(u):
    return {"user_id": u["user_id"], "email": u["email"], "name": u.get("name"), "picture": u.get("picture"),
            "balance": u.get("balance", 0), "role": u.get("role", "player"),
            "friend_code": u["user_id"].split("_")[-1][-6:].upper(), "referred_by": bool(u.get("referred_by"))}


async def get_user(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Não autenticado")
    sess = await db.user_sessions.find_one({"session_token": auth[7:]}, {"_id": 0})
    if not sess:
        raise HTTPException(401, "Sessão inválida")
    exp = sess["expires_at"]
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if exp < now_utc():
        raise HTTPException(401, "Sessão expirada")
    user = await db.users.find_one({"user_id": sess["user_id"]}, {"_id": 0})
    if not user:
        raise HTTPException(401, "Usuário não encontrado")
    return user


async def get_promoter(user=Depends(get_user)):
    # Sole promoter(s) are fixed by the PROMOTER_EMAILS env var — the DB role alone is never trusted.
    if user["email"].lower() not in PROMOTER_EMAILS:
        raise HTTPException(403, "Acesso restrito ao promotor")
    return user


@api.post("/auth/session")
async def auth_session(body: SessionIn):
    async with httpx.AsyncClient(timeout=15) as hc:
        r = await hc.get("https://api.emergent.sh/auth/v1/env/oauth/session-data",
                         headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        raise HTTPException(401, "Sessão inválida")
    data = r.json()
    email = data["email"].lower()
    existing = await db.users.find_one({"email": email}, {"_id": 0})
    role = "promoter" if email in PROMOTER_EMAILS else "player"
    default_name = PROMOTER_NAME if role == "promoter" else data.get("name")
    if existing:
        upd = {"role": role}
        if not existing.get("custom_profile"):  # never overwrite a name/photo the player chose
            upd.update({"name": default_name, "picture": data.get("picture")})
        await db.users.update_one({"email": email}, {"$set": upd})
        user_id = existing["user_id"]
    else:
        user_id = f"user_{uuid.uuid4().hex[:12]}"
        await db.users.insert_one({
            "user_id": user_id, "email": email, "name": default_name, "picture": data.get("picture"),
            "balance": 0, "role": role, "created_at": now_utc()})
    token = data["session_token"]
    await db.user_sessions.update_one(
        {"session_token": token},
        {"$set": {"session_token": token, "user_id": user_id, "expires_at": now_utc() + timedelta(days=7),
                  "created_at": now_utc()}}, upsert=True)
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    return {"session_token": token, "user": public_user(user)}


@api.get("/auth/me")
async def me(user=Depends(get_user)):
    return public_user(user)


@api.post("/auth/logout")
async def logout(request: Request, user=Depends(get_user)):
    await db.user_sessions.delete_one({"session_token": request.headers["Authorization"][7:]})
    return {"ok": True}


# ---------------------------------------------------------------- wallet
async def ledger(user_id, amount, kind, balance_after, note="", by=None, room=None):
    await db.transactions.insert_one({
        "tx_id": f"tx_{uuid.uuid4().hex[:16]}", "user_id": user_id, "amount": amount, "kind": kind,
        "balance_after": balance_after, "note": note, "by": by, "room": room, "created_at": now_utc()})


async def debit(user_id, amount, kind, room=None, note="", by=None):
    u = await db.users.find_one_and_update({"user_id": user_id, "balance": {"$gte": amount}},
                                           {"$inc": {"balance": -amount}}, return_document=ReturnDocument.AFTER)
    if not u:
        return False
    await ledger(user_id, -amount, kind, u["balance"], note, by, room)
    return True


async def credit(user_id, amount, kind, room=None, note="", by=None):
    if amount <= 0:
        return
    u = await db.users.find_one_and_update({"user_id": user_id}, {"$inc": {"balance": amount}},
                                           return_document=ReturnDocument.AFTER)
    await ledger(user_id, amount, kind, u["balance"], note, by, room)


def tx_out(t):
    return {k: t.get(k) for k in ("tx_id", "user_id", "amount", "kind", "balance_after", "note", "by", "room")} | {
        "created_at": t["created_at"].isoformat(), "user_name": t.get("user_name")}


@api.get("/wallet/transactions")
async def my_transactions(user=Depends(get_user), limit: int = Query(50, ge=1, le=200)):
    txs = await db.transactions.find({"user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return {"balance": user.get("balance", 0), "transactions": [tx_out(t) for t in txs]}


# ---------------------------------------------------------------- promoter
class AdjustIn(BaseModel):
    user_id: str
    amount: int = Field(gt=0, le=10_000_000)
    type: Literal["credit", "debit"]
    note: str = Field("", max_length=140)


@api.get("/promoter/users")
async def promoter_users(q: str = "", promoter=Depends(get_promoter)):
    filt = {}
    if q.strip():
        import re
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        filt = {"$or": [{"name": rx}, {"email": rx}, {"user_id": rx}]}
    users = await db.users.find(filt, {"_id": 0}).sort("name", 1).to_list(100)
    return [public_user(u) for u in users]


@api.post("/promoter/adjust")
async def promoter_adjust(body: AdjustIn, promoter=Depends(get_promoter)):
    target = await db.users.find_one({"user_id": body.user_id}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Jogador não encontrado")
    by = promoter["name"] or promoter["email"]
    if body.type == "credit":
        await credit(body.user_id, body.amount, "promoter_credit", note=body.note, by=by)
        # referral: the inviter earns 1 chip once their friend has signed up and made a first deposit
        if target.get("referred_by"):
            r = await db.users.update_one({"user_id": body.user_id, "referral_paid": {"$ne": True}},
                                          {"$set": {"referral_paid": True}})
            if r.modified_count:
                await credit(target["referred_by"], REFERRAL_BONUS, "referral_bonus",
                             note=f"Indicação de {target.get('name') or 'amigo'}")
    elif not await debit(body.user_id, body.amount, "promoter_debit", note=body.note, by=by):
        raise HTTPException(400, "Saldo insuficiente do jogador")
    u = await db.users.find_one({"user_id": body.user_id}, {"_id": 0})
    return public_user(u)


@api.get("/promoter/transactions")
async def promoter_transactions(promoter=Depends(get_promoter), user_id: Optional[str] = None):
    filt = {"kind": {"$in": ["promoter_credit", "promoter_debit"]}}
    if user_id:
        filt["user_id"] = user_id
    txs = await db.transactions.find(filt, {"_id": 0}).sort("created_at", -1).to_list(100)
    names = {u["user_id"]: u.get("name") or u["email"] for u in await db.users.find(
        {"user_id": {"$in": list({t["user_id"] for t in txs})}}, {"_id": 0, "user_id": 1, "name": 1, "email": 1}
    ).to_list(200)}
    return [tx_out(t | {"user_name": names.get(t["user_id"])}) for t in txs]


# ---------------------------------------------------------------- rooms
VARIANTS = {"truco": ("paulista", "mineiro"), "poker": ("holdem", "omaha")}
_locks: dict[str, asyncio.Lock] = {}


def room_lock(code):
    return _locks.setdefault(code, asyncio.Lock())


class CreateRoomIn(BaseModel):
    game: Literal["truco", "poker"]
    variant: Literal["paulista", "mineiro", "holdem", "omaha"]
    stake: int = Field(ge=1, le=1_000_000)  # truco: aposta por jogador; poker: big blind
    players: int = Field(4, ge=2, le=6)
    buy_in: Optional[int] = None
    public: bool = False  # open table: listed in "Mesas livres", anyone can sit


class JoinIn(BaseModel):
    buy_in: Optional[int] = None


class ActionIn(BaseModel):
    action: str
    card: Optional[str] = None
    amount: int = 0


def seat_of(room, user_id):
    for i, s in enumerate(room["seats"]):
        if s and s["user_id"] == user_id:
            return i
    return None


def room_view(room, user_id):
    seat = seat_of(room, user_id)
    out = {k: room.get(k) for k in ("code", "game", "variant", "host_id", "stake", "status", "max_players",
                                    "version", "tournament", "tinfo")}
    out["seats"] = [{"user_id": s["user_id"], "name": s["name"], "picture": s.get("picture"),
                     "stack": s.get("stack"), "out": s.get("out", False), "rebuys": s.get("rebuys", 0),
                     "addon_used": s.get("addon_used", False), "pending_add": s.get("pending_add", 0)}
                    if s else None for s in room["seats"]]
    out["my_seat"] = seat
    out["server_time"] = datetime.now(timezone.utc).timestamp()
    out["chat"] = room.get("chat", [])[-40:]
    out["rake_percent"] = 0 if room.get("tournament") else RAKE_PERCENT
    if room["game"] == "truco":
        out["state"] = truco.view(room.get("state"), seat) if room.get("state") else None
        out["pot"] = room["stake"] * room["max_players"] if room["status"] != "waiting" else 0
    else:
        out["state"] = poker.view({"game": room.get("state") or {}, "seats": room["seats"],
                                   "variant": room["variant"]}, seat)
        out["min_buy_in"], out["max_buy_in"] = room["stake"] * 20, room["stake"] * 200
    return out


async def load_room(code):
    room = await db.rooms.find_one({"code": code.upper()}, {"_id": 0})
    if not room:
        raise HTTPException(404, "Sala não encontrada")
    return room


RAKE_PERCENT = 1  # house fee: 1% of each cash-game poker pot and of each truco match pot (not tournaments)


async def promoter_user_id():
    u = await db.users.find_one({"email": {"$in": list(PROMOTER_EMAILS)}}, {"_id": 0, "user_id": 1})
    return u["user_id"] if u else None


async def save_room(room):
    st = room.get("state") or {}
    if st.get("rake_pending"):
        pid = await promoter_user_id()
        if pid:
            await credit(pid, st["rake_pending"], "rake", room=room["code"], note=f"Taxa {room['game']}")
            st["rake_pending"] = 0
    room["version"] = room.get("version", 0) + 1
    room["updated_at"] = now_utc()
    await db.rooms.replace_one({"code": room["code"]}, room)


async def settle_truco(room):
    st = room["state"]
    if room["status"] == "finished" or st.get("phase") != "game_over":
        return
    room["status"] = "finished"
    if room.get("tournament"):
        await truco_match_done(room, st["winner_team"])
        return
    pot = room["stake"] * room["max_players"]
    rake = pot * RAKE_PERCENT // 100
    st["rake"] = rake
    if rake:
        pid = await promoter_user_id()
        if pid:
            await credit(pid, rake, "rake", room=room["code"], note="Taxa truco")
    winners = [s for i, s in enumerate(room["seats"]) if s and i % 2 == st["winner_team"]]
    share, rem = divmod(pot - rake, len(winners))
    for i, w in enumerate(winners):
        await credit(w["user_id"], share + (1 if i < rem else 0), "truco_win", room=room["code"])


async def poker_engine_room(room):
    """Poker engine expects game state at room['game']; adapt the stored doc."""
    return {"game": room["state"], "seats": room["seats"], "variant": room["variant"],
            "rake_pct": 0 if room.get("tournament") else RAKE_PERCENT}


async def tick_room(room):
    if room["status"] != "playing":
        return False
    if room["game"] == "truco":
        changed = truco.tick(room["state"])
        if room["state"]["phase"] == "game_over" and room["status"] != "finished":
            await settle_truco(room)
            return True  # persist "finished" so the prize is never paid twice
        return changed
    if room.get("tournament"):
        g = room["state"]
        if g.get("phase") == "waiting" or (g.get("phase") == "hand_over" and time.time() - g.get("ended_at", time.time()) > 5):
            res = await poker_tournament_break(room)
            if res == "finished":
                return True
            if res == "wait":
                return False
    return poker.tick(await poker_engine_room(room))


def new_code():
    return "".join(secrets.choice(string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789")
                   for _ in range(6))


@api.post("/rooms")
async def create_room(body: CreateRoomIn, user=Depends(get_user)):
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    if body.game == "truco" and user.get("balance", 0) < body.stake:
        raise HTTPException(400, "Saldo insuficiente para a aposta da mesa")
    if body.game == "poker":
        lo, hi = body.stake * 20, body.stake * 200
        amt = body.buy_in or lo
        if not lo <= amt <= hi:
            raise HTTPException(400, f"Buy-in deve ser entre {lo} e {hi}")
        if user.get("balance", 0) < amt:
            raise HTTPException(400, "Saldo insuficiente para o buy-in")
    n = body.players if body.game == "poker" else (2 if body.players == 2 else 4)
    code = new_code()
    room = {"code": code, "game": body.game, "variant": body.variant, "host_id": user["user_id"],
            "stake": body.stake, "status": "waiting", "max_players": n, "seats": [None] * n, "state": None,
            "version": 0, "created_at": now_utc(), "public": body.public}
    if body.game == "poker":
        room["state"] = {"phase": "waiting", "sb": max(1, body.stake // 2), "bb": body.stake}
    await db.rooms.insert_one(room)
    try:
        await _join(code, user, body.buy_in)
    except HTTPException:
        await db.rooms.update_one({"code": code}, {"$set": {"status": "finished"}})
        raise
    return room_view(await load_room(code), user["user_id"])


async def _join(code, user, buy_in):
    async with room_lock(code):
        room = await load_room(code)
        if seat_of(room, user["user_id"]) is not None:
            return room
        if room.get("tournament"):
            raise HTTPException(400, "Mesa de torneio: inscreva-se pelo torneio")
        if room["status"] == "finished":
            raise HTTPException(400, "Partida encerrada")
        if room["game"] == "truco" and room["status"] != "waiting":
            raise HTTPException(400, "Partida já começou")
        free = [i for i, s in enumerate(room["seats"]) if s is None]
        if not free:
            raise HTTPException(400, "Sala cheia")
        seat = {"user_id": user["user_id"], "name": user.get("name") or user["email"].split("@")[0],
                "picture": user.get("picture")}
        if room["game"] == "truco":
            if user.get("balance", 0) < room["stake"]:
                raise HTTPException(400, "Saldo insuficiente para a aposta da mesa")
        else:
            lo, hi = room["stake"] * 20, room["stake"] * 200
            amt = buy_in or lo
            if not lo <= amt <= hi:
                raise HTTPException(400, f"Buy-in deve ser entre {lo} e {hi}")
            if not await debit(user["user_id"], amt, "poker_buyin", room=code):
                raise HTTPException(400, "Saldo insuficiente para o buy-in")
            seat["stack"] = amt
        room["seats"][free[0]] = seat
        if room["game"] == "poker" and room["status"] == "playing" and room["state"].get("phase") == "waiting":
            poker.start_hand(await poker_engine_room(room))
        if room.get("public") and room["status"] == "waiting":
            full = all(room["seats"]) if room["game"] == "truco" else sum(1 for x in room["seats"] if x) >= 2
            if full:
                with suppress(HTTPException):  # e.g. someone lacks balance: table just keeps waiting
                    await _start_locked(room)
        await save_room(room)
        return room


@api.get("/rooms/open")
async def open_rooms(user=Depends(get_user)):
    """Open (public) tables with a free seat — the 'Mesas livres' list."""
    rooms = await db.rooms.find({"public": True, "seats": None, "status": {"$in": ["waiting", "playing"]},
                                 "tournament": {"$exists": False}}, {"_id": 0}).sort("created_at", -1).to_list(30)
    return [{"code": r["code"], "game": r["game"], "variant": r["variant"], "stake": r["stake"], "status": r["status"],
             "players": sum(1 for s in r["seats"] if s), "max_players": r["max_players"],
             "host": next((s["name"] for s in r["seats"] if s), None)}
            for r in rooms if not (r["game"] == "truco" and r["status"] != "waiting")
            and not any(s and s["user_id"] == user["user_id"] for s in r["seats"])]


@api.get("/rooms/mine")
async def my_rooms(user=Depends(get_user)):
    rooms = await db.rooms.find({"seats.user_id": user["user_id"], "status": {"$ne": "finished"}},
                                {"_id": 0}).sort("created_at", -1).to_list(20)
    return [{"code": r["code"], "game": r["game"], "variant": r["variant"], "stake": r["stake"],
             "status": r["status"], "players": sum(1 for s in r["seats"] if s), "max_players": r["max_players"]}
            for r in rooms]


@api.post("/rooms/{code}/join")
async def join_room(code: str, body: JoinIn, user=Depends(get_user)):
    room = await _join(code.upper(), user, body.buy_in)
    return room_view(room, user["user_id"])


@api.get("/rooms/{code}")
async def get_room(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        if await tick_room(room):
            await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/start")
async def start_room(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        if room["host_id"] != user["user_id"]:
            raise HTTPException(403, "Apenas o anfitrião pode iniciar")
        await _start_locked(room)
        await save_room(room)
    return room_view(room, user["user_id"])


async def _start_locked(room):
    """Start a table (caller holds the room lock). Truco charges every stake atomically."""
    code = room["code"]
    if True:
        seated = [s for s in room["seats"] if s]
        if room["game"] == "truco":
            if room["status"] == "playing":
                raise HTTPException(400, "Partida em andamento")
            if len(seated) != room["max_players"]:
                raise HTTPException(400, "Aguardando todos os jogadores")
            charged = []
            for s in seated:
                if not await debit(s["user_id"], room["stake"], "truco_stake", room=code):
                    for c in charged:
                        await credit(c, room["stake"], "truco_refund", room=code)
                    raise HTTPException(400, f"{s['name']} não tem saldo suficiente")
                charged.append(s["user_id"])
            room["state"] = {"variant": room["variant"]}
            truco.start_game(room["state"], room["max_players"])
            room["status"] = "playing"
        else:
            if room["status"] == "playing":
                raise HTTPException(400, "Mesa já está em jogo")
            if len([s for s in seated if s["stack"] > 0]) < 2:
                raise HTTPException(400, "São necessários 2 jogadores com fichas")
            room["status"] = "playing"
            poker.start_hand(await poker_engine_room(room))


@api.post("/rooms/{code}/action")
async def room_action(code: str, body: ActionIn, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if seat is None or room["status"] != "playing":
            raise HTTPException(400, "Você não está jogando nesta mesa")
        try:
            if room["game"] == "truco":
                truco.act(room["state"], seat, body.action, body.card)
                if room["state"]["phase"] == "game_over":
                    await settle_truco(room)
            else:
                poker.act(await poker_engine_room(room), seat, body.action, body.amount)
        except ValueError as e:
            raise HTTPException(400, str(e))
        await save_room(room)
    return room_view(room, user["user_id"])




CHAT_EMOJIS = {"😂", "😎", "😡", "😱", "👏", "🔥", "🙏", "😭", "🤔", "💪", "🃏", "🍀", "😏", "🤡"}
_last_chat: dict[str, float] = {}


class ChatIn(BaseModel):
    kind: Literal["text", "emoji"]
    text: str = Field(min_length=1, max_length=120)


@api.post("/rooms/{code}/chat")
async def room_chat(code: str, body: ChatIn, user=Depends(get_user)):
    code = code.upper()
    text = " ".join(body.text.split())
    if body.kind == "emoji" and text not in CHAT_EMOJIS:
        raise HTTPException(400, "Emoji inválido")
    if not text:
        raise HTTPException(400, "Mensagem vazia")
    if body.kind == "text" and is_offensive(text):
        raise HTTPException(400, "Mensagem bloqueada: linguagem ofensiva não é permitida")
    now = time.time()
    if now - _last_chat.get(user["user_id"], 0) < 1.0:
        raise HTTPException(429, "Calma! Aguarde um segundo entre mensagens")
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if seat is None:
            raise HTTPException(403, "Só quem está na mesa pode conversar")
        if len(_last_chat) > 5000:
            _last_chat.clear()
        _last_chat[user["user_id"]] = now
        chat = room.get("chat", [])
        chat.append({"id": uuid.uuid4().hex[:10], "seat": seat, "user_id": user["user_id"],
                     "name": room["seats"][seat]["name"], "kind": body.kind, "text": text, "ts": now})
        room["chat"] = chat[-40:]
        await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/leave")
async def leave_room(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if seat is None:
            return {"ok": True}
        if room["game"] == "truco":
            if room["status"] == "playing":
                st = room["state"]
                st["phase"] = "game_over"
                st["winner_team"] = 1 - seat % 2
                st["scores"][1 - seat % 2] = 12
                st["last_result"] = {"winner_team": 1 - seat % 2, "points": 0, "reason": "abandono"}
                await settle_truco(room)
            if room.get("tournament"):
                await save_room(room)
                return {"ok": True}
            room["seats"][seat] = None
            if not any(room["seats"]):
                room["status"] = "finished"
            elif room["status"] == "finished":
                room["status"] = "waiting"
                room["state"] = None
        elif room.get("tournament"):
            if room["status"] == "playing":
                poker.fold_seat(await poker_engine_room(room), seat)
                room["seats"][seat]["left_stack"] = room["seats"][seat]["stack"] + room["seats"][seat].get("pending_add", 0)
                room["seats"][seat]["stack"] = 0
                room["seats"][seat]["pending_add"] = 0
                room["seats"][seat]["left"] = True
                room["seats"][seat]["left_at"] = time.time()
            await save_room(room)
            return {"ok": True}
        else:
            poker.fold_seat(await poker_engine_room(room), seat)
            stack = room["seats"][seat]["stack"]
            room["seats"][seat] = None
            await credit(user["user_id"], stack, "poker_cashout", room=code)
            if room["state"].get("phase") in ("hand_over", "waiting"):
                if len([s for s in room["seats"] if s]) < 2:
                    room["status"] = "waiting" if any(room["seats"]) else "finished"
                    room["state"]["phase"] = "waiting"
        if room["host_id"] == user["user_id"]:
            nxt = next((s for s in room["seats"] if s), None)
            if nxt:
                room["host_id"] = nxt["user_id"]
        await save_room(room)
    return {"ok": True}


@api.post("/rooms/{code}/rematch")
async def rematch(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        if room["game"] != "truco" or room.get("tournament") or room["status"] != "finished" or \
                seat_of(room, user["user_id"]) is None:
            raise HTTPException(400, "Revanche indisponível")
        room["status"] = "waiting"
        room["state"] = None
        await save_room(room)
    return room_view(room, user["user_id"])


# ---------------------------------------------------------------- quick match
class QuickIn(BaseModel):
    game: Literal["truco", "poker"]
    variant: Literal["paulista", "mineiro", "holdem", "omaha"]
    stake: int = Field(ge=1, le=1_000_000)


@api.post("/quickmatch")
async def quickmatch(body: QuickIn, user=Depends(get_user)):
    """Seat the player at an open public table with the same game/variant/stake, or open a new one."""
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    mine = await db.rooms.find_one({"public": True, "status": {"$ne": "finished"}, "game": body.game,
                                    "seats.user_id": user["user_id"]}, {"_id": 0, "code": 1})
    if mine:
        return room_view(await load_room(mine["code"]), user["user_id"])
    statuses = ["waiting"] if body.game == "truco" else ["waiting", "playing"]
    cands = await db.rooms.find({"public": True, "game": body.game, "variant": body.variant, "stake": body.stake,
                                 "status": {"$in": statuses}, "seats": None}, {"_id": 0, "code": 1}
                                ).sort("created_at", 1).to_list(10)
    buy_in = body.stake * 50 if body.game == "poker" else None
    for c in cands:
        try:
            room = await _join(c["code"], user, buy_in)
            return room_view(room, user["user_id"])
        except HTTPException as e:
            if "Saldo" in str(e.detail) or "Buy-in" in str(e.detail):
                raise
    room = await create_room(CreateRoomIn(game=body.game, variant=body.variant, stake=body.stake,
                                          players=2 if body.game == "truco" else 6, buy_in=buy_in), user)
    await db.rooms.update_one({"code": room["code"]}, {"$set": {"public": True}})
    return room


# ---------------------------------------------------------------- daily rewards
BR_TZ = timezone(timedelta(hours=-3))
DAILY_TASKS = [
    {"id": "login", "label": "Bônus diário: entre no app", "goal": 1, "reward": 1},
    {"id": "play3", "label": "Jogue 3 partidas de truco ou mesas de poker", "goal": 3, "reward": 1},
    {"id": "win1", "label": "Vença 1 partida de truco ou prêmio de torneio", "goal": 1, "reward": 1},
]


async def _rewards_state(user_id):
    now = datetime.now(BR_TZ)
    day = now.strftime("%Y-%m-%d")
    start = now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
    async def count(kinds):
        return await db.transactions.count_documents({"user_id": user_id, "kind": {"$in": kinds},
                                                      "created_at": {"$gte": start}})
    progress = {"login": 1, "play3": await count(["truco_stake", "poker_buyin", "tournament_entry"]),
                "win1": await count(["truco_win", "tournament_prize"])}
    claimed = {c["task"] async for c in db.reward_claims.find({"user_id": user_id, "day": day}, {"_id": 0})}
    tasks = [{**t, "progress": min(progress[t["id"]], t["goal"]), "claimed": t["id"] in claimed} for t in DAILY_TASKS]
    return day, tasks


@api.get("/rewards")
async def rewards(user=Depends(get_user)):
    day, tasks = await _rewards_state(user["user_id"])
    return {"day": day, "tasks": tasks}


class ClaimIn(BaseModel):
    task: Literal["login", "play3", "win1"]


@api.post("/rewards/claim")
async def claim_reward(body: ClaimIn, user=Depends(get_user)):
    day, tasks = await _rewards_state(user["user_id"])
    t = next(x for x in tasks if x["id"] == body.task)
    if t["claimed"]:
        raise HTTPException(400, "Recompensa já resgatada hoje")
    if t["progress"] < t["goal"]:
        raise HTTPException(400, "Tarefa ainda não concluída")
    try:  # unique index (user_id, day, task) makes double-claims impossible
        await db.reward_claims.insert_one({"user_id": user["user_id"], "day": day, "task": body.task,
                                           "created_at": now_utc()})
    except DuplicateKeyError:
        raise HTTPException(400, "Recompensa já resgatada hoje")
    await credit(user["user_id"], t["reward"], "daily_reward", note=t["label"])
    return {"ok": True, "reward": t["reward"]}


# ---------------------------------------------------------------- profile (name / avatar) & referral
PROMOTER_NAME = "Emerson ADM"
REFERRAL_BONUS = 1
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
APP_NAME = "truco-poker"
_storage_key = None


def init_storage():
    global _storage_key
    if not _storage_key:
        resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": os.environ["EMERGENT_LLM_KEY"]}, timeout=30)
        resp.raise_for_status()
        _storage_key = resp.json()["storage_key"]
    return _storage_key


def put_object(path, data, content_type):
    resp = requests.put(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage(),
                        "Content-Type": content_type}, data=data, timeout=120)
    resp.raise_for_status()
    return resp.json()


def get_object(path):
    resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": init_storage()}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "image/jpeg")


AVATAR_ICONS = {"cat", "dog", "robot", "ninja", "crown", "cowboy", "alien", "skull", "fox", "panda", "rocket", "star"}


class ProfileIn(BaseModel):
    name: Optional[str] = Field(None, min_length=2, max_length=24)
    picture: Optional[str] = Field(None, max_length=200)


@api.patch("/me")
async def update_profile(body: ProfileIn, user=Depends(get_user)):
    upd = {"custom_profile": True}
    if body.name is not None:
        name = " ".join(body.name.split())
        if len(name) < 2 or is_offensive(name):
            raise HTTPException(400, "Nome inválido ou ofensivo")
        upd["name"] = name
    if body.picture is not None:
        pic = body.picture
        parts = pic.split(":")
        ok = (len(parts) == 2 and parts[0] == "icon" and parts[1] in AVATAR_ICONS) or \
            (pic.startswith("/api/avatar/") and await db.avatars.find_one(
                {"file_id": pic.rsplit("/", 1)[-1], "owner_id": user["user_id"]}))
        if not ok:
            raise HTTPException(400, "Foto inválida")
        upd["picture"] = pic
    await db.users.update_one({"user_id": user["user_id"]}, {"$set": upd})
    return public_user(await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0}))


@api.post("/me/avatar")
async def upload_avatar(file: UploadFile = File(...), user=Depends(get_user)):
    if file.content_type not in ("image/jpeg", "image/png", "image/webp"):
        raise HTTPException(400, "Envie uma imagem JPG, PNG ou WEBP")
    data = await file.read()
    if len(data) > 3 * 1024 * 1024:
        raise HTTPException(400, "Imagem muito grande (máx. 3 MB)")
    file_id = uuid.uuid4().hex
    ext = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}[file.content_type]
    path = f"{APP_NAME}/avatars/{user['user_id']}/{file_id}.{ext}"
    try:
        res = await run_in_threadpool(put_object, path, data, file.content_type)
    except requests.HTTPError as e:
        code = e.response.status_code if e.response is not None else 500
        raise HTTPException(503, "Sem créditos de armazenamento" if code == 402 else "Falha ao enviar a foto")
    await db.avatars.insert_one({"file_id": file_id, "owner_id": user["user_id"], "storage_path": res["path"],
                                 "content_type": file.content_type, "created_at": now_utc()})
    return {"picture": f"/api/avatar/{file_id}"}


@api.get("/avatar/{file_id}")
async def get_avatar(file_id: str):
    # profile photos are shown to everyone at the table; ids are unguessable uuids
    a = await db.avatars.find_one({"file_id": file_id}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Foto não encontrada")
    try:
        data, ctype = await run_in_threadpool(get_object, a["storage_path"])
    except requests.RequestException:
        raise HTTPException(503, "Foto indisponível no momento")
    return Response(content=data, media_type=a.get("content_type", ctype),
                    headers={"Cache-Control": "public, max-age=31536000"})


class ReferralIn(BaseModel):
    code: str = Field(min_length=5, max_length=12)


@api.post("/referral")
async def set_referral(body: ReferralIn, user=Depends(get_user)):
    code = body.code.strip().upper()
    if user.get("referred_by"):
        raise HTTPException(400, "Você já informou quem te convidou")
    if code == friend_code(user["user_id"]):
        raise HTTPException(400, "Esse é o seu próprio código")
    inviter = None
    async for u in db.users.find({"user_id": {"$regex": f"{re.escape(code.lower())}$"}}, {"_id": 0}):
        if friend_code(u["user_id"]) == code:
            inviter = u
    if not inviter:
        raise HTTPException(404, "Código de convite não encontrado")
    if inviter.get("referred_by") == user["user_id"]:
        raise HTTPException(400, "Vocês não podem indicar um ao outro")
    if await db.transactions.find_one({"user_id": user["user_id"], "kind": "promoter_credit"}):
        raise HTTPException(400, "O código de convite só vale antes do primeiro depósito")
    r = await db.users.update_one({"user_id": user["user_id"], "referred_by": {"$exists": False}},
                                  {"$set": {"referred_by": inviter["user_id"]}})
    if not r.modified_count:
        raise HTTPException(400, "Você já informou quem te convidou")
    for a, b in ((user["user_id"], inviter["user_id"]), (inviter["user_id"], user["user_id"])):  # become friends
        await db.friends.update_one({"user_id": a, "friend_id": b},
                                    {"$setOnInsert": {"user_id": a, "friend_id": b, "created_at": now_utc()}}, upsert=True)
    return {"ok": True, "inviter": inviter.get("name")}


# ---------------------------------------------------------------- friends & invites
def friend_code(user_id):
    return user_id.split("_")[-1][-6:].upper()


def _pub(u):
    return {"user_id": u["user_id"], "name": u.get("name") or u["email"].split("@")[0], "picture": u.get("picture"),
            "code": friend_code(u["user_id"])}


class FriendIn(BaseModel):
    code: str = Field(min_length=4, max_length=12)


@api.get("/friends")
async def list_friends(user=Depends(get_user)):
    ids = [f["friend_id"] async for f in db.friends.find({"user_id": user["user_id"]}, {"_id": 0})]
    users = await db.users.find({"user_id": {"$in": ids}}, {"_id": 0}).to_list(500)
    return {"my_code": friend_code(user["user_id"]), "friends": sorted((_pub(u) for u in users), key=lambda x: x["name"])}


@api.post("/friends")
async def add_friend(body: FriendIn, user=Depends(get_user)):
    code = body.code.strip().upper()
    if code == friend_code(user["user_id"]):
        raise HTTPException(400, "Esse é o seu próprio código")
    other = None
    if len(code) >= 5:  # exact code only (codes are the last 6 chars of the id; short ids give 5)
        async for u in db.users.find({"user_id": {"$regex": f"{re.escape(code.lower())}$"}}, {"_id": 0}):
            if friend_code(u["user_id"]) == code:
                other = u
                break
    if not other:
        raise HTTPException(404, "Nenhum jogador com esse código")
    for a, b in ((user["user_id"], other["user_id"]), (other["user_id"], user["user_id"])):
        await db.friends.update_one({"user_id": a, "friend_id": b},
                                    {"$setOnInsert": {"user_id": a, "friend_id": b, "created_at": now_utc()}}, upsert=True)
    return _pub(other)


@api.delete("/friends/{friend_id}")
async def remove_friend(friend_id: str, user=Depends(get_user)):
    # Removing a friendship is an explicit user action, narrowly filtered to this pair.
    await db.friends.delete_many({"$or": [{"user_id": user["user_id"], "friend_id": friend_id},
                                          {"user_id": friend_id, "friend_id": user["user_id"]}]})
    return {"ok": True}


class InviteIn(BaseModel):
    friend_id: str
    code: str


@api.post("/invites")
async def send_invite(body: InviteIn, user=Depends(get_user)):
    if not await db.friends.find_one({"user_id": user["user_id"], "friend_id": body.friend_id}):
        raise HTTPException(403, "Só é possível convidar amigos")
    room = await load_room(body.code.upper())
    if seat_of(room, user["user_id"]) is None:
        raise HTTPException(403, "Você precisa estar na mesa")
    await db.invites.insert_one({"invite_id": uuid.uuid4().hex[:12], "to": body.friend_id, "from": user["user_id"],
                                 "from_name": user.get("name"), "code": room["code"], "game": room["game"],
                                 "variant": room["variant"], "seen": False, "created_at": now_utc()})
    return {"ok": True}


@api.get("/invites")
async def my_invites(user=Depends(get_user)):
    since = now_utc() - timedelta(minutes=15)
    inv = await db.invites.find({"to": user["user_id"], "seen": False, "created_at": {"$gte": since}},
                                {"_id": 0}).sort("created_at", -1).to_list(20)
    out, seen_codes = [], set()
    for i in inv:
        if i["code"] in seen_codes:
            continue
        room = await db.rooms.find_one({"code": i["code"]}, {"_id": 0, "status": 1, "seats": 1})
        # hide invites for finished/full tables or tables I'm already sitting at
        if not room or room["status"] == "finished" or any(s and s["user_id"] == user["user_id"] for s in room["seats"]) \
                or all(room["seats"]):
            continue
        seen_codes.add(i["code"])
        i["created_at"] = i["created_at"].isoformat()
        out.append(i)
    return out[:5]


@api.post("/invites/{invite_id}/dismiss")
async def dismiss_invite(invite_id: str, user=Depends(get_user)):
    await db.invites.update_one({"invite_id": invite_id, "to": user["user_id"]}, {"$set": {"seen": True}})
    return {"ok": True}


# ---------------------------------------------------------------- tournaments
BLIND_MULTS = [1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64, 96, 128, 192, 256]


class TournamentIn(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    game: Literal["truco", "poker"]
    variant: Literal["paulista", "mineiro", "holdem", "omaha"]
    team_size: int = Field(1, ge=1, le=2)
    max_players: int = Field(ge=2, le=32)
    entry_fee: int = Field(ge=0, le=10_000_000)
    bonus: int = Field(0, ge=0, le=10_000_000)
    prize_split: list[int] = Field(min_length=1, max_length=10)
    starting_stack: int = Field(1500, ge=100, le=1_000_000)
    big_blind: int = Field(20, ge=2, le=100_000)
    hands_per_level: int = Field(8, ge=2, le=50)
    rebuy_enabled: bool = False
    rebuy_fee: int = Field(0, ge=0, le=10_000_000)
    rebuy_stack: int = Field(0, ge=0, le=1_000_000)
    rebuy_levels: int = Field(3, ge=1, le=20)
    max_rebuys: int = Field(3, ge=1, le=20)
    addon_enabled: bool = False
    addon_fee: int = Field(0, ge=0, le=10_000_000)
    addon_stack: int = Field(0, ge=0, le=1_000_000)


def t_lock(tid):
    return room_lock(f"t:{tid}")


async def load_t(tid):
    t = await db.tournaments.find_one({"tid": tid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Torneio não encontrado")
    return t


async def save_t(t):
    await db.tournaments.replace_one({"tid": t["tid"]}, t)


def rebuy_open(t, level):
    return t["rebuy_enabled"] and level <= t["rebuy_levels"]


def addon_open(t, level):
    return t["addon_enabled"] and level <= (t["rebuy_levels"] if t["rebuy_enabled"] else 0) + 1


def poker_tinfo(t, g, level):
    hpl = t["hands_per_level"]
    return {"tid": t["tid"], "name": t["name"], "level": level, "sb": g["sb"], "bb": g["bb"],
            "hands_to_next": hpl - (g.get("hand_no", 0) % hpl),
            "rebuy_open": rebuy_open(t, level), "addon_open": addon_open(t, level),
            "rebuy_fee": t["rebuy_fee"], "rebuy_stack": t["rebuy_stack"], "max_rebuys": t["max_rebuys"],
            "addon_fee": t["addon_fee"], "addon_stack": t["addon_stack"],
            "rebuy_wait_until": g.get("rebuy_wait_until")}


async def pay_tournament(t, groups):
    """groups: list of (start_place, [units]) — units sharing places start..start+len-1. unit = [user_ids]."""
    pool, split = t["prize_pool"], t["prize_split"]
    results = []
    for start, units in groups:
        if not units:
            continue
        pct = sum(split[p - 1] for p in range(start, start + len(units)) if p - 1 < len(split))
        per_unit = pool * pct // 100 // len(units)
        for u in units:
            for uid in u:
                results.append({"place": start, "user_id": uid, "prize": per_unit // len(u)})
    champs = [r for r in results if r["place"] == 1]
    rem = pool - sum(r["prize"] for r in results)
    for i, r in enumerate(champs):
        r["prize"] += rem // len(champs) + (1 if i < rem % len(champs) else 0)
    names = {p["user_id"]: p["name"] for p in t["players"]}
    for r in results:
        r["name"] = names.get(r["user_id"])
        if r["prize"] > 0:
            await credit(r["user_id"], r["prize"], "tournament_prize", note=t["name"])
    t["results"] = sorted(results, key=lambda r: r["place"])
    t["status"] = "finished"
    t["finished_at"] = now_utc()


async def poker_tournament_break(room):
    """Between hands: apply rebuys/add-ons, eliminate busted players, raise blinds, finish & pay."""
    t = await load_t(room["tournament"])
    g = room["state"]
    seats = [s for s in room["seats"] if s]
    for s in seats:
        if s.get("pending_add"):
            s["stack"] += s["pending_add"]
            s["pending_add"] = 0
    level = g.get("hand_no", 0) // t["hands_per_level"] + 1
    r_open = rebuy_open(t, level)
    alive = [s for s in seats if s["stack"] > 0]
    waiting = [s for s in seats if s["stack"] == 0 and not s.get("out") and not s.get("left") and r_open
               and s.get("rebuys", 0) < t["max_rebuys"]]
    if len(alive) <= 1 and waiting:
        if not g.get("rebuy_wait_until"):
            g["rebuy_wait_until"] = time.time() + 20
        if time.time() < g["rebuy_wait_until"]:
            room["tinfo"] = poker_tinfo(t, g, level)
            return "wait"
        waiting = []
    g.pop("rebuy_wait_until", None)
    remaining = len([s for s in seats if not s.get("out")])
    contrib = {k: p["total"] for k, p in (g.get("players") or {}).items()}
    idx = {id(s): i for i, s in enumerate(room["seats"]) if s}
    busted = [s for s in seats if s["stack"] == 0 and not s.get("out") and s not in waiting]
    # worst place first: players who left rank below busted ones; then fewer chips at hand start; later leavers rank higher
    def rank_key(s):  # ascending = worse place first
        if s.get("left"):
            return (2 if s.get("left_stack", 0) > 0 else 0, s.get("left_at", 0))
        return (1, contrib.get(str(idx[id(s)]), 0))
    busted.sort(key=rank_key)
    for s in busted:
        s["out"] = True
        t["places"][s["user_id"]] = remaining
        remaining -= 1
    g["bb"] = max(2, int(t["big_blind"] * BLIND_MULTS[min(level - 1, len(BLIND_MULTS) - 1)]))
    g["sb"] = g["bb"] // 2
    room["stake"] = g["bb"]
    room["tinfo"] = poker_tinfo(t, g, level)
    if (len(alive) == 1 and not waiting) or not alive:
        if alive:
            t["places"][alive[0]["user_id"]] = 1
        room["status"] = "finished"
        g["phase"] = "finished"
        await pay_tournament(t, [(p, [[uid]]) for uid, p in sorted(t["places"].items(), key=lambda kv: kv[1])])
        room["tinfo"]["finished"] = True
        await db.tournaments.update_one({"tid": t["tid"]}, {"$set": {
            "places": t["places"], "results": t["results"], "status": "finished", "finished_at": t["finished_at"]}})
        return "finished"
    await db.tournaments.update_one({"tid": t["tid"]}, {"$set": {"places": t["places"]}})
    return "go"


async def create_truco_match(t, r, i):
    m = t["bracket"][r][i]
    if m["units"][1] is None:
        m["winner"] = 0
        return
    a, b = m["units"]
    order = [a[0], b[0]] if t["team_size"] == 1 else [a[0], b[0], a[1], b[1]]
    info = {p["user_id"]: p for p in t["players"]}
    code = new_code()
    state = {"variant": t["variant"]}
    truco.start_game(state, len(order))
    await db.rooms.insert_one({
        "code": code, "game": "truco", "variant": t["variant"], "host_id": t["created_by"], "stake": 0,
        "status": "playing", "max_players": len(order), "state": state, "version": 0, "created_at": now_utc(),
        "seats": [{"user_id": u, "name": info[u]["name"], "picture": info[u].get("picture")} for u in order],
        "tournament": t["tid"], "match": [r, i],
        "tinfo": {"tid": t["tid"], "name": t["name"], "round": r, "rounds": None}})
    m["room"] = code


async def advance_bracket(t):
    while True:
        last = t["bracket"][-1]
        if any(m["winner"] is None for m in last):
            return
        if len(last) == 1:
            final = last[0]
            groups = [(1, [final["units"][final["winner"]]]), (2, [final["units"][1 - final["winner"]]])]
            for rnd in reversed(t["bracket"][:-1]):
                losers = [m["units"][1 - m["winner"]] for m in rnd if m["units"][1] is not None]
                groups.append((len(rnd) + 1, losers))
            await pay_tournament(t, groups)
            return
        winners = [m["units"][m["winner"]] for m in last]
        t["bracket"].append([{"units": [winners[k], winners[k + 1]], "room": None, "winner": None}
                             for k in range(0, len(winners), 2)])
        r = len(t["bracket"]) - 1
        for i in range(len(t["bracket"][r])):
            await create_truco_match(t, r, i)


async def truco_match_done(room, winner_team):
    async with t_lock(room["tournament"]):
        t = await load_t(room["tournament"])
        r, i = room["match"]
        m = t["bracket"][r][i]
        if m["winner"] is None:
            m["winner"] = winner_team
            await advance_bracket(t)
            await save_t(t)


def t_public(t, user_id):
    names = {p["user_id"]: p["name"] for p in t["players"]}
    out = {k: t.get(k) for k in ("tid", "name", "game", "variant", "team_size", "max_players", "entry_fee", "bonus",
                                 "prize_split", "prize_pool", "status", "starting_stack", "big_blind",
                                 "hands_per_level", "rebuy_enabled", "rebuy_fee", "rebuy_stack", "rebuy_levels",
                                 "max_rebuys", "addon_enabled", "addon_fee", "addon_stack", "results", "room_code")}
    out["created_at"] = t["created_at"].isoformat()
    out["players"] = t["players"]
    out["registered"] = any(p["user_id"] == user_id for p in t["players"])
    out["places"] = t.get("places", {})
    my_room = None
    if t.get("bracket"):
        out["bracket"] = [[{"units": [[names.get(u) for u in unit] if unit else None for unit in m["units"]],
                            "winner": m["winner"], "room": m["room"],
                            "mine": any(unit and user_id in unit for unit in m["units"])} for m in rnd]
                          for rnd in t["bracket"]]
        for rnd in t["bracket"]:
            for m in rnd:
                if m["winner"] is None and m["room"] and any(u and user_id in u for u in m["units"]):
                    my_room = m["room"]
    elif t.get("room_code") and out["registered"]:
        my_room = t["room_code"]
    out["my_room"] = my_room if t["status"] == "running" else None
    return out


@api.post("/tournaments")
async def create_tournament(body: TournamentIn, promoter=Depends(get_promoter)):
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    if sum(body.prize_split) != 100 or any(p <= 0 for p in body.prize_split):
        raise HTTPException(400, "A divisão do prêmio deve somar 100%")
    if body.game == "poker":
        if body.max_players > 6:
            raise HTTPException(400, "Torneio de poker: máximo de 6 jogadores (mesa única)")
        if body.big_blind * 10 > body.starting_stack:
            raise HTTPException(400, "Fichas iniciais devem ser pelo menos 10x o big blind")
        if body.rebuy_enabled and body.rebuy_stack <= 0:
            raise HTTPException(400, "Defina as fichas da recompra")
        if body.addon_enabled and body.addon_stack <= 0:
            raise HTTPException(400, "Defina as fichas do add-on")
    else:
        if body.max_players % body.team_size or body.max_players < 2 * body.team_size:
            raise HTTPException(400, "Número de jogadores inválido para o formato")
    t = body.model_dump()
    t.update({"tid": f"t_{uuid.uuid4().hex[:10]}", "status": "registering", "players": [], "prize_pool": body.bonus,
              "places": {}, "results": None, "bracket": None, "room_code": None,
              "created_by": promoter["user_id"], "created_at": now_utc()})
    if body.game == "poker":
        t["team_size"] = 1
    await db.tournaments.insert_one(t)
    return t_public(t, promoter["user_id"])


@api.get("/tournaments")
async def list_tournaments(user=Depends(get_user)):
    ts = await db.tournaments.find({"status": {"$ne": "cancelled"}}, {"_id": 0}).sort("created_at", -1).to_list(50)
    return [t_public(t, user["user_id"]) for t in ts]


@api.get("/tournaments/{tid}")
async def get_tournament(tid: str, user=Depends(get_user)):
    return t_public(await load_t(tid), user["user_id"])


@api.post("/tournaments/{tid}/register")
async def register_tournament(tid: str, user=Depends(get_user)):
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering":
            raise HTTPException(400, "Inscrições encerradas")
        if any(p["user_id"] == user["user_id"] for p in t["players"]):
            raise HTTPException(400, "Você já está inscrito")
        if len(t["players"]) >= t["max_players"]:
            raise HTTPException(400, "Torneio lotado")
        if t["entry_fee"] and not await debit(user["user_id"], t["entry_fee"], "tournament_entry", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para a inscrição")
        t["players"].append({"user_id": user["user_id"], "name": user.get("name") or user["email"].split("@")[0],
                             "picture": user.get("picture")})
        t["prize_pool"] += t["entry_fee"]
        await save_t(t)
    return t_public(t, user["user_id"])


@api.post("/tournaments/{tid}/unregister")
async def unregister_tournament(tid: str, user=Depends(get_user)):
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering" or not any(p["user_id"] == user["user_id"] for p in t["players"]):
            raise HTTPException(400, "Não é possível cancelar a inscrição")
        t["players"] = [p for p in t["players"] if p["user_id"] != user["user_id"]]
        t["prize_pool"] -= t["entry_fee"]
        await credit(user["user_id"], t["entry_fee"], "tournament_refund", note=t["name"])
        await save_t(t)
    return t_public(t, user["user_id"])


@api.post("/tournaments/{tid}/cancel")
async def cancel_tournament(tid: str, promoter=Depends(get_promoter)):
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering":
            raise HTTPException(400, "Só é possível cancelar antes do início")
        for p in t["players"]:
            await credit(p["user_id"], t["entry_fee"], "tournament_refund", note=t["name"])
        t["status"] = "cancelled"
        await save_t(t)
    return {"ok": True}


@api.post("/tournaments/{tid}/start")
async def start_tournament(tid: str, promoter=Depends(get_promoter)):
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering":
            raise HTTPException(400, "Torneio já iniciado")
        players = list(t["players"])
        secrets.SystemRandom().shuffle(players)
        if t["game"] == "poker":
            if len(players) < 2:
                raise HTTPException(400, "São necessários pelo menos 2 inscritos")
            code = new_code()
            g = {"phase": "waiting", "sb": t["big_blind"] // 2, "bb": t["big_blind"]}
            room = {"code": code, "game": "poker", "variant": t["variant"], "host_id": t["created_by"],
                    "stake": t["big_blind"], "status": "playing", "max_players": len(players), "state": g,
                    "version": 0, "created_at": now_utc(), "tournament": tid,
                    "seats": [{"user_id": p["user_id"], "name": p["name"], "picture": p.get("picture"),
                               "stack": t["starting_stack"], "rebuys": 0} for p in players]}
            room["tinfo"] = poker_tinfo(t, g, 1)
            poker.start_hand(await poker_engine_room(room))
            await db.rooms.insert_one(room)
            t["room_code"] = code
        else:
            ts = t["team_size"]
            if len(players) < 2 * ts or len(players) % ts:
                raise HTTPException(400, "Inscritos insuficientes" if len(players) < 2 * ts else
                                    "Para duplas o número de inscritos deve ser par")
            units = [[p["user_id"] for p in players[i:i + ts]] for i in range(0, len(players), ts)]
            size = 1 << (len(units) - 1).bit_length()
            byes = size - len(units)
            matches, idx = [], 0
            for m in range(size // 2):
                if m < byes:
                    matches.append({"units": [units[idx], None], "room": None, "winner": None})
                    idx += 1
                else:
                    matches.append({"units": [units[idx], units[idx + 1]], "room": None, "winner": None})
                    idx += 2
            t["bracket"] = [matches]
            for i in range(len(matches)):
                await create_truco_match(t, 0, i)
            await advance_bracket(t)
        if t["status"] == "registering":
            t["status"] = "running"
        t["started_at"] = now_utc()
        await save_t(t)
    return t_public(t, promoter["user_id"])


async def _tourney_seat(code, user):
    room = await load_room(code)
    seat = seat_of(room, user["user_id"])
    if not room.get("tournament") or room["game"] != "poker" or seat is None or room["status"] != "playing":
        raise HTTPException(400, "Indisponível")
    s = room["seats"][seat]
    if s.get("out") or s.get("left"):
        raise HTTPException(400, "Você foi eliminado")
    return room, seat, s, await load_t(room["tournament"])


def _add_chips(room, seat, s, chips):
    g = room["state"]
    p = (g.get("players") or {}).get(str(seat))
    if g.get("phase") == "playing" and p and not p["folded"]:
        s["pending_add"] = s.get("pending_add", 0) + chips
    else:
        s["stack"] += chips


@api.post("/rooms/{code}/rebuy")
async def tourney_rebuy(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room, seat, s, t = await _tourney_seat(code, user)
        if not rebuy_open(t, room["tinfo"]["level"]):
            raise HTTPException(400, "Período de recompra encerrado")
        if s["stack"] + s.get("pending_add", 0) > 0:
            raise HTTPException(400, "Recompra só quando suas fichas acabarem")
        p = (room["state"].get("players") or {}).get(str(seat))
        if room["state"].get("phase") == "playing" and p and not p["folded"]:
            raise HTTPException(400, "Aguarde o fim da mão para recomprar")
        if s.get("rebuys", 0) >= t["max_rebuys"]:
            raise HTTPException(400, "Limite de recompras atingido")
        if t["rebuy_fee"] and not await debit(user["user_id"], t["rebuy_fee"], "tournament_rebuy", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para a recompra")
        await db.tournaments.update_one({"tid": t["tid"]}, {"$inc": {"prize_pool": t["rebuy_fee"]}})
        s["rebuys"] = s.get("rebuys", 0) + 1
        _add_chips(room, seat, s, t["rebuy_stack"])
        await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/addon")
async def tourney_addon(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room, seat, s, t = await _tourney_seat(code, user)
        if not addon_open(t, room["tinfo"]["level"]):
            raise HTTPException(400, "Add-on indisponível neste nível")
        if s.get("addon_used"):
            raise HTTPException(400, "Você já fez o add-on")
        if t["addon_fee"] and not await debit(user["user_id"], t["addon_fee"], "tournament_addon", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para o add-on")
        await db.tournaments.update_one({"tid": t["tid"]}, {"$inc": {"prize_pool": t["addon_fee"]}})
        s["addon_used"] = True
        _add_chips(room, seat, s, t["addon_stack"])
        await save_room(room)
    return room_view(room, user["user_id"])


# ---------------------------------------------------------------- background dealer
async def sweeper():
    """Keeps tables moving (timeouts, next hands, tournament levels) even when nobody has the room open."""
    while True:
        await asyncio.sleep(3)
        try:
            codes = [r["code"] async for r in db.rooms.find({"status": "playing"}, {"_id": 0, "code": 1})]
            for c in codes:
                async with room_lock(c):
                    room = await load_room(c)
                    if await tick_room(room):
                        await save_room(room)
        except Exception as exc:
            logger.exception("sweeper: %s", exc)


# ---------------------------------------------------------------- public download page (shared link)
@api.api_route("/baixar", methods=["GET", "HEAD"], response_class=HTMLResponse)
async def download_page():
    android = os.environ.get("ANDROID_DOWNLOAD_URL", "").strip()
    ios = os.environ.get("IOS_DOWNLOAD_URL", "").strip()

    # Until the store/APK build exists, the buttons install Expo Go (free), which opens the published game.
    expo_android = "https://play.google.com/store/apps/details?id=host.exp.exponent"
    expo_ios = "https://apps.apple.com/app/expo-go/id982107779"

    def btn(url, fallback, label, sub):
        if url:
            return f'<a class="btn" href="{html_lib.escape(url)}">{label}<small>{sub}</small></a>'
        return f'<a class="btn" href="{fallback}">{label}<small>Instalar o Expo Go (grátis)</small></a>'

    body = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Baixar Truco/Poker</title>
<style>
body{{margin:0;font-family:-apple-system,Segoe UI,Roboto,sans-serif;background:#0F0F10;color:#F5F5F5;display:flex;
min-height:100vh;align-items:center;justify-content:center}}
.c{{max-width:420px;width:100%;padding:32px 24px;text-align:center}}
.logo{{font-size:56px}} h1{{margin:8px 0 4px;font-size:30px;letter-spacing:1px}}
p{{color:#B5B5B5;line-height:1.5}}
.btn{{display:block;margin:14px 0;padding:16px;border-radius:14px;background:#F5A623;color:#111;font-weight:800;
font-size:18px;text-decoration:none}} .btn small{{display:block;font-weight:600;font-size:13px;opacity:.75}}
.off{{background:#2A2A2C;color:#B0B0B0}}
.box{{background:#1A1A1C;border-radius:14px;padding:16px;margin-top:20px;text-align:left;font-size:14px;color:#CFCFCF}}
</style></head><body><div class="c">
<div class="logo">🃏</div><h1>Truco/Poker</h1>
<p>Truco e poker com amigos e família. Fichas fictícias, sem dinheiro real.</p>
{btn(android, expo_android, "Baixar para Android", "Google Play / APK")}
{btn(ios, expo_ios, "Baixar para iPhone", "App Store / TestFlight")}
<div class="box"><b>Como entrar no jogo:</b><br>1. Toque no botão acima e instale o <b>Expo Go</b> (grátis).<br>
2. Peça ao organizador o <b>código QR do Truco/Poker</b>.<br>3. Abra o Expo Go e escaneie o código. Pronto, é só jogar!</div>
</div></body></html>"""
    return HTMLResponse(body)




@api.api_route("/app", methods=["GET", "HEAD"])
async def direct_download():
    """Short WhatsApp-friendly link: goes straight to the Android install file when it exists, else the page."""
    from fastapi.responses import RedirectResponse
    android = os.environ.get("ANDROID_DOWNLOAD_URL", "").strip()
    return RedirectResponse(android or "/", status_code=302)


app.include_router(api)
app.add_middleware(CORSMiddleware, allow_credentials=True, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(ensure_indexes())
    app.state.sweeper = asyncio.create_task(sweeper())
    # Enforce the fixed promoter list: nobody outside PROMOTER_EMAILS keeps the role.
    await db.users.update_many({"role": "promoter", "email": {"$nin": list(PROMOTER_EMAILS)}},
                               {"$set": {"role": "player"}})
    await db.users.update_many({"email": {"$in": list(PROMOTER_EMAILS)}}, {"$set": {"role": "promoter"}})
    await db.users.update_many({"email": {"$in": list(PROMOTER_EMAILS)}, "custom_profile": {"$ne": True}},
                               {"$set": {"name": PROMOTER_NAME}})
    with suppress(Exception):
        await run_in_threadpool(init_storage)


@app.on_event("shutdown")
async def shutdown_db_client():
    for task in (app.state.index_task, app.state.sweeper):
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task
    client.close()


# ---------------------------------------------------------------- web version of the game (published link)
# The published domain root serves the exported Expo web build, so a shared link opens the game in the
# browser with Google sign-in — no install needed. Registered last so every /api route wins.
WEB_DIST = (ROOT_DIR / "web_dist").resolve()


@app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
async def web_app(path: str):
    from fastapi.responses import FileResponse
    if path.startswith("api/") or path == "api":
        raise HTTPException(404, "Not Found")
    if not (WEB_DIST / "index.html").exists():
        return await download_page()
    target = (WEB_DIST / path).resolve()
    if path and target.is_file() and WEB_DIST in target.parents:
        return FileResponse(target)
    return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})

import asyncio
import logging
import os
import re
import secrets
import string
import hashlib
import random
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

import governance as gov
import slot
import poker
from moderation import is_offensive
import truco

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')
import secure  # noqa: E402  (needs the .env loaded: encryption key)

client = AsyncIOMotorClient(os.environ['MONGO_URL'], tz_aware=True)
db = client[os.environ['DB_NAME']]
PROMOTER_EMAILS = {e.strip().lower() for e in os.environ.get('PROMOTER_EMAILS', '').split(',') if e.strip()}
# OWNER_EMAIL (optional) locks the single platform owner too; owners are only ever decided by env, never by the DB
PROMOTER_EMAILS |= {e.strip().lower() for e in os.environ.get('OWNER_EMAIL', '').split(',') if e.strip()}
logger = logging.getLogger(__name__)

INDEXES: dict[str, list[IndexModel]] = {
    "users": [IndexModel([("email", ASCENDING)], name="email", unique=True),
              IndexModel([("user_id", ASCENDING)], name="user_id", unique=True),
              IndexModel([("name", ASCENDING)], name="name"),
              IndexModel([("player_number", ASCENDING)], name="player_number", unique=True,
                         partialFilterExpression={"player_number": {"$exists": True}}),
              IndexModel([("cpf_hash", ASCENDING)], name="cpf_hash", unique=True,
                         partialFilterExpression={"cpf_hash": {"$exists": True}})],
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
    "admin_elevations": [IndexModel([("exp", ASCENDING)], name="ttl", expireAfterSeconds=0)],
    "audit": [IndexModel([("at", DESCENDING)], name="at")],
    "slot_daily": [IndexModel([("user_id", ASCENDING), ("day", ASCENDING)], name="user_day", unique=True)],
    "slot_spins": [IndexModel([("user_id", ASCENDING), ("at", DESCENDING)], name="user_at"),
                   IndexModel([("at", DESCENDING)], name="at")],
    "tournaments": [IndexModel([("tid", ASCENDING)], name="tid", unique=True),
                    IndexModel([("status", ASCENDING), ("created_at", DESCENDING)], name="status_created")],
}


async def migrate_secure_data() -> None:
    """One-time, idempotent: encrypt plaintext CPFs and hash plaintext session tokens left from older versions."""
    async for u in db.users.find({"cpf": {"$exists": True}}, {"_id": 0, "user_id": 1, "cpf": 1}):
        await db.users.update_one({"user_id": u["user_id"]}, {"$set": secure.cpf_fields(u["cpf"]), "$unset": {"cpf": ""}})
    with suppress(Exception):
        await db.users.drop_index("cpf")
    async for sdoc in db.user_sessions.find({"session_token": {"$not": {"$regex": "^h:"}}}, {"_id": 1, "session_token": 1}):
        with suppress(DuplicateKeyError):
            await db.user_sessions.update_one({"_id": sdoc["_id"]}, {"$set": {"session_token": secure.token_hash(sdoc["session_token"])}})


async def ensure_indexes() -> None:
    await migrate_secure_data()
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


OWNER_EMAIL = (os.environ.get("OWNER_EMAIL", "").split(",")[0].strip()
               or (sorted(PROMOTER_EMAILS)[0] if PROMOTER_EMAILS else "")).lower()


async def next_player_number(email):
    """Atomic public ID (#1, #2, ...). #1 is reserved for the platform owner."""
    if email.lower() == OWNER_EMAIL and not await db.users.find_one({"player_number": 1}, {"_id": 1}):
        return 1
    c = await db.counters.find_one_and_update({"_id": "player_number"}, {"$inc": {"seq": 1}}, upsert=True,
                                              return_document=ReturnDocument.AFTER)
    if c["seq"] == 1:  # #1 stays reserved for the owner even before they sign up
        c = await db.counters.find_one_and_update({"_id": "player_number"}, {"$inc": {"seq": 1}},
                                                  return_document=ReturnDocument.AFTER)
    return c["seq"]


async def ensure_player_number(u):
    if u.get("player_number"):
        return u
    n = await next_player_number(u["email"])
    r = await db.users.update_one({"user_id": u["user_id"], "player_number": {"$exists": False}}, {"$set": {"player_number": n}})
    if r.modified_count:
        u["player_number"] = n
        return u
    return await db.users.find_one({"user_id": u["user_id"]}, {"_id": 0})


async def backfill_player_numbers():
    """One-time migration: owner = #1, everyone else by registration date (#2, #3, ...)."""
    if not await db.counters.find_one({"_id": "player_number"}):
        users = await db.users.find({"player_number": {"$exists": False}}, {"_id": 0, "user_id": 1, "email": 1, "created_at": 1}) \
            .sort("created_at", 1).to_list(None)
        seq = 1
        for u in users:
            if u["email"].lower() == OWNER_EMAIL:
                await db.users.update_one({"user_id": u["user_id"]}, {"$set": {"player_number": 1}})
            else:
                seq += 1
                await db.users.update_one({"user_id": u["user_id"]}, {"$set": {"player_number": seq}})
        await db.counters.update_one({"_id": "player_number"}, {"$setOnInsert": {"seq": seq}}, upsert=True)
    async for u in db.users.find({"player_number": {"$exists": False}}, {"_id": 0}).sort("created_at", 1):
        await ensure_player_number(u)


def valid_cpf(d: str) -> bool:
    """11 digits, not all equal, both check digits correct."""
    if len(d) != 11 or not d.isdigit() or d == d[0] * 11:
        return False
    for n in (9, 10):
        tot = sum(int(d[i]) * (n + 1 - i) for i in range(n))
        if int(d[n]) != (tot * 10 % 11) % 10:
            return False
    return True


def need_cpf(user):
    if not user.get("cpf_hash"):
        raise HTTPException(403, "Cadastre seu CPF para jogar")


def id_query(q):
    """'15' or '#15' -> exact public-ID match."""
    s = q.strip().lstrip("#").strip()
    return {"player_number": int(s)} if s.isdigit() else None


def public_user(u):
    return {"user_id": u["user_id"], "player_number": u.get("player_number"), "email": u["email"], "name": u.get("name"), "picture": u.get("picture"),
            "balance": u.get("balance", 0) + (u.get("cents") or 0) / 100, "cents": u.get("cents") or 0,
            "cpf_set": bool(u.get("cpf_hash")), "cpf_mask": u.get("cpf_mask"), "role": u.get("role", "player"),
            "friend_code": u["user_id"].split("_")[-1][-6:].upper(), "referred_by": bool(u.get("referred_by")),
            "admin_role": gov.role_of(u), "agent_code": u.get("agent_code") if u.get("staff_role") == "agent" else None,
            "agent_id": u.get("agent_id"), "status": u.get("status", "active"), "gender": u.get("gender")}


async def get_user(request: Request):
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Não autenticado")
    raw = auth[7:]
    sess = await db.user_sessions.find_one({"session_token": secure.token_hash(raw)}, {"_id": 0})
    if not sess and raw and not raw.startswith("h:"):  # session created before tokens were hashed: hash it now
        sess = await db.user_sessions.find_one_and_update({"session_token": raw}, {"$set": {"session_token": secure.token_hash(raw)}},
                                                          projection={"_id": 0})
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
    if user.get("status") in ("suspended", "banned"):
        raise HTTPException(403, "Conta suspensa pela moderação")
    if not user.get("player_number"):
        user = await ensure_player_number(user)
    VOICE_OF[user["user_id"]] = user.get("gender") or "m"
    LAST_SEEN[user["user_id"]] = time.time()
    return user


LAST_SEEN: dict = {}  # user_id -> last request time (online = active in the last 45s)
ONLINE_SECS = 45


def is_online(uid):
    return time.time() - LAST_SEEN.get(uid, 0) < ONLINE_SECS


VOICE_OF: dict = {}  # user_id -> "m"/"f": only used to pick the truco voice; never shown to other players


async def get_promoter(user=Depends(get_user)):
    # Sole promoter(s) are fixed by the PROMOTER_EMAILS env var — the DB role alone is never trusted.
    if user["email"].lower() not in PROMOTER_EMAILS:
        raise HTTPException(403, "Acesso restrito ao promotor")
    return user


@api.post("/auth/session")
async def auth_session(body: SessionIn, request: Request):
    ipkey = f"login:{gov.client_ip(request)}"
    gov.check_lock(ipkey)
    async with httpx.AsyncClient(timeout=15) as hc:
        r = await hc.get("https://api.emergent.sh/auth/v1/env/oauth/session-data",
                         headers={"X-Session-ID": body.session_id})
    if r.status_code != 200:
        await gov.register_fail(request, None, "login", ipkey)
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
            "balance": 0, "role": role, "created_at": now_utc(), "player_number": await next_player_number(email)})
    token = data["session_token"]
    await db.user_sessions.update_one(
        {"session_token": secure.token_hash(token)},
        {"$set": {"session_token": secure.token_hash(token), "user_id": user_id, "expires_at": now_utc() + timedelta(days=7),
                  "created_at": now_utc()}}, upsert=True)
    user = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    return {"session_token": token, "user": public_user(user)}


@api.get("/auth/me")
async def me(user=Depends(get_user)):
    return public_user(user)


@api.post("/auth/logout")
async def logout(request: Request, user=Depends(get_user)):
    await db.user_sessions.delete_one({"session_token": secure.token_hash(request.headers["Authorization"][7:])})
    return {"ok": True}


# ---------------------------------------------------------------- wallet
async def ledger(user_id, amount, kind, balance_after, note="", by=None, room=None, by_agent=None):
    await db.transactions.insert_one({
        "tx_id": f"tx_{uuid.uuid4().hex[:16]}", "user_id": user_id, "amount": amount, "kind": kind,
        "balance_after": balance_after, "note": note, "by": by, "room": room, "created_at": now_utc(),
        **({"by_agent": by_agent} if by_agent else {})})


async def debit(user_id, amount, kind, room=None, note="", by=None, by_agent=None):
    u = await db.users.find_one_and_update({"user_id": user_id, "balance": {"$gte": amount}},
                                           {"$inc": {"balance": -amount}}, return_document=ReturnDocument.AFTER)
    if not u:
        return False
    await ledger(user_id, -amount, kind, u["balance"] + (u.get("cents") or 0) / 100, note, by, room, by_agent)
    return True


async def credit(user_id, amount, kind, room=None, note="", by=None, by_agent=None):
    if amount <= 0:
        return
    u = await db.users.find_one_and_update({"user_id": user_id}, {"$inc": {"balance": amount}},
                                           return_document=ReturnDocument.AFTER)
    await ledger(user_id, amount, kind, u["balance"] + (u.get("cents") or 0) / 100, note, by, room, by_agent)


async def wallet_move(user_id, cents, kind, room=None, note=""):
    """Exact centavo movement for micro-stakes tables: wallet = balance (whole chips) + cents (0-99).
    Integer arithmetic inside one atomic pipeline update - no floating-point drift."""
    if cents == 0:
        return True
    total = {"$add": [{"$multiply": ["$balance", 100]}, {"$ifNull": ["$cents", 0]}, cents]}
    filt = {"user_id": user_id}
    if cents < 0:
        filt["$expr"] = {"$gte": [{"$add": [{"$multiply": ["$balance", 100]}, {"$ifNull": ["$cents", 0]}]}, -cents]}
    u = await db.users.find_one_and_update(
        filt, [{"$set": {"balance": {"$toLong": {"$floor": {"$divide": [total, 100]}}},
                         "cents": {"$toInt": {"$mod": [total, 100]}}}}],
        return_document=ReturnDocument.AFTER)
    if not u:
        return False
    await ledger(user_id, cents / 100, kind, u["balance"] + u.get("cents", 0) / 100, note, None, room, None)
    return True


def wallet_cents(u):
    return (u.get("balance") or 0) * 100 + (u.get("cents") or 0)


async def room_debit(room, user_id, amt, kind):
    """Debit in the table's unit (centavos on micro-stakes tables, whole chips elsewhere)."""
    if room.get("cents"):
        return await wallet_move(user_id, -amt, kind, room=room["code"])
    return await debit(user_id, amt, kind, room=room["code"])


async def room_credit(room, user_id, amt, kind, note=""):
    if room.get("cents"):
        return await wallet_move(user_id, amt, kind, room=room["code"], note=note)
    return await credit(user_id, amt, kind, room=room["code"], note=note)


def buyin_range(room):
    st = room["stake"]
    return (max(100, st * 20), max(200, st * 200)) if room.get("cents") else (st * 20, st * 200)


def unit_amount(room, v):
    """Client amounts (chips, may have centavos) -> table unit."""
    if v is None:
        return None
    return int(round(v * 100)) if room.get("cents") else int(v)


def money_txt(room, v):
    return f"{v / 100:.2f}".replace(".", ",") if room.get("cents") else str(v)


def tx_out(t):
    return {k: t.get(k) for k in ("tx_id", "user_id", "amount", "kind", "balance_after", "note", "by", "room")} | {
        "created_at": t["created_at"].isoformat(), "user_name": t.get("user_name")}


class CpfIn(BaseModel):
    cpf: str = Field(min_length=11, max_length=18)


@api.post("/me/cpf")
async def set_cpf(body: CpfIn, user=Depends(get_user)):
    """One account per CPF: stored as the 11 digits only, unique index; it can't be changed afterwards."""
    d = re.sub(r"[^0-9]", "", body.cpf)  # ASCII digits only (unicode digits would bypass the unique index)
    if not valid_cpf(d):
        raise HTTPException(400, "CPF inválido. Confira os números digitados.")
    enc = secure.cpf_fields(d)
    if user.get("cpf_hash"):
        if user["cpf_hash"] == enc["cpf_hash"]:
            return public_user(user)
        raise HTTPException(400, "Sua conta já tem um CPF cadastrado")
    try:
        await db.users.update_one({"user_id": user["user_id"], "cpf_hash": {"$exists": False}}, {"$set": {**enc, "cpf_at": now_utc()}})
    except DuplicateKeyError:
        raise HTTPException(409, "Este CPF já está cadastrado em outra conta")
    return public_user(await db.users.find_one({"user_id": user["user_id"]}, {"_id": 0}))


@api.get("/me/stats")
async def my_stats(user=Depends(get_user)):
    async def n(kind):
        return await db.transactions.count_documents({"user_id": user["user_id"], "kind": kind})
    async def total(kinds):
        agg = await db.transactions.aggregate([{"$match": {"user_id": user["user_id"], "kind": {"$in": kinds}}},
                                               {"$group": {"_id": None, "s": {"$sum": "$amount"}}}]).to_list(1)
        return agg[0]["s"] if agg else 0
    tg, tw = await n("truco_stake"), await n("truco_win")
    te, tp = await n("tournament_entry"), await n("tournament_prize")
    agent = await db.users.find_one({"user_id": user.get("agent_id")}, {"_id": 0, "name": 1, "agent_code": 1}) if user.get("agent_id") else None
    return {"truco_games": tg, "truco_wins": tw, "truco_rate": round(100 * tw / tg) if tg else 0,
            "poker_tournaments": te, "poker_itm": tp, "poker_rate": round(100 * tp / te) if te else 0,
            "poker_cash_net": await total(["poker_buyin", "poker_cashout"]),
            "agent": {"name": agent.get("name"), "code": agent.get("agent_code")} if agent else None}


class ChipRequestIn(BaseModel):
    type: Literal["deposit", "withdraw"]
    amount: int = Field(gt=0, le=100_000_000)
    note: str = Field("", max_length=140)


@api.post("/wallet/request")
async def chip_request(body: ChipRequestIn, user=Depends(get_user)):
    need_cpf(user)
    """Player asks their promoter (or the owner) to add/withdraw chips; staff settle it from their panel."""
    gov.check_player(user)
    if body.type == "deposit":
        raise HTTPException(400, "Pedido de fichas desativado. Fale com o seu promotor para receber fichas.")
    if body.amount > user.get("balance", 0):
        raise HTTPException(400, "Saldo insuficiente para o saque")
    req = {"req_id": uuid.uuid4().hex[:12], "user_id": user["user_id"], "name": user.get("name"), "type": body.type,
           "amount": body.amount, "note": body.note, "agent_id": user.get("agent_id"), "status": "pending", "created_at": now_utc()}
    await db.chip_requests.insert_one(dict(req))
    req["created_at"] = req["created_at"].isoformat()
    return req


@api.get("/wallet/requests")
async def my_chip_requests(user=Depends(get_user)):
    rows = await db.chip_requests.find({"user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(20)
    for r in rows:
        r["created_at"] = r["created_at"].isoformat()
    return rows


@api.get("/staff/requests")
async def staff_requests(user=Depends(get_user)):
    role = gov.role_of(user)
    if role not in ("owner", "agent"):
        raise HTTPException(403, "Sem permissão")
    q = {"status": "pending"} | ({"agent_id": user["user_id"]} if role == "agent" else {})
    rows = await db.chip_requests.find(q, {"_id": 0}).sort("created_at", -1).to_list(100)
    for r in rows:
        r["created_at"] = r["created_at"].isoformat()
    return rows


class ResolveIn(BaseModel):
    approve: bool


@api.post("/staff/requests/{req_id}")
async def resolve_request(req_id: str, body: ResolveIn, user=Depends(get_user)):
    role = gov.role_of(user)
    r = await db.chip_requests.find_one({"req_id": req_id, "status": "pending"}, {"_id": 0})
    if not r or role not in ("owner", "agent") or (role == "agent" and r.get("agent_id") != user["user_id"]):
        raise HTTPException(404, "Pedido não encontrado")
    if body.approve:
        target = await db.users.find_one({"user_id": r["user_id"]}, {"_id": 0})
        kind = "credit" if r["type"] == "deposit" else "debit"
        if role == "owner":
            await do_adjust(target, r["amount"], kind, f"Pedido {req_id}", user)
        else:
            await gov.agent_adjust(gov.AgentAdjustIn(user_id=r["user_id"], amount=r["amount"], type=kind, reason=f"Pedido {req_id}"), user)
    await db.chip_requests.update_one({"req_id": req_id}, {"$set": {"status": "approved" if body.approve else "rejected", "by": user["user_id"]}})
    await gov.audit(user, "chip_request.approve" if body.approve else "chip_request.reject", r["user_id"], {"valor": r["amount"], "tipo": r["type"]})
    return {"ok": True}


@api.get("/players/{uid}/stats")
async def player_stats(uid: str, user=Depends(get_user)):
    """Public game counts for the player card (no balances or private data)."""
    if uid.startswith("bot_"):  # free-table players: plausible public counts, no friendship
        h = int(hashlib.sha256(uid.encode()).hexdigest()[:8], 16)
        g = 40 + h % 400
        return {"me": False, "is_friend": False, "requested": False, "no_friend": True, "truco_games": g,
                "truco_wins": g * (40 + h % 25) // 100, "poker_tables": 0, "tournaments": h % 6, "tournament_prizes": h % 3}
    rows = await db.transactions.aggregate([
        {"$match": {"user_id": uid, "kind": {"$in": ["truco_stake", "truco_win", "poker_buyin", "tournament_entry", "tournament_prize"]}}},
        {"$group": {"_id": "$kind", "n": {"$sum": 1}, "rooms": {"$addToSet": "$room"}}}]).to_list(10)
    k = {r["_id"]: r for r in rows}
    n = lambda kind: k.get(kind, {}).get("n", 0)  # noqa: E731
    is_friend = bool(await db.friends.find_one({"user_id": user["user_id"], "friend_id": uid}))
    requested = bool(await db.friend_requests.find_one({"from_id": user["user_id"], "to_id": uid}))
    return {"me": uid == user["user_id"], "is_friend": is_friend, "requested": requested,
            "truco_games": n("truco_stake"), "truco_wins": n("truco_win"),
            "poker_tables": len([x for x in k.get("poker_buyin", {}).get("rooms", []) if x]),
            "tournaments": n("tournament_entry"), "tournament_prizes": n("tournament_prize")}


@api.get("/wallet/transactions")
async def my_transactions(user=Depends(get_user), limit: int = Query(50, ge=1, le=200)):
    txs = await db.transactions.find({"user_id": user["user_id"]}, {"_id": 0}).sort("created_at", -1).to_list(limit)
    return {"balance": user.get("balance", 0) + (user.get("cents") or 0) / 100, "transactions": [tx_out(t) for t in txs]}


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
        filt = id_query(q) or {"$or": [{"name": rx}, {"email": rx}, {"user_id": rx}]}
    users = await db.users.find(filt, {"_id": 0}).sort("player_number", 1).to_list(100)
    return [public_user(u) for u in users]


@api.post("/promoter/adjust")
async def promoter_adjust(body: AdjustIn, request: Request, promoter=Depends(get_promoter)):
    await gov.require_critical(request, promoter)
    target = await db.users.find_one({"user_id": body.user_id}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Jogador não encontrado")
    await gov.step_up(request, promoter, body.amount, target)
    out = await do_adjust(target, body.amount, body.type, body.note, promoter)
    await gov.audit(promoter, f"balance.{body.type}", body.user_id, {"nome": target.get("name"), "valor": body.amount, "motivo": body.note})
    return out


async def do_adjust(target, amount, kind, note, actor):
    body = AdjustIn(user_id=target["user_id"], amount=amount, type=kind, note=note[:140])
    by = actor["name"] or actor["email"]
    if body.type == "credit":
        await gov.check_transfer(target, body.amount)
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


# heartbeat: every room poll/action marks the player as connected at that table
OFFLINE_SECS = 8
# cash poker: a short app switch (e.g. to WhatsApp) must not stand the player up; while away the seat auto checks/folds
POKER_STANDUP_SECS = 60
_seen: dict[tuple, float] = {}


def mark_seen(code, uid):
    _seen[(code, uid)] = time.time()


def is_offline(code, uid, secs=OFFLINE_SECS):
    t = _seen.get((code, uid))
    return t is not None and time.time() - t > secs


class CreateRoomIn(BaseModel):
    game: Literal["truco", "poker"]
    variant: Literal["paulista", "mineiro", "holdem", "omaha"]
    stake: int = Field(ge=1, le=1_000_000)  # truco: aposta por jogador; poker: big blind
    players: int = Field(4, ge=2, le=9)  # poker: 2–9 seats (9-max), truco: 2 or 4
    buy_in: Optional[float] = None  # chips; micro-stakes tables accept centavos (e.g. 1.50)
    public: bool = False  # open table: listed in "Mesas livres", anyone can sit
    micro: Optional[Literal["0.01/0.02", "0.02/0.05", "0.05/0.10"]] = None  # poker cash micro-stakes blinds


class JoinIn(BaseModel):
    buy_in: Optional[float] = None


class ActionIn(BaseModel):
    action: str
    card: Optional[str] = None
    covered: bool = False
    amount: int = 0


def seat_of(room, user_id):
    for i, s in enumerate(room["seats"]):
        if s and s["user_id"] == user_id:
            return i
    return None


def room_view(room, user_id):
    seat = seat_of(room, user_id)
    out = {k: room.get(k) for k in ("code", "game", "variant", "host_id", "stake", "status", "max_players",
                                    "version", "tournament", "tinfo", "notice", "micro", "free")}
    out["cents"] = bool(room.get("cents"))
    out["seats"] = [{"user_id": s["user_id"], "name": s["name"], "picture": s.get("picture"),
                     "stack": s.get("stack"), "out": s.get("out", False), "rebuys": s.get("rebuys", 0),
                     "addon_used": s.get("addon_used", False), "pending_add": s.get("pending_add", 0),
                     "away": s.get("away", False), "buy_in": s.get("buy_in"), "voice": s.get("voice") or VOICE_OF.get(s["user_id"], "m")}
                    if s else None for s in room["seats"]]
    out["my_seat"] = seat
    out["server_time"] = datetime.now(timezone.utc).timestamp()
    out["chat"] = room.get("chat", [])[-40:]
    out["rake_percent"] = 0 if room.get("tournament") else (
        gov.SETTINGS["truco_fee_percent"] if room["game"] == "truco" else gov.SETTINGS["rake_percent"])
    out["paused"] = bool(room.get("paused"))
    dc = (room.get("disconnected") or {}).get(user_id)
    out["you_disconnected"] = bool(dc and seat is None and time.time() - dc < 600)
    if room["game"] == "truco":
        out["state"] = truco.view(room.get("state"), seat) if room.get("state") else None
        out["pot"] = room["stake"] * room["max_players"] if room["status"] != "waiting" else 0
    else:
        out["state"] = poker.view({"game": room.get("state") or {}, "seats": room["seats"],
                                   "variant": room["variant"], "code": room["code"]}, seat)
        out["min_buy_in"], out["max_buy_in"] = buyin_range(room)
        if seat is not None:
            out["bonus"] = {"pending": ((room.get("bonus") or {}).get(str(seat)) or {}).get("amt"),
                            "last": (room.get("bonus_last") or {}).get(str(seat)), "max": max(1, room["stake"] * 5)}
    return out


async def load_room(code):
    room = await db.rooms.find_one({"code": code.upper()}, {"_id": 0})
    if not room:
        raise HTTPException(404, "Sala não encontrada")
    return room




async def promoter_user_id():
    u = await db.users.find_one({"email": {"$in": list(PROMOTER_EMAILS)}}, {"_id": 0, "user_id": 1})
    return u["user_id"] if u else None


async def save_room(room):
    st = room.get("state") or {}
    if st.get("rake_pending"):
        pid = await promoter_user_id()
        res = st.get("results") or []
        net = sum(r.get("amount", 0) for r in res)
        k = 100 if room.get("cents") else 1  # rake_events always recorded in chips
        cv = (lambda v: v / k) if k > 1 else (lambda v: v)
        await db.rake_events.insert_one({"room": room["code"], "amount": cv(st["rake_pending"]), "at": now_utc(), "game": "poker",
                                         "unit": "cents" if k > 1 else "chips", "hand_no": st.get("hand_no"),
                                         "gross": cv(net + st["rake_pending"]), "net": cv(net),
                                         "user_ids": [x["user_id"] for x in room["seats"] if x]})
        if pid:
            await room_credit(room, pid, st["rake_pending"], "rake",
                              note=f"Taxa poker mão #{st.get('hand_no')} · pote {money_txt(room, net + st['rake_pending'])} · líquido {money_txt(room, net)}")
            st["rake_pending"] = 0
    room["version"] = room.get("version", 0) + 1
    room["updated_at"] = now_utc()
    await db.rooms.replace_one({"code": room["code"]}, room)


async def settle_truco(room):
    st = room["state"]
    if room["status"] == "finished" or st.get("phase") != "game_over":
        return
    room["status"] = "finished"
    if room.get("free"):
        return  # free game: no stake, no prize, no fee
    if room.get("tournament"):
        await truco_match_done(room, st["winner_team"])
        return
    pot = room["stake"] * room["max_players"]
    rake = int(pot * gov.SETTINGS["truco_fee_percent"] // 100)
    st["rake"] = rake
    if rake:
        pid = await promoter_user_id()
        if pid:
            await credit(pid, rake, "rake", room=room["code"],
                         note=f"Taxa truco {gov.SETTINGS['truco_fee_percent']}% · pote {pot} · líquido {pot - rake}")
        await db.rake_events.insert_one({"room": room["code"], "amount": rake, "at": now_utc(), "game": "truco",
                                         "gross": pot, "net": pot - rake,
                                         "user_ids": [x["user_id"] for x in room["seats"] if x]})
    winners = [s for i, s in enumerate(room["seats"]) if s and i % 2 == st["winner_team"]]
    st["gross"], st["net"] = pot, pot - rake
    share, rem = divmod(pot - rake, len(winners))
    for i, w in enumerate(winners):
        await credit(w["user_id"], share + (1 if i < rem else 0), "truco_win", room=room["code"],
                     note=f"Pote {pot} − taxa {rake}")


async def cash_out_leavers(room):
    """Cash poker: all-in players who left mid-hand keep their seat (and their share of the pot) until the hand ends,
    then they stand up and the whole stack goes back to the wallet."""
    st = room.get("state") or {}
    if st.get("phase") == "playing":
        return False
    changed = False
    for i, s in enumerate(room["seats"]):
        if s and s.get("leaving"):
            room["seats"][i] = None
            await room_credit(room, s["user_id"], s["stack"], "poker_cashout")
            pb = (room.get("bonus") or {}).pop(str(i), None)
            if pb:  # all-in leaver: a bonus not dealt yet goes back to the wallet
                await credit(pb["uid"], pb["amt"], "poker_bonus_refund", room["code"], "Aposta bônus devolvida")
            changed = True
    if changed:
        if len([s for s in room["seats"] if s]) < 2:
            room["status"] = "waiting" if any(room["seats"]) else "finished"
            st["phase"] = "waiting"
        if not any(s and s["user_id"] == room["host_id"] for s in room["seats"]):
            nxt = next((s for s in room["seats"] if s), None)
            if nxt:
                room["host_id"] = nxt["user_id"]
    return changed


# Aposta bônus (side bet on your next hole cards, cash Hold'em only, fictitious chips): total return x stake
BONUS_PAYS = [("Par de Ases", 30), ("A-K do mesmo naipe", 25), ("Par na mão", 10)]


def bonus_result(hole):
    r = sorted(c[0] for c in hole)
    suited = hole[0][1] == hole[1][1]
    if r == ["A", "A"]:
        return BONUS_PAYS[0]
    if set(r) == {"A", "K"} and suited:
        return BONUS_PAYS[1]
    if r[0] == r[1]:
        return BONUS_PAYS[2]
    return None


async def start_poker_hand(room):
    """Deal a new hand, then settle any pending bonus bets on the freshly dealt hole cards."""
    poker.start_hand(await poker_engine_room(room))
    pend = room.get("bonus") or {}
    if not pend:
        return
    players = (room["state"] or {}).get("players") or {}
    last = room.setdefault("bonus_last", {})
    for s, b in list(pend.items()):
        seat = room["seats"][int(s)] if int(s) < len(room["seats"]) else None
        pl = players.get(s)
        if not pl or not seat or seat["user_id"] != b["uid"]:
            continue  # not dealt in this hand: the bet waits for the next one
        res = bonus_result(pl["hole"])
        win = b["amt"] * res[1] if res else 0
        if win:
            await credit(b["uid"], win, "poker_bonus_win", room["code"], f"Aposta bônus: {res[0]}")
        last[s] = {"amt": b["amt"], "win": win, "label": res[0] if res else "Sem prêmio", "hand_no": room["state"].get("hand_no")}
        del pend[s]


class BonusIn(BaseModel):
    amount: int = Field(ge=1, le=1_000_000)


@api.post("/rooms/{code}/bonus")
async def poker_bonus(code: str, body: BonusIn, user=Depends(get_user)):
    """Aposta bônus: pay now, settled on your next hand's hole cards (Par 10x, A-K naipado 25x, Par de Ases 30x)."""
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if room["game"] != "poker" or room.get("tournament") or room.get("cents") or room["variant"] != "holdem" or seat is None:
            raise HTTPException(400, "Aposta bônus só em mesas cash de Hold'em")
        if body.amount > max(1, room["stake"] * 5):
            raise HTTPException(400, f"Aposta bônus máxima: {room['stake'] * 5} fichas")
        pend = room.setdefault("bonus", {})
        if str(seat) in pend:
            raise HTTPException(400, "Você já tem uma aposta bônus para a próxima mão")
        if not await debit(user["user_id"], body.amount, "poker_bonus_bet", room["code"], "Aposta bônus"):
            raise HTTPException(400, "Saldo insuficiente na carteira")
        pend[str(seat)] = {"uid": user["user_id"], "amt": body.amount}
        await save_room(room)
    return {"ok": True}


@api.post("/rooms/{code}/show")
async def poker_show(code: str, user=Depends(get_user)):
    """Mostrar cartas: reveal your hole cards to the table once you are out of the hand or it is over."""
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        pl = ((room.get("state") or {}).get("players") or {}).get(str(seat)) if room["game"] == "poker" else None
        if not pl or not (pl["folded"] or room["state"].get("phase") == "hand_over"):
            raise HTTPException(400, "Você pode mostrar as cartas depois de correr ou no fim da mão")
        pl["shown"] = True
        await save_room(room)
    return {"ok": True}


async def poker_engine_room(room):
    """Poker engine expects game state at room['game']; adapt the stored doc."""
    return {"game": room["state"], "seats": room["seats"], "variant": room["variant"], "code": room["code"],
            "rake_pct": 0 if room.get("tournament") else gov.SETTINGS["rake_percent"],
            "rake_cap": gov.SETTINGS["rake_cap"], "nfnd": gov.SETTINGS["no_flop_no_drop"]}


async def tick_room(room):
    if room["status"] != "playing" or room.get("paused"):
        return False
    if room["game"] == "truco":
        st = room["state"]
        a = truco.actor(st)
        # a disconnected player is not botted right away: like everyone, only after 2 consecutive missed turns
        changed = truco.tick(st)
        if room["state"]["phase"] == "game_over" and room["status"] != "finished":
            await settle_truco(room)
            return True  # persist "finished" so the prize is never paid twice
        return changed
    if room.get("tournament"):
        g = room["state"]
        if g.get("phase") == "waiting" or (g.get("phase") == "hand_over" and time.time() - g.get("ended_at", time.time()) > 5):
            res = await poker_tournament_break(room)
            if res in ("finished", "closed"):
                return True
            if res == "wait":
                return True  # persist rebuy_wait_until, or the 20s rebuy window restarts on every tick
            if g.get("phase") == "waiting":
                await start_poker_hand(room)
                return True
    g = room["state"] or {}
    if not room.get("tournament") and await cash_out_leavers(room):
        return True
    if g.get("phase") == "playing" and g.get("turn") is not None:
        s = room["seats"][g["turn"]]
        if s and (s.get("away") or is_offline(room["code"], s["user_id"])):
            s["away"] = True  # Ausente (sit out): auto check/fold instantly, never eliminated for being offline
            p = g["players"][str(g["turn"])]
            poker.act(await poker_engine_room(room), g["turn"], "check" if p["bet"] >= g["current_bet"] else "fold")
            return True
    if g.get("phase") == "hand_over" and time.time() - g.get("ended_at", time.time()) > 5:
        await start_poker_hand(room)  # next cash hand goes through the wrapper so pending bonus bets settle
        return True
    return poker.tick(await poker_engine_room(room))


async def poker_disconnects():
    """Cash poker: a player offline for POKER_STANDUP_SECS stands up and gets the stack back in the wallet."""
    rooms = db.rooms.find({"game": "poker", "status": {"$in": ["playing", "waiting"]}, "tournament": {"$exists": False}},
                          {"_id": 0, "code": 1, "seats": 1})
    async for r in rooms:
        for s in r["seats"]:
            if s and is_offline(r["code"], s["user_id"], POKER_STANDUP_SECS):
                u = await db.users.find_one({"user_id": s["user_id"]}, {"_id": 0})
                if not u:
                    continue
                await leave_room(r["code"], u)
                _seen.pop((r["code"], s["user_id"]), None)
                await db.rooms.update_one({"code": r["code"]}, {"$set": {f"disconnected.{s['user_id']}": time.time()}})


def new_code():
    return "".join(secrets.choice(string.ascii_uppercase.replace("O", "").replace("I", "") + "23456789")
                   for _ in range(6))


@api.post("/rooms")
async def create_room(body: CreateRoomIn, user=Depends(get_user)):
    need_cpf(user)
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    gov.feature("truco" if body.game == "truco" else "cash_poker")
    micro = {"0.01/0.02": (1, 2), "0.02/0.05": (2, 5), "0.05/0.10": (5, 10)}.get(body.micro) if body.game == "poker" else None
    proto = {"stake": micro[1] if micro else body.stake, "cents": bool(micro), "code": ""}
    buy = unit_amount(proto, body.buy_in) if body.game == "poker" else None
    await gov.check_new_table(user, 1 if micro else body.stake, (buy / 100 if micro else buy) if buy else None)
    if body.game == "truco" and user.get("balance", 0) < body.stake:
        raise HTTPException(400, "Saldo insuficiente para a aposta da mesa")
    if body.game == "poker":
        lo, hi = buyin_range(proto)
        amt = buy or lo
        if not lo <= amt <= hi:
            raise HTTPException(400, f"Buy-in deve ser entre {money_txt(proto, lo)} e {money_txt(proto, hi)}")
        if (wallet_cents(user) if micro else user.get("balance", 0)) < amt:
            raise HTTPException(400, "Saldo insuficiente para o buy-in")
    n = min(body.players, 9) if body.game == "poker" else (2 if body.players == 2 else 4)
    code = new_code()
    room = {"code": code, "game": body.game, "variant": body.variant, "host_id": user["user_id"],
            "stake": body.stake, "status": "waiting", "max_players": n, "seats": [None] * n, "state": None,
            "version": 0, "created_at": now_utc(), "public": body.public}
    if body.game == "poker":
        room["state"] = {"phase": "waiting", "sb": max(1, body.stake // 2), "bb": body.stake}
        if micro:  # engine runs in centavos; stake = big blind in centavos
            room.update({"stake": micro[1], "cents": True, "micro": body.micro})
            room["state"].update({"sb": micro[0], "bb": micro[1]})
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
        gov.feature("truco" if room["game"] == "truco" else "cash_poker")
        buy_in = unit_amount(room, buy_in) if room["game"] == "poker" else None
        await gov.check_new_table(user, None, (buy_in / 100 if room.get("cents") else buy_in) if buy_in else None)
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
            lo, hi = buyin_range(room)
            amt = buy_in or lo
            if not lo <= amt <= hi:
                raise HTTPException(400, f"Buy-in deve ser entre {money_txt(room, lo)} e {money_txt(room, hi)}")
            if not await room_debit(room, user["user_id"], amt, "poker_buyin"):
                raise HTTPException(400, "Saldo insuficiente para o buy-in")
            seat["stack"] = amt
            seat["buy_in"] = amt
        room["seats"][free[0]] = seat
        if room["game"] == "poker" and room["status"] == "playing" and room["state"].get("phase") == "waiting":
            await start_poker_hand(room)
        if room.get("public") and room["status"] == "waiting":
            full = all(room["seats"]) if room["game"] == "truco" else sum(1 for x in room["seats"] if x) >= 2
            if full:
                with suppress(HTTPException):  # e.g. someone lacks balance: table just keeps waiting
                    await _start_locked(room)
        await save_room(room)
        return room


GHOST_SECS = 45
_last_sweep = 0.0


async def sweep_ghost_rooms():
    """Tables that have not started yet: players who went offline (~45s) leave by themselves; an empty table closes.
    Games in progress keep the normal abandon rules."""
    global _last_sweep
    now = time.time()
    if now - _last_sweep < 15:  # throttled: lobby clients poll every few seconds
        return
    _last_sweep = now
    rows = await db.rooms.find({"status": "waiting", "tournament": {"$exists": False}}, {"_id": 0, "code": 1, "seats": 1, "created_at": 1}).to_list(200)
    for r in rows:
        created = r.get("created_at")
        age = (now_utc() - created).total_seconds() if created else 9999
        for s in r["seats"]:
            if not s:
                continue
            t = _seen.get((r["code"], s["user_id"]))
            # only players who are really offline (not just waiting in the lobby) leave by themselves
            gone = not is_online(s["user_id"]) and ((now - t > GHOST_SECS) if t is not None else age > 120)
            if gone:
                try:
                    await leave_room(r["code"], {"user_id": s["user_id"], "name": s.get("name")})
                except Exception as e:  # never break the lobby list
                    logging.getLogger(__name__).warning("ghost sweep %s: %s", r["code"], e)
        room = await db.rooms.find_one({"code": r["code"]}, {"_id": 0, "seats": 1, "status": 1})
        if room and room["status"] == "waiting" and not any(room["seats"]):
            await db.rooms.update_one({"code": r["code"], "status": "waiting"}, {"$set": {"status": "finished"}})


@api.get("/rooms/open")
async def open_rooms(user=Depends(get_user)):
    """Open (public) tables with a free seat — the 'Mesas livres' list."""
    await sweep_ghost_rooms()
    rooms = await db.rooms.find({"public": True, "seats": None, "status": {"$in": ["waiting", "playing"]},
                                 "tournament": {"$exists": False}}, {"_id": 0}).sort("created_at", -1).to_list(30)
    return [{"code": r["code"], "game": r["game"], "variant": r["variant"], "stake": r["stake"], "status": r["status"], "micro": r.get("micro"),
             "players": sum(1 for s in r["seats"] if s), "max_players": r["max_players"],
             "host": next((s["name"] for s in r["seats"] if s), None)}
            for r in rooms if not (r["game"] == "truco" and r["status"] != "waiting")
            and not any(s and s["user_id"] == user["user_id"] for s in r["seats"])]


@api.get("/rooms/mine")
async def my_rooms(user=Depends(get_user)):
    rooms = await db.rooms.find({"seats.user_id": user["user_id"], "status": {"$ne": "finished"}},
                                {"_id": 0}).sort("created_at", -1).to_list(20)
    return [{"code": r["code"], "game": r["game"], "variant": r["variant"], "stake": r["stake"], "micro": r.get("micro"),
             "status": r["status"], "players": sum(1 for s in r["seats"] if s), "max_players": r["max_players"]}
            for r in rooms]


@api.post("/rooms/{code}/join")
async def join_room(code: str, body: JoinIn, user=Depends(get_user)):
    need_cpf(user)
    mark_seen(code.upper(), user["user_id"])
    room = await _join(code.upper(), user, body.buy_in)
    return room_view(room, user["user_id"])


@api.get("/rooms/{code}")
async def get_room(code: str, user=Depends(get_user)):
    code = code.upper()
    mark_seen(code, user["user_id"])
    async with room_lock(code):
        room = await load_room(code)
        changed = await tick_room(room)
        seat = seat_of(room, user["user_id"])
        if seat is not None and room["seats"][seat].get("away") and not room["seats"][seat].get("leaving"):
            room["seats"][seat]["away"] = False  # back from "Ausente"
            changed = True
        if changed:
            await save_room(room)
    return room_view(room, user["user_id"])


TRUCO_SIGNALS = {"zap", "copas", "espadilha", "pica_fumo", "tres", "manilha", "nada"}


class SignalIn(BaseModel):
    signal: str


@api.post("/rooms/{code}/signal")
async def truco_signal(code: str, body: SignalIn, user=Depends(get_user)):
    """Truco em dupla: secret signal to the partner (stored per seat; truco.view only shows it to the partner)."""
    code = code.upper()
    if body.signal not in TRUCO_SIGNALS:
        raise HTTPException(400, "Sinal inválido")
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if room["game"] != "truco" or room["max_players"] != 4 or seat is None or room["status"] != "playing":
            raise HTTPException(400, "Sinais só no truco em dupla")
        mark_seen(code, user["user_id"])
        room["state"].setdefault("signals", {})[str(seat)] = {"s": body.signal, "at": time.time()}
        await save_room(room)
    return {"ok": True}


@api.post("/rooms/{code}/resume")
async def resume_control(code: str, user=Depends(get_user)):
    """Reassumir: take the seat back from the bot."""
    code = code.upper()
    mark_seen(code, user["user_id"])
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        st = room.get("state") or {}
        if seat is not None and seat in (st.get("bots") or []):
            st["bots"].remove(seat)
            st.setdefault("misses", {})[str(seat)] = 0
            if truco.actor(st) == seat:
                st["deadline"] = time.time() + truco.TURN_SECONDS
            await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/start")
async def start_room(code: str, user=Depends(get_user)):
    mark_seen(code.upper(), user["user_id"])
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
            await start_poker_hand(room)


@api.post("/rooms/{code}/action")
async def room_action(code: str, body: ActionIn, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if seat is None or room["status"] != "playing":
            raise HTTPException(400, "Você não está jogando nesta mesa")
        mark_seen(code, user["user_id"])
        if room.get("paused"):
            raise HTTPException(423, "Mesa pausada pela administração")
        gov.check_player(user)
        try:
            if room["game"] == "truco":
                if seat in (room["state"].get("bots") or []):
                    room["state"]["bots"].remove(seat)  # any manual move takes control back from the bot
                room["state"].setdefault("misses", {})[str(seat)] = 0  # played by hand: the missed-turn count restarts
                truco.act(room["state"], seat, body.action, body.card, body.covered)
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


_last_text: dict = {}


@api.post("/rooms/{code}/chat")
async def room_chat(code: str, body: ChatIn, user=Depends(get_user)):
    code = code.upper()
    text = " ".join(body.text.split())
    if body.kind == "emoji" and text not in CHAT_EMOJIS:
        raise HTTPException(400, "Emoji inválido")
    if not text:
        raise HTTPException(400, "Mensagem vazia")
    if user.get("muted"):
        raise HTTPException(403, "Você foi silenciado pela moderação")
    if body.kind == "text" and is_offensive(text):
        raise HTTPException(400, "Mensagem bloqueada: linguagem ofensiva não é permitida")
    now = time.time()
    if now - _last_chat.get(user["user_id"], 0) < 1.0:
        raise HTTPException(429, "Calma! Aguarde um segundo entre mensagens")
    if body.kind == "text":
        if len(text) > 120:
            raise HTTPException(400, "Mensagem muito longa (máx. 120 caracteres)")
        text = re.sub(r"(.)\1{5,}", r"\1\1\1", text)  # "kkkkkkkkkk" -> "kkk"
        prev = _last_text.get((user["user_id"], code.upper()))
        if prev and prev[0].lower() == text.lower() and now - prev[1] < 15:
            raise HTTPException(429, "Não repita a mesma mensagem")
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if seat is None:
            raise HTTPException(403, "Só quem está na mesa pode conversar")
        if len(_last_chat) > 5000:
            _last_chat.clear()
        _last_chat[user["user_id"]] = now
        if body.kind == "text":
            if len(_last_text) > 5000:
                _last_text.clear()
            _last_text[(user["user_id"], code)] = (text, now)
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
            elif room["status"] == "finished" and ((room.get("state") or {}).get("last_result") or {}).get("reason") != "abandono":  # keep the result so the other side sees its victory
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
            st = room.get("state") or {}
            pl = (st.get("players") or {}).get(str(seat))
            if st.get("phase") == "playing" and pl and pl["allin"] and not pl["folded"]:
                # all-in: never fold them out of a pot they already paid for; they leave when the hand ends
                room["seats"][seat]["leaving"] = True
                room["seats"][seat]["away"] = True
                await save_room(room)
                return {"ok": True, "pending": True, "detail": "Você sai ao fim da mão — sua parte do pote continua garantida"}
            poker.fold_seat(await poker_engine_room(room), seat)
            stack = room["seats"][seat]["stack"]
            room["seats"][seat] = None
            pb = (room.get("bonus") or {}).pop(str(seat), None)
            if pb:  # leaving before the bonus was dealt: give it back
                await credit(pb["uid"], pb["amt"], "poker_bonus_refund", room["code"], "Aposta bônus devolvida")
            await room_credit(room, user["user_id"], stack, "poker_cashout")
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


class TopUpIn(BaseModel):
    amount: Optional[float] = None


@api.post("/rooms/{code}/topup")
async def cash_topup(code: str, body: TopUpIn, user=Depends(get_user)):
    """Cash poker: rebuy / top up your stack from the wallet while not in a live hand (e.g. after busting)."""
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        seat = seat_of(room, user["user_id"])
        if room["game"] != "poker" or room.get("tournament") or seat is None or room["status"] == "finished":
            raise HTTPException(400, "Recompra disponível só em mesas de poker cash")
        mark_seen(code, user["user_id"])
        gov.feature("rebuys")
        gov.check_player(user)
        st = room.get("state") or {}
        pl = (st.get("players") or {}).get(str(seat))
        if st.get("phase") == "playing" and pl and not pl["folded"]:
            raise HTTPException(400, "Termine a mão atual antes de recomprar")
        s = room["seats"][seat]
        lo, hi = buyin_range(room)
        # default: refill the stack back to the player's own buy-in (at least the table minimum)
        amt = unit_amount(room, body.amount) or min(max(max(s.get("buy_in") or lo, lo) - s["stack"], 0), hi - s["stack"])
        if amt <= 0 and not body.amount:
            raise HTTPException(400, "Sua pilha já está completa")
        if amt <= 0 or s["stack"] + amt > hi:
            raise HTTPException(400, f"Sua pilha pode ter no máximo {money_txt(room, hi)} fichas")
        if not await room_debit(room, user["user_id"], amt, "poker_buyin"):
            raise HTTPException(400, "Saldo insuficiente para a recompra")
        s["stack"] += amt
        if room["status"] == "playing" and st.get("phase") == "waiting":
            await start_poker_hand(room)
        await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/rematch")
async def rematch(code: str, user=Depends(get_user)):
    code = code.upper()
    async with room_lock(code):
        room = await load_room(code)
        if room["game"] != "truco" or room.get("tournament") or room["status"] != "finished" or \
                seat_of(room, user["user_id"]) is None:
            raise HTTPException(400, "Revanche indisponível")
        if room.get("free"):  # free game: same bots, new game right away
            room["state"] = {"variant": room["variant"]}
            truco.start_game(room["state"], room["max_players"])
            room["state"]["bots"] = [i for i, s in enumerate(room["seats"]) if s and s["user_id"].startswith("bot_")]
            room["status"] = "playing"
            await save_room(room)
            return room_view(room, user["user_id"])
        room["status"] = "waiting"
        room["state"] = None
        await save_room(room)
    return room_view(room, user["user_id"])


# ---------------------------------------------------------------- free truco (no stake, no prize) vs named bots
BOT_NAMES = ["Rafael", "Juliana", "Thiago", "Camila", "Lucas", "Fernanda", "Gustavo", "Larissa", "Bruno", "Patrícia",
             "Diego", "Aline", "Rodrigo", "Vanessa", "Marcelo", "Bianca", "Felipe", "Tatiane", "André", "Renata",
             "Leandro", "Priscila", "Vinícius", "Daniela", "Fábio", "Carla", "Henrique", "Jéssica", "Sérgio", "Natália"]
BOT_FEMALE = {"Juliana", "Camila", "Fernanda", "Larissa", "Patrícia", "Aline", "Vanessa", "Bianca", "Tatiane", "Renata",
              "Priscila", "Daniela", "Carla", "Jéssica", "Natália"}
BOT_SURN = ["Silva", "Souza", "Oliveira", "Santos", "Lima", "Pereira", "Costa", "Almeida", "Ferreira", "Rodrigues",
            "Carvalho", "Gomes", "Ribeiro", "Martins", "Araújo", "Barbosa", "Rocha", "Dias", "Moreira", "Teixeira"]


def bot_seat():
    first, last = random.choice(BOT_NAMES), random.choice(BOT_SURN)
    return {"user_id": f"bot_{uuid.uuid4().hex[:10]}", "name": f"{first} {last[0]}.", "picture": None,
            "voice": "f" if first in BOT_FEMALE else "m"}


class FreeIn(BaseModel):
    players: Literal[2, 4] = 2
    variant: Literal["paulista", "mineiro"] = "paulista"


@api.post("/rooms/free")
async def free_truco(body: FreeIn, user=Depends(get_user)):
    """Free game: stake 0, nobody wins or loses chips, opponents (and the partner in 2v2) are bots with real names."""
    gov.check_player(user)
    gov.feature("truco")
    busy = await db.rooms.find_one({"status": {"$in": ["waiting", "playing"]}, "seats.user_id": user["user_id"],
                                    "free": {"$ne": True}}, {"_id": 0, "code": 1})
    if busy:
        raise HTTPException(400, "Você já está em uma mesa. Saia dela para jogar grátis.")
    await db.rooms.update_many({"free": True, "status": {"$ne": "finished"}, "seats.user_id": user["user_id"]},
                               {"$set": {"status": "finished"}})  # one free table at a time
    n = body.players
    seats = [{"user_id": user["user_id"], "name": user.get("name") or "Jogador", "picture": user.get("picture")}] + \
        [bot_seat() for _ in range(n - 1)]
    state = {"variant": body.variant}
    truco.start_game(state, n)
    state["bots"] = list(range(1, n))
    room = {"code": new_code(), "game": "truco", "variant": body.variant, "host_id": user["user_id"], "stake": 0,
            "status": "playing", "max_players": n, "seats": seats, "state": state, "version": 0,
            "created_at": now_utc(), "public": False, "free": True}
    await db.rooms.insert_one(room)
    return room_view(await load_room(room["code"]), user["user_id"])


# ---------------------------------------------------------------- quick match
class QuickIn(BaseModel):
    game: Literal["truco", "poker"]
    variant: Literal["paulista", "mineiro", "holdem", "omaha"]
    stake: int = Field(ge=1, le=1_000_000)
    players: Literal[2, 4] = 2


@api.post("/quickmatch")
async def quickmatch(body: QuickIn, user=Depends(get_user)):
    need_cpf(user)
    """Seat the player at an open public table with the same game/variant/stake, or open a new one."""
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    gov.feature("truco" if body.game == "truco" else "cash_poker")
    mine = await db.rooms.find_one({"public": True, "status": {"$ne": "finished"}, "game": body.game,
                                    "seats.user_id": user["user_id"]}, {"_id": 0, "code": 1})
    if mine:
        return room_view(await load_room(mine["code"]), user["user_id"])
    statuses = ["waiting"] if body.game == "truco" else ["waiting", "playing"]
    q = {"public": True, "game": body.game, "variant": body.variant, "stake": body.stake,
         "status": {"$in": statuses}, "seats": None}
    if body.game == "truco":
        q["max_players"] = body.players
    cands = await db.rooms.find(q, {"_id": 0, "code": 1}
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
                                          players=body.players if body.game == "truco" else 5, buy_in=buy_in), user)
    await db.rooms.update_one({"code": room["code"]}, {"$set": {"public": True}})
    return room


# ---------------------------------------------------------------- daily rewards
BR_TZ = timezone(timedelta(hours=-3))
DAILY_TASKS = [
    {"id": "login", "label": "Bônus diário: entre no app", "goal": 1, "reward": 0.5},
    {"id": "play3", "label": "Jogue 3 partidas de truco ou mesas de poker", "goal": 3, "reward": 0.5},
    {"id": "win1", "label": "Vença 1 partida de truco ou prêmio de torneio", "goal": 1, "reward": 0.5},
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
    need_cpf(user)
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
    await wallet_move(user["user_id"], round(t["reward"] * 100), "daily_reward", note=t["label"])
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
    gender: Optional[str] = Field(None, pattern="^(m|f)$")  # Homem / Mulher: picks the truco voice only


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
    if body.gender is not None:
        upd["gender"] = body.gender
        VOICE_OF[user["user_id"]] = body.gender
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


async def _make_friends(a, b):
    for x, y in ((a, b), (b, a)):
        await db.friends.update_one({"user_id": x, "friend_id": y},
                                    {"$setOnInsert": {"user_id": x, "friend_id": y, "created_at": now_utc()}}, upsert=True)
    await db.friend_requests.delete_many({"$or": [{"from_id": a, "to_id": b}, {"from_id": b, "to_id": a}]})


async def _request_friend(user, other):
    """Friend request with accept/decline; if the other already asked you, it becomes a friendship at once."""
    if await db.friends.find_one({"user_id": user["user_id"], "friend_id": other["user_id"]}):
        raise HTTPException(400, "Vocês já são amigos")
    if await db.friend_requests.find_one({"from_id": other["user_id"], "to_id": user["user_id"]}):
        await _make_friends(user["user_id"], other["user_id"])
        return {**_pub(other), "status": "friends"}
    await db.friend_requests.update_one({"from_id": user["user_id"], "to_id": other["user_id"]},
                                        {"$setOnInsert": {"rid": f"fr_{uuid.uuid4().hex[:12]}", "from_id": user["user_id"],
                                                          "to_id": other["user_id"], "created_at": now_utc()}}, upsert=True)
    return {**_pub(other), "status": "requested"}


@api.get("/friends")
async def list_friends(user=Depends(get_user)):
    ids = [f["friend_id"] async for f in db.friends.find({"user_id": user["user_id"]}, {"_id": 0})]
    users = await db.users.find({"user_id": {"$in": ids}}, {"_id": 0}).to_list(500)
    inc = await db.friend_requests.find({"to_id": user["user_id"]}, {"_id": 0}).to_list(100)
    out = await db.friend_requests.find({"from_id": user["user_id"]}, {"_id": 0}).to_list(100)
    us = {u["user_id"]: u async for u in db.users.find({"user_id": {"$in": [r["from_id"] for r in inc] + [r["to_id"] for r in out]}}, {"_id": 0})}
    return {"my_code": friend_code(user["user_id"]), "friends": sorted(({**_pub(u), "online": is_online(u["user_id"])} for u in users),
                                                                       key=lambda x: (not x["online"], x["name"])),
            "incoming": [{"rid": r["rid"], **_pub(us[r["from_id"]])} for r in inc if r["from_id"] in us],
            "outgoing": [{"rid": r["rid"], **_pub(us[r["to_id"]])} for r in out if r["to_id"] in us]}


@api.post("/friends/requests/{rid}/{action}")
async def answer_friend_request(rid: str, action: str, user=Depends(get_user)):
    r = await db.friend_requests.find_one({"rid": rid, "to_id": user["user_id"]})
    if not r or action not in ("accept", "decline"):
        raise HTTPException(404, "Pedido não encontrado")
    if action == "accept":
        await _make_friends(user["user_id"], r["from_id"])
    else:
        await db.friend_requests.delete_one({"rid": rid})
    return {"ok": True}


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
    return await _request_friend(user, other)


class FriendIdIn(BaseModel):
    user_id: str


@api.post("/friends/by-id")
async def add_friend_by_id(body: FriendIdIn, user=Depends(get_user)):
    """Add a friend straight from the player card at a table (mutual, like adding by code)."""
    if body.user_id == user["user_id"]:
        raise HTTPException(400, "Você não pode adicionar a si mesmo")
    other = await db.users.find_one({"user_id": body.user_id}, {"_id": 0})
    if not other:
        raise HTTPException(404, "Jogador não encontrado")
    return await _request_friend(user, other)


class InviteIn(BaseModel):
    room_code: str
    friend_id: Optional[str] = None  # None = open invite to everyone in the lobby


_last_invite: dict = {}


@api.post("/invites")
async def send_invite(body: InviteIn, user=Depends(get_user)):
    """Invite a friend, or everyone in the lobby, to your table (max 1 lobby invite per minute, 3 friend invites per minute)."""
    room = await db.rooms.find_one({"code": body.room_code.upper()}, {"_id": 0})
    if not room or seat_of(room, user["user_id"]) is None or room["status"] == "finished":
        raise HTTPException(400, "Você precisa estar sentado na mesa para convidar")
    if all(s for s in room["seats"]):
        raise HTTPException(400, "A mesa está cheia")
    now = time.time()
    k = (user["user_id"], "lobby" if not body.friend_id else "friend")
    recent = [t for t in _last_invite.get(k, []) if now - t < 60]
    if len(recent) >= (1 if not body.friend_id else 3):
        raise HTTPException(429, "Aguarde um minuto para convidar de novo")
    if body.friend_id and not await db.friends.find_one({"user_id": user["user_id"], "friend_id": body.friend_id}):
        raise HTTPException(400, "Só dá para convidar amigos")
    if body.friend_id and not is_online(body.friend_id):
        raise HTTPException(400, "Esse amigo está offline agora")
    _last_invite[k] = recent + [now]
    inv = {"iid": f"inv_{uuid.uuid4().hex[:12]}", "from_id": user["user_id"], "from_name": user.get("name"), "to_id": body.friend_id,
           "room_code": room["code"], "game": room["game"], "stake": room["stake"], "at": now}
    await db.invites.insert_one({**inv})
    return {"ok": True}


@api.get("/invites/feed")
async def invite_feed(user=Depends(get_user)):
    """Invites shown at the top of the screen, only to players who are not seated in a game right now."""
    if await db.rooms.find_one({"seats.user_id": user["user_id"], "status": {"$in": ["waiting", "playing"]}}, {"_id": 1}):
        return {"invites": []}
    since = time.time() - 90
    rows = await db.invites.find({"at": {"$gte": since}, "from_id": {"$ne": user["user_id"]},
                                  "$or": [{"to_id": None}, {"to_id": user["user_id"]}]}, {"_id": 0}).sort("at", -1).to_list(10)
    codes = list({r["room_code"] for r in rows})
    rooms = {r["code"]: r async for r in db.rooms.find({"code": {"$in": codes}}, {"_id": 0, "code": 1, "seats": 1, "status": 1, "variant": 1, "max_players": 1, "cents": 1, "state.sb": 1})}
    out = []
    for r in rows:  # hide invites to tables that filled up or closed
        rm = rooms.get(r["room_code"])
        if not rm or rm["status"] == "finished" or all(rm["seats"]):
            continue
        out.append({**r, "variant": rm.get("variant"), "players": rm.get("max_players"), "cents": bool(rm.get("cents")),
                    "sb": (rm.get("state") or {}).get("sb") if r["game"] == "poker" else None,
                    "free": sum(1 for s in rm["seats"] if not s)})
    return {"invites": out[:5]}


@api.delete("/friends/{friend_id}")
async def remove_friend(friend_id: str, user=Depends(get_user)):
    # Removing a friendship is an explicit user action, narrowly filtered to this pair.
    await db.friends.delete_many({"$or": [{"user_id": user["user_id"], "friend_id": friend_id},
                                          {"user_id": friend_id, "friend_id": user["user_id"]}]})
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
    max_players: int = Field(ge=0, le=1000)  # poker: 0 = open registration (no cap)
    seats_per_table: int = Field(9, ge=2, le=9)
    entry_fee: float = Field(ge=0, le=10_000_000)
    bonus: float = Field(0, ge=0, le=10_000_000)
    prize_split: list[int] = Field(min_length=1, max_length=10)
    starting_stack: int = Field(1500, ge=100, le=1_000_000)
    big_blind: int = Field(20, ge=2, le=100_000)
    hands_per_level: int = Field(8, ge=2, le=50)
    rebuy_enabled: bool = False
    rebuy_fee: float = Field(0, ge=0, le=10_000_000)
    rebuy_stack: int = Field(0, ge=0, le=1_000_000)
    rebuy_levels: int = Field(3, ge=1, le=20)
    max_rebuys: int = Field(3, ge=1, le=20)
    addon_enabled: bool = False
    addon_fee: float = Field(0, ge=0, le=10_000_000)
    addon_stack: int = Field(0, ge=0, le=1_000_000)
    start_at: Optional[datetime] = None  # Hora de início: auto-start when reached
    late_reg_levels: int = Field(0, ge=0, le=10)
    level_minutes: int = Field(0, ge=0, le=120)  # 0 = blinds go up by hands_per_level
    blind_schedule: Optional[list[int]] = Field(None, max_length=30)
    rebuy_condition: Literal["zero", "le_start"] = "zero"
    cents: bool = False  # micro tournament: entry/rebuy/add-on/bonus with centavos (stored in centavos)


def t_lock(tid):
    return room_lock(f"t:{tid}")


async def load_t(tid):
    t = await db.tournaments.find_one({"tid": tid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Torneio não encontrado")
    return t


async def save_t(t):
    await db.tournaments.replace_one({"tid": t["tid"]}, t)


def t_level(t, g):
    if t.get("level_minutes") and t.get("started_ts"):
        return int((time.time() - t["started_ts"]) // (t["level_minutes"] * 60)) + 1
    return g.get("hand_no", 0) // t["hands_per_level"] + 1


def t_bb(t, level):
    sch = t.get("blind_schedule")
    if sch:
        return sch[min(level - 1, len(sch) - 1)]
    return max(2, int(t["big_blind"] * BLIND_MULTS[min(level - 1, len(BLIND_MULTS) - 1)]))


async def t_debit(t, uid, amt, kind, note=""):
    if t.get("cents"):
        return await wallet_move(uid, -amt, kind, note=note)
    return await debit(uid, amt, kind, note=note)


async def t_credit(t, uid, amt, kind, note=""):
    if t.get("cents"):
        return await wallet_move(uid, amt, kind, note=note)
    return await credit(uid, amt, kind, note=note)


async def t_fee(t, gross, what):
    """Split a tournament payment: fee % to the house, the rest to the prize pool."""
    fee = int(gross * t.get("fee_percent", 0) // 100)
    if fee:
        pid = await promoter_user_id()
        if pid:
            await t_credit(t, pid, fee, "tournament_fee", note=f"{t['name']} · {what}")
    t["fees"] = t.get("fees", 0) + fee
    return gross - fee


def rebuy_open(t, level):
    return t["rebuy_enabled"] and level <= t["rebuy_levels"]


ADDON_WINDOW = 60  # seconds the add-on stays on sale


def addon_level(t):
    """The add-on always opens right when late registration ends (fallback: after the rebuy period)."""
    base = t.get("late_reg_levels", 0) or (t["rebuy_levels"] if t["rebuy_enabled"] else 1)
    return base + 1


def addon_open(t, level=None):
    """Open only during the 1-minute window that starts when the tournament reaches the add-on level."""
    return bool(t["addon_enabled"] and t.get("addon_until") and time.time() < t["addon_until"])


def addon_tick(t, level):
    if t["addon_enabled"] and level >= addon_level(t) and not t.get("addon_until"):
        t["addon_until"] = time.time() + ADDON_WINDOW


def poker_tinfo(t, g, level):
    hpl = t["hands_per_level"]
    nxt = t["started_ts"] + level * t["level_minutes"] * 60 if t.get("level_minutes") and t.get("started_ts") else None
    return {"tid": t["tid"], "name": t["name"], "level": level, "sb": g["sb"], "bb": g["bb"],
            "hands_to_next": hpl - (g.get("hand_no", 0) % hpl), "next_level_at": nxt,
            "late_reg_open": t.get("game") == "poker" and level <= t.get("late_reg_levels", 0),
            "rebuy_condition": t.get("rebuy_condition", "zero"), "starting_stack": t["starting_stack"],
            "rebuy_open": rebuy_open(t, level), "addon_open": addon_open(t, level),
            "rebuy_fee": t["rebuy_fee"] / 100 if t.get("cents") else t["rebuy_fee"], "rebuy_stack": t["rebuy_stack"],
            "max_rebuys": t["max_rebuys"], "addon_fee": t["addon_fee"] / 100 if t.get("cents") else t["addon_fee"],
            "addon_stack": t["addon_stack"], "addon_level": addon_level(t), "addon_until": t.get("addon_until"),
            "rebuy_levels": t["rebuy_levels"], "rebuy_wait_until": g.get("rebuy_wait_until")}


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
    nums = {p["user_id"]: p.get("num") for p in t["players"]}
    for r in results:
        r["name"] = names.get(r["user_id"])
        r["num"] = nums.get(r["user_id"])
        if r["prize"] > 0:
            await t_credit(t, r["user_id"], r["prize"], "tournament_prize", note=t["name"])
    t["results"] = sorted(results, key=lambda r: r["place"])
    t["status"] = "finished"
    t["finished_at"] = now_utc()


def t_tables(t):
    return t.get("tables") or ([t["room_code"]] if t.get("room_code") else [])


def _alive(room):
    return [i for i, s in enumerate(room["seats"]) if s and not s.get("out")]


def t_remaining(t):
    return len(t["players"]) - len(t["places"])


def _chips(room):
    g = room.get("state") or {}
    total = sum((s.get("stack") or 0) + s.get("pending_add", 0) for s in room["seats"] if s and not s.get("out"))
    if g.get("phase") == "playing":
        total += sum(p["total"] for p in (g.get("players") or {}).values())
    return total


async def _mtt_counts(t, room):
    """Alive players and chips per open table (this room from memory, the others from the DB)."""
    counts, chips = {}, sum(q.get("stack", 0) for q in t.get("queue", []))
    for c in t_tables(t):
        r = room if c == room["code"] else await db.rooms.find_one({"code": c}, {"_id": 0, "seats": 1, "state": 1, "status": 1})
        if not r or r.get("status") == "finished":
            continue
        counts[c] = len(_alive(r))
        chips += _chips(r)
    return counts, chips


def _seat_out(t, room, i):
    """Lift a player off this table (between hands) into the tournament's seating queue."""
    s = dict(room["seats"][i])
    s.pop("pending_add", None)
    s["from"] = room["code"]
    room["seats"][i] = None
    (room["state"].get("players") or {}).pop(str(i), None)
    t.setdefault("seat_map", {})[s["user_id"]] = None
    t.setdefault("queue", []).append(s)
    return s


def _seat_in(t, room, q):
    free = [i for i, s in enumerate(room["seats"]) if s is None or s.get("out")]
    if not free:
        return False
    free.sort(key=lambda i: room["seats"][i] is not None)  # empty chairs first, then busted players' chairs
    i = free[0]
    (room["state"].get("players") or {}).pop(str(i), None)
    src = q.pop("from", None)
    room["seats"][i] = q
    mark_seen(room["code"], q["user_id"])  # the 8s offline clock starts at seating
    t.setdefault("seat_map", {})[q["user_id"]] = room["code"]
    if src and src != room["code"]:
        t.setdefault("moves", {})[q["user_id"]] = {"from": src, "to": room["code"], "at": time.time()}
    return True


async def _open_table(t, entries):
    spt = t.get("seats_per_table", 9)
    code = new_code()
    bb = t_bb(t, t.get("level", 1))
    g = {"phase": "waiting", "sb": bb // 2, "bb": bb, "dealer": secrets.randbelow(len(entries)) - 1}
    room = {"code": code, "game": "poker", "variant": t["variant"], "host_id": t["created_by"], "stake": bb,
            "status": "playing", "max_players": spt, "state": g, "seats": [None] * spt,
            "version": 0, "created_at": now_utc(), "tournament": t["tid"]}
    t.setdefault("tables", []).append(code)
    for e in entries:
        _seat_in(t, room, e)
    room["tinfo"] = poker_tinfo(t, g, t.get("level", 1)) | {"table_no": len(t["tables"]), "tables": len(t["tables"]), "prize_pool": t.get("prize_pool", 0)}
    if len(entries) >= 2:
        await start_poker_hand(room)
    await db.rooms.insert_one(room)
    return code


async def poker_tournament_break(room):
    async with t_lock(room["tournament"]):
        return await _t_break(room)


async def _t_break(room):
    """Between hands: rebuys/add-ons, eliminations, blinds, table balancing/breaking, finish & pay."""
    t = await load_t(room["tournament"])
    g = room["state"]
    code = room["code"]
    spt = t.get("seats_per_table", 9)
    seats = [s for s in room["seats"] if s]
    for s in seats:
        if s.get("pending_add"):
            s["stack"] += s["pending_add"]
            s["pending_add"] = 0
    level = max(t_level(t, g), t.get("level", 1))
    t["level"] = level
    addon_tick(t, level)
    r_open = rebuy_open(t, level)
    alive = [s for s in seats if s["stack"] > 0]
    waiting = [s for s in seats if s["stack"] == 0 and not s.get("out") and not s.get("left") and r_open
               and s.get("rebuys", 0) < t["max_rebuys"]]
    if len(alive) <= 1 and waiting:
        if not g.get("rebuy_wait_until"):
            g["rebuy_wait_until"] = time.time() + 20
        if time.time() < g["rebuy_wait_until"]:
            room["tinfo"] = (room.get("tinfo") or {}) | poker_tinfo(t, g, level)
            await save_t(t)
            return "wait"
        waiting = []
    g.pop("rebuy_wait_until", None)
    remaining = t_remaining(t)
    contrib = {k: p["total"] for k, p in (g.get("players") or {}).items()}
    idx = {id(s): i for i, s in enumerate(room["seats"]) if s}
    busted = [s for s in seats if s["stack"] == 0 and not s.get("out") and s not in waiting]

    def rank_key(s):  # ascending = worse place first
        if s.get("left"):
            return (2 if s.get("left_stack", 0) > 0 else 0, s.get("left_at", 0))
        return (1, contrib.get(str(idx[id(s)]), 0))
    busted.sort(key=rank_key)
    for s in busted:
        s["out"] = True
        t["places"][s["user_id"]] = remaining
        remaining -= 1
    g["bb"] = t_bb(t, level)
    g["sb"] = g["bb"] // 2
    room["stake"] = g["bb"]

    if remaining <= 1:
        champ = [p["user_id"] for p in t["players"] if p["user_id"] not in t["places"]]
        if champ:
            t["places"][champ[0]] = 1
        room["status"] = "finished"
        g["phase"] = "finished"
        await pay_tournament(t, [(p, [[uid]]) for uid, p in sorted(t["places"].items(), key=lambda kv: kv[1])])
        others = [c for c in t_tables(t) if c != code]
        if others:
            await db.rooms.update_many({"code": {"$in": others}}, {"$set": {"status": "finished"}})
        t["seat_map"] = {}
        room["tinfo"] = (room.get("tinfo") or {}) | poker_tinfo(t, g, level) | {"finished": True, "tables": 0, "remaining": 1}
        await save_t(t)
        return "finished"

    counts, chips = await _mtt_counts(t, room)
    tables = [c for c in t_tables(t) if c in counts]
    t["tables"] = tables
    q = t.setdefault("queue", [])
    needed = max(1, -(-remaining // spt))
    mine = counts.get(code, 0)
    notices = []
    # 1) table breaking: too many tables for the players left -> the shortest table closes
    if len(tables) > needed:
        breaker = min(tables, key=lambda c: (counts[c], -tables.index(c)))
        if breaker == code:
            for i in _alive(room):
                _seat_out(t, room, i)
            room["status"] = "finished"
            g["phase"] = "finished"
            t["tables"] = [c for c in tables if c != code]
            room["tinfo"] = (room.get("tinfo") or {}) | {"closed": True, "tables": len(t["tables"])}
            room["notice"] = {"text": "Mesa encerrada: jogadores redistribuídos", "at": time.time()}
            await save_t(t)
            return "closed"
    # 2) balancing: a table with more than its fair share sends the players about to post the big blind
    n_tables = len(tables)
    target = -(-remaining // n_tables)
    deficit = sum(max(0, target - c) for c in counts.values()) - len(q)
    if mine > target and mine - min(counts.values()) > 1 and deficit > 0:
        idxs = [i for i in _alive(room) if room["seats"][i]["stack"] > 0]
        order = poker._order_from(idxs, g.get("dealer", -1))
        order = order[2:] + order[:2]
        for i in order[:min(mine - target, deficit)]:
            s = _seat_out(t, room, i)
            notices.append(f"{s['name'].split(' ')[0]} trocou de mesa")
            mine -= 1
    # 3) fill open seats from the queue (moved, broken-table and late-registered players)
    while q and mine < target and _seat_in(t, room, q[0]):
        arrived = q.pop(0)
        notices.append(f"{arrived['name'].split(' ')[0]} chegou à mesa")
        mine += 1
    # 4) more players than seats (late registration): open a new table
    if len(q) >= 2 and remaining > sum(spt for _ in tables):
        batch, t["queue"] = q[:spt], q[spt:]
        await _open_table(t, batch)
    if notices:
        room["notice"] = {"text": " · ".join(notices), "at": time.time()}
    room["tinfo"] = poker_tinfo(t, g, level) | {
        "tables": len(t["tables"]), "table_no": t["tables"].index(code) + 1 if code in t["tables"] else 1,
        "remaining": remaining, "avg_stack": chips // max(1, remaining), "final_table": len(t["tables"]) == 1,
        "seats_per_table": spt, "prize_pool": t.get("prize_pool", 0)}
    await save_t(t)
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


def _pair_round(units):
    """Pairs the units of a knockout round. With an odd count the last one is the 'solo': not eliminated,
    it waits for the next round (where it faces a winner)."""
    matches = [{"units": [units[k], units[k + 1]], "room": None, "winner": None} for k in range(0, len(units) - 1, 2)]
    if len(units) % 2:
        matches.append({"units": [units[-1], None], "room": None, "winner": None, "solo": True})
    return matches


async def advance_bracket(t):
    while True:
        last = t["bracket"][-1]
        if any(m["winner"] is None for m in last):
            return
        winners = [m["units"][m["winner"]] for m in last]
        if len(winners) == 1:
            groups = [(1, winners)]
            for rnd in reversed(t["bracket"]):
                advanced = len(rnd)  # every match (and the solo) sends one unit forward
                losers = [m["units"][1 - m["winner"]] for m in rnd if m["units"][1] is not None]
                groups.append((advanced + 1, losers))
            await pay_tournament(t, groups)
            return
        t["bracket"].append(_pair_round(winners))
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
                                 "max_rebuys", "addon_enabled", "addon_fee", "addon_stack", "addon_until", "results", "room_code",
                                 "late_reg_levels", "level_minutes", "blind_schedule", "rebuy_condition", "fee_percent", "fees")}
    out["cents"] = bool(t.get("cents"))
    if t.get("cents"):  # centavos -> chips for display
        for k in ("entry_fee", "bonus", "prize_pool", "rebuy_fee", "addon_fee", "fees"):
            out[k] = (out.get(k) or 0) / 100
        if out.get("results"):
            out["results"] = [dict(x, prize=x["prize"] / 100) for x in out["results"]]
    # Mongo returns naive UTC datetimes: tag them as UTC so clients don't parse them as device-local time
    utc_iso = lambda d: (d if d.tzinfo else d.replace(tzinfo=timezone.utc)).isoformat()
    out["created_at"] = utc_iso(t["created_at"])
    out["start_at"] = utc_iso(t["start_at"]) if t.get("start_at") else None
    out["paused"] = bool(t.get("paused"))
    out["players"] = t["players"]
    out["registered"] = any(p["user_id"] == user_id for p in t["players"])
    out["places"] = t.get("places", {})
    my_room = None
    if t.get("bracket"):
        out["bracket"] = [[{"units": [[names.get(u) for u in unit] if unit else None for unit in m["units"]],
                            "winner": m["winner"], "room": m["room"], "solo": bool(m.get("solo")),
                            "mine": any(unit and user_id in unit for unit in m["units"])} for m in rnd]
                          for rnd in t["bracket"]]
        for rnd in t["bracket"]:
            for m in rnd:
                if m["winner"] is None and m["room"] and any(u and user_id in u for u in m["units"]):
                    my_room = m["room"]
    elif t.get("seat_map") is not None and t.get("tables") is not None:
        my_room = t["seat_map"].get(user_id)
    elif t.get("room_code") and out["registered"]:
        my_room = t["room_code"]
    out["my_room"] = my_room if t["status"] == "running" else None
    out["seats_per_table"] = t.get("seats_per_table", 6 if t["game"] == "poker" else None)
    out["tables"] = t_tables(t) if t["status"] == "running" else []
    out["level"] = t.get("level", 1)
    out["waiting_seat"] = t["status"] == "running" and user_id in (t.get("seat_map") or {}) and my_room is None \
        and user_id not in out["places"]
    mv = (t.get("moves") or {}).get(user_id)
    out["my_move"] = mv if mv and time.time() - mv["at"] < 60 else None
    return out


async def t_live(t, out):
    """Multi-table live view: per-table status, players left, average stack, current blinds."""
    tables, chips = [], sum(q.get("stack", 0) for q in t.get("queue", []))
    for i, c in enumerate(t_tables(t) if t["status"] == "running" else []):
        r = await db.rooms.find_one({"code": c}, {"_id": 0, "seats": 1, "state": 1, "status": 1})
        if not r or r["status"] == "finished":
            continue
        alive = [r["seats"][k] for k in _alive(r)]
        chips += _chips(r)
        st = r.get("state") or {}
        tables.append({"code": c, "no": i + 1, "players": len(alive), "seats": len(r["seats"]),
                       "phase": st.get("phase"), "hand_no": st.get("hand_no", 0),
                       "chip_leader": max(alive, key=lambda s: s.get("stack") or 0)["name"] if alive else None,
                       "names": [s["name"] for s in alive]})
    rem = t_remaining(t) if t["status"] == "running" else (1 if t["status"] == "finished" else len(t["players"]))
    bb = t_bb(t, t.get("level", 1)) if t["game"] == "poker" else None
    out["live"] = {"tables": tables, "active_tables": len(tables), "remaining": rem,
                   "avg_stack": chips // rem if rem and t["status"] == "running" else (None if t["status"] == "finished" else t.get("starting_stack")),
                   "level": t.get("level", 1), "sb": bb // 2 if bb else None, "bb": bb,
                   "queue": len(t.get("queue", [])), "final_table": len(tables) == 1 and t["status"] == "running"}
    return out


@api.post("/tournaments")
async def create_tournament(body: TournamentIn, request: Request, promoter=Depends(get_promoter)):
    await gov.need("tournaments")(request, promoter)
    gov.feature("tournaments")
    lim = gov.SETTINGS["limits"]
    if body.rebuy_enabled and body.max_rebuys > lim["max_rebuys"]:
        raise HTTPException(400, f"Máximo de recompras permitido: {lim['max_rebuys']}")
    if body.addon_enabled and lim["max_addons"] < 1:
        raise HTTPException(400, "Add-ons estão bloqueados pelos limites da plataforma")
    if body.variant not in VARIANTS[body.game]:
        raise HTTPException(400, "Variante inválida")
    if sum(body.prize_split) != 100 or any(p <= 0 for p in body.prize_split):
        raise HTTPException(400, "A divisão do prêmio deve somar 100%")
    if body.game == "poker":
        if body.max_players == 1:
            raise HTTPException(400, "Limite de inscritos: 0 (aberto) ou pelo menos 2")
        if body.big_blind * 10 > body.starting_stack:
            raise HTTPException(400, "Fichas iniciais devem ser pelo menos 10x o big blind")
        if body.rebuy_enabled and body.rebuy_stack <= 0:
            raise HTTPException(400, "Defina as fichas da recompra")
        if body.addon_enabled and body.addon_stack <= 0:
            raise HTTPException(400, "Defina as fichas do add-on")
    else:
        # truco: 0 = no registration cap
        if body.max_players and (body.max_players % body.team_size or body.max_players < 2 * body.team_size):
            raise HTTPException(400, "Número de jogadores inválido para o formato")
    if body.blind_schedule and (any(b < 2 for b in body.blind_schedule) or body.blind_schedule != sorted(body.blind_schedule)):
        raise HTTPException(400, "A estrutura de blinds deve ser crescente (big blind ≥ 2)")
    t = body.model_dump()
    if body.blind_schedule:
        t["big_blind"] = body.blind_schedule[0]
    if body.start_at and body.start_at.tzinfo is None:
        t["start_at"] = body.start_at.replace(tzinfo=timezone.utc)
    t["fee_percent"] = gov.SETTINGS["tournament_fee_percent"]
    money = ("entry_fee", "bonus", "rebuy_fee", "addon_fee")
    if body.cents:
        for k in money:
            t[k] = int(round(getattr(body, k) * 100))
    else:
        for k in money:
            if getattr(body, k) != int(getattr(body, k)):
                raise HTTPException(400, "Valores com centavos só em torneios micro (ative 'centavos')")
            t[k] = int(getattr(body, k))
    body.bonus = t["bonus"]
    t.update({"tid": f"t_{uuid.uuid4().hex[:10]}", "status": "registering", "players": [], "prize_pool": body.bonus,
              "places": {}, "results": None, "bracket": None, "room_code": None,
              "created_by": promoter["user_id"], "created_at": now_utc()})
    if body.game == "poker":
        t["team_size"] = 1
    await db.tournaments.insert_one(t)
    return t_public(t, promoter["user_id"])


@api.get("/tournaments")
async def list_tournaments(user=Depends(get_user)):
    # finished tournaments leave the list ~10 min after the end (history stays in the database)
    cutoff = now_utc() - timedelta(minutes=10)
    ts = await db.tournaments.find({"hidden": {"$ne": True}, "$or": [
        {"status": {"$nin": ["cancelled", "finished"]}}, {"status": "finished", "finished_at": {"$gte": cutoff}}]},
        {"_id": 0}).sort("created_at", -1).to_list(50)
    return [t_public(t, user["user_id"]) for t in ts]


@api.get("/tournaments/{tid}")
async def get_tournament(tid: str, user=Depends(get_user)):
    t = await load_t(tid)
    return await t_live(t, t_public(t, user["user_id"]))


@api.post("/tournaments/{tid}/register")
async def register_tournament(tid: str, user=Depends(get_user)):
    need_cpf(user)
    gov.feature("tournaments")
    gov.check_player(user)
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] == "running" and t["game"] == "poker" and t_tables(t):
            return await late_register(t, user)
        if t["status"] != "registering":
            raise HTTPException(400, "Inscrições encerradas")
        if any(p["user_id"] == user["user_id"] for p in t["players"]):
            raise HTTPException(400, "Você já está inscrito")
        if t["max_players"] and len(t["players"]) >= t["max_players"]:
            raise HTTPException(400, "Torneio lotado")
        if t["entry_fee"] and not await t_debit(t, user["user_id"], t["entry_fee"], "tournament_entry", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para a inscrição")
        t["players"].append({"user_id": user["user_id"], "name": user.get("name") or user["email"].split("@")[0],
                             "picture": user.get("picture"), "num": user.get("player_number")})
        t["prize_pool"] += t["entry_fee"]
        await save_t(t)
    return t_public(t, user["user_id"])


async def late_register(t, user):
    """Late entry: the player waits in the seating queue; the next table break seats them (or opens a new table)."""
    if not t.get("level", 1) <= t.get("late_reg_levels", 0):
        raise HTTPException(400, "Inscrição tardia encerrada")
    if any(p["user_id"] == user["user_id"] for p in t["players"]):
        raise HTTPException(400, "Você já está inscrito")
    if t["max_players"] and len(t["players"]) >= t["max_players"]:
        raise HTTPException(400, "Torneio lotado")
    if t["entry_fee"] and not await t_debit(t, user["user_id"], t["entry_fee"], "tournament_entry", note=f"{t['name']} (tardia)"):
        raise HTTPException(400, "Saldo insuficiente para a inscrição")
    player = {"user_id": user["user_id"], "name": user.get("name") or user["email"].split("@")[0], "picture": user.get("picture"),
              "num": user.get("player_number")}
    t["players"].append(player)
    t["prize_pool"] += await t_fee(t, t["entry_fee"], "inscrição tardia")
    t.setdefault("queue", []).append(player | {"stack": t["starting_stack"], "rebuys": 0})
    t.setdefault("seat_map", {})[user["user_id"]] = None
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
        await t_credit(t, user["user_id"], t["entry_fee"], "tournament_refund", note=t["name"])
        await save_t(t)
    return t_public(t, user["user_id"])


@api.post("/tournaments/{tid}/cancel")
async def cancel_tournament(tid: str, request: Request, promoter=Depends(get_promoter)):
    await gov.need("tournaments")(request, promoter)
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering":
            raise HTTPException(400, "Só é possível cancelar antes do início")
        for p in t["players"]:
            await t_credit(t, p["user_id"], t["entry_fee"], "tournament_refund", note=t["name"])
        t["status"] = "cancelled"
        await save_t(t)
    return {"ok": True}


@api.post("/tournaments/{tid}/start")
async def start_tournament(tid: str, request: Request, promoter=Depends(get_promoter)):
    await gov.need("tournaments")(request, promoter)
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] != "registering":
            raise HTTPException(400, "Torneio já iniciado")
        await _start_t(t)
    return t_public(t, promoter["user_id"])


async def _start_t(t):
    if True:
        players = list(t["players"])
        secrets.SystemRandom().shuffle(players)
        if t["game"] == "poker":
            if len(players) < 2:
                raise HTTPException(400, "São necessários pelo menos 2 inscritos")
            t["started_ts"] = time.time()
            t.update({"level": 1, "tables": [], "queue": [], "seat_map": {}, "moves": {}})
            spt = t.get("seats_per_table", 9)
            k = -(-len(players) // spt)  # 1-9 -> 1 table, 10-18 -> 2, ...
            for gi in range(k):
                await _open_table(t, [{"user_id": p["user_id"], "name": p["name"], "picture": p.get("picture"),
                                       "stack": t["starting_stack"], "rebuys": 0} for p in players[gi::k]])
            t["room_code"] = t["tables"][0]
        else:
            ts = t["team_size"]
            if len(players) < 2 * ts or len(players) % ts:
                raise HTTPException(400, "Inscritos insuficientes" if len(players) < 2 * ts else
                                    "Para duplas o número de inscritos deve ser par")
            units = [[p["user_id"] for p in players[i:i + ts]] for i in range(0, len(players), ts)]
            t["bracket"] = [_pair_round(units)]
            for i in range(len(t["bracket"][0])):
                await create_truco_match(t, 0, i)
            await advance_bracket(t)
        entries = t["entry_fee"] * len(players)
        t["prize_pool"] -= entries - await t_fee(t, entries, "inscrições")
        if t["status"] == "registering":
            t["status"] = "running"
        t["started_at"] = now_utc()
        t["started_ts"] = t.get("started_ts") or time.time()
        await save_t(t)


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
    gov.feature("rebuys")
    code = code.upper()
    async with room_lock(code):
        room, seat, s, t = await _tourney_seat(code, user)
        if not rebuy_open(t, room["tinfo"]["level"]):
            raise HTTPException(400, "Período de recompra encerrado")
        limit = t["starting_stack"] if t.get("rebuy_condition") == "le_start" else 0
        if s["stack"] + s.get("pending_add", 0) > limit:
            raise HTTPException(400, "Recompra só quando suas fichas acabarem" if not limit else
                                f"Recompra só com {limit} fichas ou menos")
        p = (room["state"].get("players") or {}).get(str(seat))
        if room["state"].get("phase") == "playing" and p and not p["folded"]:
            raise HTTPException(400, "Aguarde o fim da mão para recomprar")
        if s.get("rebuys", 0) >= t["max_rebuys"]:
            raise HTTPException(400, "Limite de recompras atingido")
        if t["rebuy_fee"] and not await t_debit(t, user["user_id"], t["rebuy_fee"], "tournament_rebuy", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para a recompra")
        async with t_lock(t["tid"]):
            net = await t_fee(t, t["rebuy_fee"], "recompra")
            await db.tournaments.update_one({"tid": t["tid"]}, {"$inc": {"prize_pool": net, "fees": t["rebuy_fee"] - net}})
        s["rebuys"] = s.get("rebuys", 0) + 1
        _add_chips(room, seat, s, t["rebuy_stack"])
        await save_room(room)
    return room_view(room, user["user_id"])


@api.post("/rooms/{code}/addon")
async def tourney_addon(code: str, user=Depends(get_user)):
    gov.feature("rebuys")
    code = code.upper()
    async with room_lock(code):
        room, seat, s, t = await _tourney_seat(code, user)
        if not addon_open(t, room["tinfo"]["level"]):
            raise HTTPException(400, "Add-on indisponível neste nível")
        if s.get("addon_used"):
            raise HTTPException(400, "Você já fez o add-on")
        if t["addon_fee"] and not await t_debit(t, user["user_id"], t["addon_fee"], "tournament_addon", note=t["name"]):
            raise HTTPException(400, "Saldo insuficiente para o add-on")
        async with t_lock(t["tid"]):
            net = await t_fee(t, t["addon_fee"], "add-on")
            await db.tournaments.update_one({"tid": t["tid"]}, {"$inc": {"prize_pool": net, "fees": t["addon_fee"] - net}})
        s["addon_used"] = True
        _add_chips(room, seat, s, t["addon_stack"])
        await save_room(room)
    return room_view(room, user["user_id"])


# ---------------------------------------------------------------- governance hooks
async def gov_pause_room(code, paused):
    async with room_lock(code):
        room = await load_room(code)
        room["paused"] = paused
        st = room.get("state") or {}
        if not paused and st.get("deadline"):
            st["deadline"] = time.time() + 30  # fresh turn clock after a pause
        await save_room(room)


async def gov_cancel_room(code):
    """Cancel a cash table / truco match and give every seated player their chips back."""
    async with room_lock(code):
        room = await load_room(code)
        if room.get("tournament"):
            raise HTTPException(400, "Mesa de torneio: cancele o torneio")
        if room["status"] == "finished":
            raise HTTPException(400, "Mesa já encerrada")
        refunds = []
        for s in room["seats"]:
            if not s:
                continue
            amt = (s.get("stack") or 0) + ((room.get("state") or {}).get("players", {}).get(str(room["seats"].index(s)), {}).get("total", 0)
                                          if room["game"] == "poker" and (room.get("state") or {}).get("phase") == "playing" else 0)
            if room["game"] == "truco":
                amt = room["stake"] if room["status"] == "playing" else 0
            if amt:
                await room_credit(room, s["user_id"], amt, "admin_refund", note="Mesa cancelada pela administração")
            refunds.append({"user_id": s["user_id"], "amount": amt})
        room["status"] = "finished"
        if room["game"] == "poker" and room.get("state"):
            room["state"]["phase"] = "waiting"
            room["state"]["players"] = {}
        await save_room(room)
        return refunds


async def gov_kick(code, user_id):
    target = await db.users.find_one({"user_id": user_id}, {"_id": 0})
    if not target:
        raise HTTPException(404, "Jogador não encontrado")
    room = await load_room(code)
    if seat_of(room, user_id) is None:
        raise HTTPException(400, "Jogador não está nesta mesa")
    await leave_room(code, target)


async def gov_cancel_tournament(tid):
    async with t_lock(tid):
        t = await load_t(tid)
        if t["status"] in ("finished", "cancelled"):
            raise HTTPException(400, "Torneio já encerrado")
        refunds = []
        for p in t["players"]:
            if t["entry_fee"]:
                await t_credit(t, p["user_id"], t["entry_fee"], "tournament_refund", note=f"{t['name']} cancelado")
            refunds.append({"user_id": p["user_id"], "amount": t["entry_fee"]})
        t["status"] = "cancelled"
        await save_t(t)
        codes = t_tables(t) if t["game"] == "poker" else [m["room"] for rnd in (t.get("bracket") or []) for m in rnd if m.get("room")]
        await db.rooms.update_many({"code": {"$in": codes}}, {"$set": {"status": "finished"}})
        return refunds


gov.init(db=db, get_user=get_user, owner_emails=PROMOTER_EMAILS, credit=credit, debit=debit,
         adjust=lambda t, amount, kind, note, actor: do_adjust(t, amount, kind, note, actor),
         pause_room=gov_pause_room, cancel_room=gov_cancel_room, kick=gov_kick, cancel_tournament=gov_cancel_tournament)
slot.init(db=db, credit=credit, debit=debit, need_cpf=need_cpf)


# ---------------------------------------------------------------- background dealer
async def sweeper():
    """Keeps tables moving (timeouts, next hands, tournament levels) even when nobody has the room open."""
    while True:
        await asyncio.sleep(3)
        try:
            due = [x["tid"] async for x in db.tournaments.find({"status": "registering", "start_at": {"$lte": now_utc()}}, {"tid": 1})]
            for tid in due:
                async with t_lock(tid):
                    t = await load_t(tid)
                    if t["status"] == "registering" and not t.get("paused"):
                        try:
                            await _start_t(t)
                        except HTTPException as e:  # not enough players yet: keep registrations open
                            t["start_note"] = e.detail
                            t["start_at"] = now_utc() + timedelta(minutes=5)
                            await save_t(t)
            codes = [r["code"] async for r in db.rooms.find({"status": "playing"}, {"_id": 0, "code": 1})]
            for c in codes:
                async with room_lock(c):
                    room = await load_room(c)
                    if await tick_room(room):
                        await save_room(room)
            await poker_disconnects()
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
app.include_router(gov.router, prefix="/api")
app.include_router(slot.router, prefix="/api")
# ---------------------------------------------------------------- anti-fraud: only our own app may call the API
ALLOWED_ORIGINS = {o.strip().rstrip("/") for o in os.environ.get("ALLOWED_ORIGINS", "").split(",") if o.strip()}
IP_HITS: dict = {}
IP_LIMIT = int(os.environ.get("IP_RATE_LIMIT", "900"))  # requests per minute per IP (a busy table polls ~60/min)


def _origin_ok(request: Request) -> bool:
    """Browsers always send Origin on cross-site calls: accept our domains and same-host (web build / preview).
    The installed Android/iOS app sends no Origin; it still needs a valid session token on every call."""
    origin = request.headers.get("origin", "").rstrip("/")
    if not origin:
        return True
    host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
    return origin in ALLOWED_ORIGINS or origin == "https://" + host.split(",")[0].strip()


BLOCK_LOGGED: dict = {}  # (ip, origin) -> last log time: one audit entry per minute, so the log can't be flooded


@app.middleware("http")
async def guard(request: Request, call_next):
    if request.url.path.startswith("/api"):
        ip = gov.client_ip(request)
        now_t = time.time()
        w = IP_HITS.setdefault(ip, [now_t, 0])
        if now_t - w[0] > 60:
            w[0], w[1] = now_t, 0
        w[1] += 1
        if len(IP_HITS) > 50000:  # keep memory bounded: drop only idle windows
            for k in [k for k, v in IP_HITS.items() if now_t - v[0] > 60]:
                IP_HITS.pop(k, None)
        if w[1] > IP_LIMIT:
            if w[1] == IP_LIMIT + 1:
                with suppress(Exception):
                    await gov.security_log("ip_rate_limit", request, None, {"path": request.url.path})
            return Response('{"detail":"Muitas requisições. Aguarde um minuto."}', status_code=429, media_type="application/json")
        if not _origin_ok(request):
            origin = request.headers.get("origin", "")[:120]
            if now_t - BLOCK_LOGGED.get((ip, origin), 0) > 60:
                BLOCK_LOGGED[(ip, origin)] = now_t
                if len(BLOCK_LOGGED) > 20000:
                    BLOCK_LOGGED.clear()
                with suppress(Exception):
                    await gov.security_log("blocked_origin", request, None, {"origin": origin, "path": request.url.path})
            return Response('{"detail":"Origem não autorizada"}', status_code=403, media_type="application/json")
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000")
    return resp


app.add_middleware(CORSMiddleware, allow_credentials=False, allow_origins=sorted(ALLOWED_ORIGINS),
                   allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], allow_headers=["*"])
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')


@app.on_event("startup")
async def start_index_build():
    app.state.index_task = asyncio.create_task(ensure_indexes())
    await gov.load_settings()
    app.state.sweeper = asyncio.create_task(sweeper())
    await backfill_player_numbers()
    for gid in slot.GAMES:
        asyncio.create_task(asyncio.to_thread(slot.base_rtp, float(slot.cfg()["respin_chance"]), gid))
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
    if path.startswith("assets/node_modules/") and not target.is_file():
        # deploys strip folders named node_modules: fonts/images are also kept under assets/vendor_nm
        target = (WEB_DIST / ("assets/vendor_nm/" + path[len("assets/node_modules/"):])).resolve()
    if path and target.is_file() and WEB_DIST in target.parents:
        return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"} if path.startswith("assets/") else None)
    if path.startswith("assets/"):
        raise HTTPException(404, "Not Found")  # never answer a missing font/image with the HTML page
    return FileResponse(WEB_DIST / "index.html", headers={"Cache-Control": "no-cache"})

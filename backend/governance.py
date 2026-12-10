"""Platform governance: settings (gain %/rake, fees, split), limits, feature switches, roles, agents (promoters),
moderation and an append-only audit log. Server wires its helpers in through `init()`."""
import hmac
import os
import hashlib
import secrets
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import pyotp
import secure
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

router = APIRouter()
CTX: dict = {}

DEFAULTS = {
    "rake_percent": 1, "rake_cap": 0, "no_flop_no_drop": False, "truco_fee_percent": 1,
    "tournament_fee_percent": 0,
    "split_owner": 80, "split_agents": 15, "split_promo": 5,
    "limits": {"max_stake": 100_000, "max_buy_in": 1_000_000, "max_rebuys": 10, "max_addons": 1,
               "max_tables_per_player": 6, "max_daily_transfer": 1_000_000, "max_balance": 10_000_000},
    "features": {"cash_poker": True, "truco": True, "tournaments": True, "rebuys": True, "slot": True, "maintenance": False},
    "apk_url": "",
    # Tigre da Sorte slot: target return %, bet range, per-spin payout cap, daily win cap per player (0 = unlimited)
    "slot": {"rtp": 95, "min_bet": 1, "max_bet": 100, "max_win": 5000, "daily_win_cap": 500, "respin_chance": 3, "win_freq": 100, "prize_size": 100},
    # manual chip adjustments >= this need the two-step confirmation + Master PIN
    "high_value_threshold": 1000,
}
SETTINGS: dict = {**DEFAULTS, "limits": dict(DEFAULTS["limits"]), "features": dict(DEFAULTS["features"]), "slot": dict(DEFAULTS["slot"])}
FEATURE_NAMES = {"cash_poker": "Mesas de poker cash", "truco": "Truco", "tournaments": "Torneios",
                 "rebuys": "Recompras e add-ons", "slot": "Slots (Tigre, Dragão e Carnaval)"}
BUYIN_KINDS = ["poker_buyin", "truco_stake", "tournament_entry", "tournament_rebuy", "tournament_addon"]


def now():
    return datetime.now(timezone.utc)


def init(**kw):
    CTX.update(kw)


async def load_settings():
    doc = await CTX["db"].settings.find_one({"_id": "platform"}) or {}
    for k, v in doc.items():
        if k == "_id":
            continue
        if isinstance(v, dict):
            SETTINGS[k] = {**DEFAULTS.get(k, {}), **v}
        else:
            SETTINGS[k] = v


def role_of(user) -> str:
    if user["email"].lower() in CTX["owner_emails"]:
        return "owner"
    if user.get("staff_role") in ("moderator", "agent") and user.get("staff_active", True):
        return user["staff_role"]
    return "player"


PERMS = {
    "owner": {"settings", "monitor", "audit", "moderate", "ban", "balances", "agents", "tables", "tournaments"},
    "moderator": {"monitor", "audit", "moderate", "tables"},
    "agent": {"agent"},
    "player": set(),
}


async def _user(request: Request):
    return await CTX["get_user"](request)


# ---------------------------------------------------------------- security: PIN, TOTP, elevation, brute force
FAILS: dict = {}  # key -> [count, locked_until]
HITS: dict = {}   # user_id -> [window_start, count]
ELEVATION_MIN = 15


TRUSTED_HOPS = int(os.environ.get("TRUSTED_PROXY_HOPS", "2"))  # CDN + ingress append their own entries on the right


def client_ip(request: Request):
    """Real client IP: the entry just left of our trusted proxies. Entries further left are set by the client
    and can be forged, so they are never used for limits or logs."""
    parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",") if p.strip()]
    if len(parts) > TRUSTED_HOPS:
        return parts[-(TRUSTED_HOPS + 1)]
    return parts[0] if parts else (request.client.host if request.client else "?")


async def security_log(action, request: Request, user=None, details=None):
    await CTX["db"].audit.insert_one({"at": now(), "actor_id": user["user_id"] if user else None,
                                      "actor": (user.get("name") or user["email"]) if user else "anônimo",
                                      "role": role_of(user) if user else "-", "action": f"security.{action}", "target": None,
                                      "details": {"ip": client_ip(request), "xff": request.headers.get("x-forwarded-for", "")[:200], "user_agent": request.headers.get("user-agent", "")[:160], **(details or {})}})


def check_lock(*keys):
    for k in keys:
        f = FAILS.get(k)
        if f and f[1] > time.time():
            mins = int((f[1] - time.time()) // 60) + 1
            raise HTTPException(429, f"Muitas tentativas. Bloqueado por {mins} min.")


async def register_fail(request, user, what, *keys):
    locked = False
    for k in keys:
        f = FAILS.setdefault(k, [0, 0])
        if f[1] and f[1] <= time.time():
            f[0], f[1] = 0, 0
        f[0] += 1
        if f[0] >= 5:
            f[1] = time.time() + 15 * 60
            locked = True
    await security_log(f"{what}_failed", request, user, {"bloqueado": locked})
    if locked:
        await security_log("lockout", request, user, {"motivo": what})


def clear_fails(*keys):
    for k in keys:
        FAILS.pop(k, None)


def rate_limit(user):
    w = HITS.setdefault(user["user_id"], [time.time(), 0])
    if time.time() - w[0] > 60:
        w[0], w[1] = time.time(), 0
    w[1] += 1
    if w[1] > 240:
        raise HTTPException(429, "Muitas requisições. Aguarde um minuto.")


async def verify_pin(request, user, pin):
    keys = (f"ip:{client_ip(request)}", f"user:{user['user_id']}")
    check_lock(*keys)
    h = user.get("pin_hash")
    if not h:
        raise HTTPException(428, "Crie seu PIN mestre primeiro")
    if not pin or not bcrypt.checkpw(pin.encode(), h.encode()):
        await register_fail(request, user, "pin", *keys)
        raise HTTPException(403, "PIN incorreto")
    clear_fails(*keys)


def _totp_of(user):
    """Authenticator secrets are stored encrypted ("enc:..."); older plaintext ones still work."""
    v = user["totp_secret"]
    return secure.decrypt(v[4:]) if v.startswith("enc:") else v


async def elevated(request, user):
    tok = request.headers.get("x-admin-elevation", "")
    if not tok:
        return False
    row = await CTX["db"].admin_elevations.find_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(),
                                                     "user_id": user["user_id"], "exp": {"$gt": now()}})
    return bool(row)


def need(perm, critical=False):
    """Role check + (for owner/moderator) a PIN-verified 15-min elevation; critical actions re-check the PIN."""
    async def dep(request: Request, user=Depends(_user)):
        role = role_of(user)
        if perm not in PERMS[role]:
            await security_log("forbidden", request, user, {"perm": perm, "path": request.url.path})
            raise HTTPException(403, "Sem permissão para esta ação")
        rate_limit(user)
        if role in ("owner", "moderator"):
            if not await elevated(request, user):
                raise HTTPException(423, "Console bloqueado: confirme seu PIN mestre")
            if critical:
                await verify_pin(request, user, request.headers.get("x-admin-pin", ""))
        return user
    return dep


async def require_critical(request, user):
    """For staff endpoints living in server.py (promoter chip adjust, tournament creation)."""
    await need("balances", critical=True)(request, user)


async def step_up(request, user, amount, target):
    """High-value manual adjustment: step 2 must confirm the exact amount (X-Admin-Confirm) with the Master PIN."""
    thr = SETTINGS.get("high_value_threshold") or 0
    if role_of(user) not in ("owner", "moderator") or not thr or amount < thr:
        return
    if request.headers.get("x-admin-confirm", "") != str(amount):
        raise HTTPException(428, f"Confirmação dupla necessária para movimentações a partir de {thr} fichas")
    await verify_pin(request, user, request.headers.get("x-admin-pin", ""))
    await security_log("step_up", request, user, {"alvo": target.get("player_number"), "delta": amount})


class PinSetupIn(BaseModel):
    pin: str = Field(pattern=r"^\d{6}$")
    current_pin: Optional[str] = None


@router.get("/admin/security/status")
async def security_status(request: Request, user=Depends(_user)):
    if role_of(user) not in ("owner", "moderator"):
        raise HTTPException(403, "Sem permissão")
    return {"pin_set": bool(user.get("pin_hash")), "totp_enabled": bool(user.get("totp_secret")),
            "elevated": await elevated(request, user), "role": role_of(user)}


@router.post("/admin/pin")
async def set_pin(body: PinSetupIn, request: Request, user=Depends(_user)):
    if role_of(user) not in ("owner", "moderator"):
        raise HTTPException(403, "Sem permissão")
    if user.get("pin_hash"):
        await verify_pin(request, user, body.current_pin or "")
    h = bcrypt.hashpw(body.pin.encode(), bcrypt.gensalt(12)).decode()
    await CTX["db"].users.update_one({"user_id": user["user_id"]}, {"$set": {"pin_hash": h}})
    await security_log("pin_set", request, user)
    return {"ok": True}


class PinResetIn(BaseModel):
    reset_code: str = Field(min_length=8, max_length=128)
    pin: str = Field(pattern=r"^\d{6}$")


@router.post("/admin/pin/reset")
async def reset_pin(body: PinResetIn, request: Request, user=Depends(_user)):
    """Forgot the Master PIN: the owner proves control of the deployment with the recovery code kept as the
    ADMIN_PIN_RESET_CODE secret (never stored in code/DB). Brute-force protected; the PIN is stored only as a bcrypt hash."""
    if role_of(user) != "owner":
        raise HTTPException(403, "Só o dono pode redefinir o PIN")
    keys = (f"ip:{client_ip(request)}", f"user:{user['user_id']}", "pin_reset")
    check_lock(*keys)
    secret = os.environ.get("ADMIN_PIN_RESET_CODE", "")
    if not secret:
        raise HTTPException(503, "Código de recuperação não configurado")
    if not hmac.compare_digest(body.reset_code.strip().encode(), secret.encode()):
        await register_fail(request, user, "pin_reset", *keys)
        raise HTTPException(403, "Código de recuperação incorreto")
    clear_fails(*keys)
    h = bcrypt.hashpw(body.pin.encode(), bcrypt.gensalt(12)).decode()
    await CTX["db"].users.update_one({"user_id": user["user_id"]}, {"$set": {"pin_hash": h}})
    await security_log("pin_reset", request, user)
    return {"ok": True}


class ElevateIn(BaseModel):
    pin: str = Field(min_length=1, max_length=12)
    totp: Optional[str] = None


@router.post("/admin/elevate")
async def elevate(body: ElevateIn, request: Request, user=Depends(_user)):
    if role_of(user) not in ("owner", "moderator"):
        await security_log("forbidden", request, user, {"path": "/admin/elevate"})
        raise HTTPException(403, "Sem permissão")
    await verify_pin(request, user, body.pin)
    if user.get("totp_secret"):
        keys = (f"ip:{client_ip(request)}", f"user:{user['user_id']}")
        if not body.totp or not pyotp.TOTP(_totp_of(user)).verify(body.totp, valid_window=1):
            await register_fail(request, user, "totp", *keys)
            raise HTTPException(403, "Código do autenticador inválido")
    tok = secrets.token_urlsafe(32)
    exp = now() + timedelta(minutes=ELEVATION_MIN)
    await CTX["db"].admin_elevations.insert_one({"token_hash": hashlib.sha256(tok.encode()).hexdigest(), "user_id": user["user_id"], "exp": exp})
    await security_log("admin_login", request, user)
    return {"token": tok, "expires_in": ELEVATION_MIN * 60}


@router.post("/admin/totp/setup")
async def totp_setup(request: Request, user=Depends(need("settings", critical=True))):
    secret = pyotp.random_base32()
    await CTX["db"].users.update_one({"user_id": user["user_id"]}, {"$set": {"totp_pending": secret}})
    return {"secret": secret, "uri": pyotp.TOTP(secret).provisioning_uri(name=user["email"], issuer_name="Truco&Poker")}


class TotpIn(BaseModel):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/admin/totp/enable")
async def totp_enable(body: TotpIn, request: Request, user=Depends(need("settings"))):
    sec = user.get("totp_pending")
    if not sec or not pyotp.TOTP(sec).verify(body.code, valid_window=1):
        raise HTTPException(400, "Código inválido")
    await CTX["db"].users.update_one({"user_id": user["user_id"]}, {"$set": {"totp_secret": "enc:" + secure.encrypt(sec)}, "$unset": {"totp_pending": ""}})
    await security_log("totp_enabled", request, user)
    return {"ok": True}


@router.get("/admin/security")
async def security_events(user=Depends(need("settings"))):
    rows = await CTX["db"].audit.find({"action": {"$regex": "^security\\."}}, {"_id": 0}).sort("at", -1).to_list(200)
    for r in rows:
        r["at"] = r["at"].isoformat()
    return rows


async def audit(actor, action, target=None, details=None):
    """Append-only: there is no endpoint that edits or deletes audit entries."""
    tnum = None
    if isinstance(target, str) and target.startswith("user_"):
        tu = await CTX["db"].users.find_one({"user_id": target}, {"_id": 0, "player_number": 1})
        tnum = (tu or {}).get("player_number")
    await CTX["db"].audit.insert_one({"at": now(), "actor_id": actor["user_id"], "actor": actor.get("name") or actor["email"],
                                      "actor_num": actor.get("player_number"), "target_num": tnum,
                                      "role": role_of(actor), "action": action, "target": target, "details": details or {}})


# ---------------------------------------------------------------- gates used by the game server
def feature(name):
    f = SETTINGS["features"]
    if f.get("maintenance"):
        raise HTTPException(503, "Plataforma em manutenção. Volte em instantes.")
    if name and not f.get(name, True):
        raise HTTPException(503, f"{FEATURE_NAMES.get(name, name)} temporariamente desativado(a)")


def user_limit(user, key):
    return (user.get("limits") or {}).get(key) or SETTINGS["limits"][key]


def check_player(user):
    if role_of(user) == "owner":
        return
    if user.get("status") == "frozen":
        raise HTTPException(403, "Conta congelada: jogos e fichas bloqueados. Fale com o promotor.")


async def check_new_table(user, stake=None, buy_in=None):
    check_player(user)
    lim = SETTINGS["limits"]
    if stake is not None and stake > lim["max_stake"]:
        raise HTTPException(400, f"Aposta/blind máximo permitido: {lim['max_stake']}")
    if buy_in is not None and buy_in > lim["max_buy_in"]:
        raise HTTPException(400, f"Buy-in máximo permitido: {lim['max_buy_in']}")
    # only tables touched in the last 2 hours count (abandoned waiting rooms don't lock players out)
    n = await CTX["db"].rooms.count_documents({"seats.user_id": user["user_id"], "status": {"$ne": "finished"},
                                               "updated_at": {"$gte": now() - timedelta(hours=2)}})
    if n >= user_limit(user, "max_tables_per_player"):
        raise HTTPException(400, "Você atingiu o limite de mesas simultâneas")


async def check_transfer(target, amount):
    """Daily credit cap and max balance for a player receiving chips."""
    start = now().replace(hour=0, minute=0, second=0, microsecond=0)
    got = 0
    async for t in CTX["db"].transactions.find({"user_id": target["user_id"], "created_at": {"$gte": start},
                                                 "kind": {"$in": ["promoter_credit", "agent_credit"]}}, {"amount": 1}):
        got += t["amount"]
    if got + amount > user_limit(target, "max_daily_transfer"):
        raise HTTPException(400, f"Limite diário de fichas recebidas atingido ({user_limit(target, 'max_daily_transfer')})")
    if target.get("balance", 0) + amount > user_limit(target, "max_balance"):
        raise HTTPException(400, f"Saldo máximo permitido: {user_limit(target, 'max_balance')}")


# ---------------------------------------------------------------- settings
class Limits(BaseModel):
    max_stake: int = Field(ge=1, le=100_000_000)
    max_buy_in: int = Field(ge=1, le=1_000_000_000)
    max_rebuys: int = Field(ge=0, le=100)
    max_addons: int = Field(ge=0, le=10)
    max_tables_per_player: int = Field(ge=1, le=50)
    max_daily_transfer: int = Field(ge=1, le=1_000_000_000)
    max_balance: int = Field(ge=1, le=10_000_000_000)


class Features(BaseModel):
    cash_poker: bool
    truco: bool
    tournaments: bool
    rebuys: bool
    slot: bool = True
    maintenance: bool


class SlotCfg(BaseModel):
    rtp: float = Field(ge=80, le=99)
    min_bet: int = Field(ge=1, le=1_000_000)
    max_bet: int = Field(ge=1, le=1_000_000)
    max_win: int = Field(ge=0, le=1_000_000_000)
    daily_win_cap: int = Field(ge=0, le=1_000_000_000)
    respin_chance: float = Field(ge=0, le=20)
    win_freq: float = Field(100, ge=10, le=100)    # % of winning spins kept (lower = wins less often)
    prize_size: float = Field(100, ge=30, le=100)  # % of the normal prize paid (lower = smaller prizes)


class SettingsIn(BaseModel):
    rake_percent: float = Field(ge=0, le=10)
    rake_cap: int = Field(ge=0, le=100_000_000)
    no_flop_no_drop: bool
    truco_fee_percent: float = Field(ge=0, le=10)
    tournament_fee_percent: float = Field(ge=0, le=20)
    split_owner: int = Field(ge=0, le=100)
    split_agents: int = Field(ge=0, le=100)
    split_promo: int = Field(ge=0, le=100)
    limits: Limits
    features: Features
    apk_url: str = Field("", max_length=500, pattern=r"^(https://\S+)?$")
    slot: SlotCfg = Field(default_factory=lambda: SlotCfg(**DEFAULTS["slot"]))
    high_value_threshold: int = Field(1000, ge=0, le=1_000_000_000)


@router.get("/admin/me")
async def admin_me(user=Depends(_user)):
    r = role_of(user)
    return {"role": r, "perms": sorted(PERMS[r])}


@router.get("/admin/settings")
async def get_settings(user=Depends(need("monitor"))):
    return SETTINGS


@router.get("/platform/status")
async def platform_status():
    return {"features": SETTINGS["features"], "rake_percent": SETTINGS["rake_percent"],
            "tournament_fee_percent": SETTINGS["tournament_fee_percent"], "truco_fee_percent": SETTINGS["truco_fee_percent"],
            "apk_url": SETTINGS.get("apk_url") or "", "high_value_threshold": SETTINGS.get("high_value_threshold", 1000)}


@router.put("/admin/settings")
async def put_settings(body: SettingsIn, user=Depends(need("settings", critical=True))):
    new = body.model_dump()
    if new["split_owner"] + new["split_agents"] + new["split_promo"] != 100:
        raise HTTPException(400, "A divisão de receita deve somar 100%")
    if new["slot"]["min_bet"] > new["slot"]["max_bet"]:
        raise HTTPException(400, "Aposta mínima do slot maior que a máxima")
    diff = {k: {"de": SETTINGS.get(k), "para": v} for k, v in new.items() if SETTINGS.get(k) != v}
    await CTX["db"].settings.update_one({"_id": "platform"}, {"$set": new}, upsert=True)
    SETTINGS.update(new)
    await audit(user, "settings.update", "platform", diff)
    return SETTINGS


# ---------------------------------------------------------------- monitoring & audit
@router.get("/admin/monitor")
async def monitor(user=Depends(need("monitor"))):
    db = CTX["db"]
    rooms = await db.rooms.find({"status": {"$in": ["waiting", "playing"]}}, {"_id": 0}).sort("created_at", -1).to_list(100)
    tours = await db.tournaments.find({"status": {"$in": ["registering", "running"]}}, {"_id": 0}).to_list(50)
    day = now() - timedelta(days=1)

    async def total(kinds, since=None):
        q = {"kind": {"$in": kinds}}
        if since:
            q["created_at"] = {"$gte": since}
        agg = await db.transactions.aggregate([{"$match": q}, {"$group": {"_id": None, "s": {"$sum": "$amount"}}}]).to_list(1)
        return agg[0]["s"] if agg else 0

    bal = await db.users.aggregate([{"$group": {"_id": None, "s": {"$sum": "$balance"}}}]).to_list(1)
    rake_all = await total(["rake", "tournament_fee"])
    s = SETTINGS
    return {
        "rooms": [{"code": r["code"], "game": r["game"], "variant": r["variant"], "stake": r["stake"], "status": r["status"],
                   "paused": bool(r.get("paused")), "tournament": r.get("tournament"),
                   "players": [{"user_id": x["user_id"], "name": x["name"], "stack": x.get("stack")} for x in r["seats"] if x],
                   "max_players": r["max_players"]} for r in rooms],
        "tournaments": [{"tid": t["tid"], "name": t["name"], "game": t["game"], "status": t["status"], "paused": bool(t.get("paused")),
                         "players": len(t["players"]), "prize_pool": t["prize_pool"], "start_at": t.get("start_at")} for t in tours],
        "rake_24h": await total(["rake", "tournament_fee"], day), "rake_total": rake_all,
        "chips_wallets": bal[0]["s"] if bal else 0,
        "chips_tables": sum(x.get("stack") or 0 for r in rooms for x in r["seats"] if x),
        "split": {"owner": rake_all * s["split_owner"] // 100, "agents": rake_all * s["split_agents"] // 100,
                  "promo": rake_all * s["split_promo"] // 100},
        "users": await db.users.count_documents({}),
    }


@router.get("/admin/audit")
async def audit_log(user=Depends(need("audit"))):
    rows = await CTX["db"].audit.find({}, {"_id": 0}).sort("at", -1).to_list(200)
    for r in rows:
        r["at"] = r["at"].isoformat()
    return rows


# ---------------------------------------------------------------- users & moderation
def admin_user(u):
    return {"user_id": u["user_id"], "player_number": u.get("player_number"), "name": u.get("name"), "email": u["email"], "balance": u.get("balance", 0) + (u.get("cents") or 0) / 100,
            "status": u.get("status", "active"), "muted": bool(u.get("muted")), "role": role_of(u),
            "agent_id": u.get("agent_id"), "limits": u.get("limits") or {}, "picture": u.get("picture")}


@router.get("/admin/users")
async def admin_users(q: str = "", user=Depends(need("monitor"))):
    import re
    filt = {}
    if q.strip():
        rx = {"$regex": re.escape(q.strip()), "$options": "i"}
        s = q.strip().lstrip("#").strip()
        filt = {"player_number": int(s)} if s.isdigit() else {"$or": [{"name": rx}, {"email": rx}, {"user_id": rx}]}
    return [admin_user(u) for u in await CTX["db"].users.find(filt, {"_id": 0}).sort("player_number", 1).to_list(100)]


async def _target(uid):
    t = await CTX["db"].users.find_one({"user_id": uid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Usuário não encontrado")
    if role_of(t) == "owner":
        raise HTTPException(400, "O dono da plataforma não pode ser moderado")
    return t


class StatusIn(BaseModel):
    status: Literal["active", "frozen", "suspended", "banned"]
    reason: str = Field(min_length=3, max_length=200)


@router.post("/admin/users/{uid}/status")
async def set_status(uid: str, body: StatusIn, user=Depends(need("moderate", critical=True))):
    t = await _target(uid)
    if body.status == "banned" and "ban" not in PERMS[role_of(user)]:
        raise HTTPException(403, "Só o dono pode banir")
    await CTX["db"].users.update_one({"user_id": uid}, {"$set": {"status": body.status}})
    if body.status in ("suspended", "banned"):
        await CTX["db"].user_sessions.delete_many({"user_id": uid})
    await audit(user, f"user.{body.status}", uid, {"nome": t.get("name"), "motivo": body.reason})
    return {"ok": True}


class MuteIn(BaseModel):
    muted: bool
    reason: str = Field(min_length=3, max_length=200)


@router.post("/admin/users/{uid}/mute")
async def mute(uid: str, body: MuteIn, user=Depends(need("moderate"))):
    t = await _target(uid)
    await CTX["db"].users.update_one({"user_id": uid}, {"$set": {"muted": body.muted}})
    await audit(user, "user.mute" if body.muted else "user.unmute", uid, {"nome": t.get("name"), "motivo": body.reason})
    return {"ok": True}


class AdjustIn(BaseModel):
    amount: int = Field(gt=0, le=100_000_000)
    type: Literal["credit", "debit"]
    reason: str = Field(min_length=3, max_length=200)


@router.post("/admin/users/{uid}/adjust")
async def adjust(uid: str, body: AdjustIn, request: Request, user=Depends(need("balances", critical=True))):
    t = await CTX["db"].users.find_one({"user_id": uid}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Usuário não encontrado")
    await step_up(request, user, body.amount, t)
    out = await CTX["adjust"](t, body.amount, body.type, body.reason, user)
    await audit(user, f"balance.{body.type}", uid, {"nome": t.get("name"), "valor": body.amount, "motivo": body.reason})
    return out


class UserLimitsIn(BaseModel):
    max_tables_per_player: Optional[int] = Field(None, ge=1, le=50)
    max_daily_transfer: Optional[int] = Field(None, ge=1, le=1_000_000_000)
    max_balance: Optional[int] = Field(None, ge=1, le=10_000_000_000)


@router.post("/admin/users/{uid}/limits")
async def set_user_limits(uid: str, body: UserLimitsIn, user=Depends(need("settings", critical=True))):
    lim = {k: v for k, v in body.model_dump().items() if v}
    await CTX["db"].users.update_one({"user_id": uid}, {"$set": {"limits": lim}})
    await audit(user, "user.limits", uid, lim)
    return {"ok": True}


class StaffIn(BaseModel):
    enable: bool


@router.post("/admin/moderators/{uid}")
async def set_moderator(uid: str, body: StaffIn, user=Depends(need("agents", critical=True))):
    t = await _target(uid)
    upd = {"staff_role": "moderator", "staff_active": True} if body.enable else {"staff_role": None}
    await CTX["db"].users.update_one({"user_id": uid}, {"$set": upd})
    await audit(user, "moderator.add" if body.enable else "moderator.remove", uid, {"nome": t.get("name")})
    return {"ok": True}


# ---------------------------------------------------------------- tables & tournaments
class PauseIn(BaseModel):
    paused: bool


@router.post("/admin/rooms/{code}/pause")
async def pause_room(code: str, body: PauseIn, user=Depends(need("tables"))):
    await CTX["pause_room"](code.upper(), body.paused)
    await audit(user, "table.pause" if body.paused else "table.resume", code.upper())
    return {"ok": True}


@router.post("/admin/rooms/{code}/cancel")
async def cancel_room(code: str, user=Depends(need("tables"))):
    if role_of(user) != "owner":
        raise HTTPException(403, "Só o dono pode cancelar mesas")
    refunds = await CTX["cancel_room"](code.upper())
    await audit(user, "table.cancel", code.upper(), {"reembolsos": refunds})
    return {"ok": True, "refunds": refunds}


class KickIn(BaseModel):
    user_id: str
    reason: str = Field(min_length=3, max_length=200)


@router.post("/admin/rooms/{code}/kick")
async def kick(code: str, body: KickIn, user=Depends(need("moderate"))):
    await _target(body.user_id)
    await CTX["kick"](code.upper(), body.user_id)
    await audit(user, "table.kick", code.upper(), {"jogador": body.user_id, "motivo": body.reason})
    return {"ok": True}


@router.post("/admin/tournaments/{tid}/pause")
async def pause_tournament(tid: str, body: PauseIn, user=Depends(need("tournaments"))):
    t = await CTX["db"].tournaments.find_one({"tid": tid}, {"_id": 0, "room_code": 1, "name": 1})
    if not t:
        raise HTTPException(404, "Torneio não encontrado")
    await CTX["db"].tournaments.update_one({"tid": tid}, {"$set": {"paused": body.paused}})
    if t.get("room_code"):
        await CTX["pause_room"](t["room_code"], body.paused)
    await audit(user, "tournament.pause" if body.paused else "tournament.resume", tid, {"nome": t["name"]})
    return {"ok": True}


@router.post("/admin/tournaments/{tid}/cancel")
async def cancel_tournament(tid: str, user=Depends(need("tournaments"))):
    refunds = await CTX["cancel_tournament"](tid)
    await audit(user, "tournament.cancel", tid, {"reembolsos": refunds})
    return {"ok": True}


# ---------------------------------------------------------------- agents (promoters)
class AgentIn(BaseModel):
    user_id: str
    code: str = Field(min_length=3, max_length=12, pattern=r"^[A-Za-z0-9]+$")
    commission_pct: float = Field(ge=0, le=100)
    credit_limit: int = Field(ge=0, le=1_000_000_000)
    can_adjust: bool = True


async def agent_metrics(a):
    db = CTX["db"]
    players = await db.users.find({"agent_id": a["user_id"]}, {"_id": 0, "user_id": 1, "name": 1, "balance": 1}).to_list(1000)
    ids = [p["user_id"] for p in players]
    week = now() - timedelta(days=7)
    active = len(await db.transactions.distinct("user_id", {"user_id": {"$in": ids}, "created_at": {"$gte": week}})) if ids else 0
    vol = await db.transactions.aggregate([{"$match": {"user_id": {"$in": ids}, "kind": {"$in": BUYIN_KINDS}}},
                                           {"$group": {"_id": None, "s": {"$sum": "$amount"}}}]).to_list(1) if ids else []
    rake = 0.0
    if ids:
        async for ev in db.rake_events.find({"user_ids": {"$in": ids}}, {"_id": 0}):
            mine = sum(1 for u in ev["user_ids"] if u in ids)
            rake += ev["amount"] * mine / max(1, len(ev["user_ids"]))
    commission = int(rake * a.get("commission_pct", 0) / 100)
    settled = sum([s["amount"] async for s in db.settlements.find({"agent_id": a["user_id"]}, {"amount": 1})])
    out_agg = await db.transactions.aggregate([{"$match": {"by_agent": a["user_id"]}},
                                               {"$group": {"_id": None, "s": {"$sum": "$amount"}}}]).to_list(1)
    return {"players": len(players), "active_players": active, "volume": -(vol[0]["s"]) if vol else 0,
            "rake_generated": int(rake), "commission": commission, "settled": settled, "pending": max(0, commission - settled),
            "credit_used": out_agg[0]["s"] if out_agg else 0}


def agent_public(u):
    return {"user_id": u["user_id"], "name": u.get("name"), "email": u["email"], "code": u.get("agent_code"),
            "commission_pct": u.get("commission_pct", 0), "credit_limit": u.get("credit_limit", 0),
            "can_adjust": u.get("can_adjust", True), "active": u.get("staff_active", True)}


@router.get("/admin/agents")
async def list_agents(user=Depends(need("agents"))):
    agents = await CTX["db"].users.find({"staff_role": "agent"}, {"_id": 0}).to_list(200)
    return [agent_public(a) | {"metrics": await agent_metrics(a)} for a in agents]


@router.post("/admin/agents")
async def upsert_agent(body: AgentIn, user=Depends(need("agents", critical=True))):
    db = CTX["db"]
    t = await _target(body.user_id)
    code = body.code.upper()
    if await db.users.find_one({"agent_code": code, "staff_role": "agent", "user_id": {"$ne": body.user_id}}):
        raise HTTPException(400, "Código já usado por outro promotor")
    upd = {"staff_role": "agent", "staff_active": t.get("staff_active", True) if t.get("staff_role") == "agent" else True,
           "agent_code": code, "commission_pct": body.commission_pct, "credit_limit": body.credit_limit, "can_adjust": body.can_adjust}
    await db.users.update_one({"user_id": body.user_id}, {"$set": upd})
    await audit(user, "agent.save", body.user_id, {"nome": t.get("name"), **upd})
    return {"ok": True}


class ActiveIn(BaseModel):
    active: bool


@router.post("/admin/agents/{uid}/active")
async def agent_active(uid: str, body: ActiveIn, user=Depends(need("agents", critical=True))):
    await CTX["db"].users.update_one({"user_id": uid, "staff_role": "agent"}, {"$set": {"staff_active": body.active}})
    await audit(user, "agent.activate" if body.active else "agent.suspend", uid)
    return {"ok": True}


@router.delete("/admin/agents/{uid}")
async def remove_agent(uid: str, user=Depends(need("agents", critical=True))):
    old = await CTX["db"].users.find_one({"user_id": uid, "staff_role": "agent"}, {"_id": 0, "agent_code": 1})
    # free the code so it can be given to a new promoter (kept as history on the old account)
    await CTX["db"].users.update_one({"user_id": uid, "staff_role": "agent"},
                                     {"$set": {"staff_role": None, "former_agent_code": (old or {}).get("agent_code")}, "$unset": {"agent_code": ""}})
    await audit(user, "agent.remove", uid, {"codigo_liberado": (old or {}).get("agent_code")})
    return {"ok": True}


@router.post("/admin/agents/{uid}/settle")
async def settle_agent(uid: str, user=Depends(need("agents", critical=True))):
    a = await CTX["db"].users.find_one({"user_id": uid, "staff_role": "agent"}, {"_id": 0})
    if not a:
        raise HTTPException(404, "Promotor não encontrado")
    m = await agent_metrics(a)
    if m["pending"] <= 0:
        raise HTTPException(400, "Nenhuma comissão pendente")
    await CTX["credit"](uid, m["pending"], "agent_commission", note="Acerto de comissão", by=user.get("name"))
    await CTX["db"].settlements.insert_one({"agent_id": uid, "amount": m["pending"], "at": now(), "by": user["user_id"]})
    await audit(user, "agent.settle", uid, {"valor": m["pending"]})
    return {"ok": True, "paid": m["pending"]}


# ---------------------------------------------------------------- agent self-service
@router.get("/agent/me")
async def agent_me(user=Depends(need("agent"))):
    players = await CTX["db"].users.find({"agent_id": user["user_id"]}, {"_id": 0}).sort("name", 1).to_list(500)
    return agent_public(user) | {"metrics": await agent_metrics(user),
                                 "players_list": [{"user_id": p["user_id"], "name": p.get("name"), "player_number": p.get("player_number"),
                                                   "balance": p.get("balance", 0)} for p in players]}


@router.get("/agent/history")
async def agent_history(user=Depends(need("agent"))):
    """Log of chips this promoter added/removed: who did it, to whom, how much and when."""
    db = CTX["db"]
    txs = await db.transactions.find({"by_agent": user["user_id"], "kind": {"$in": ["agent_credit", "agent_debit"]}},
                                     {"_id": 0}).sort("created_at", -1).to_list(100)
    names = {u["user_id"]: u.get("name") for u in await db.users.find(
        {"user_id": {"$in": list({t["user_id"] for t in txs})}}, {"_id": 0, "user_id": 1, "name": 1}).to_list(200)}
    return [{"tx_id": t["tx_id"], "player": names.get(t["user_id"]), "amount": t["amount"], "by": t.get("by"),
             "created_at": t["created_at"].isoformat()} for t in txs]


class AgentAdjustIn(BaseModel):
    user_id: str
    amount: int = Field(gt=0, le=100_000_000)
    type: Literal["credit", "debit"]
    reason: str = Field(min_length=3, max_length=200)


@router.post("/agent/adjust")
async def agent_adjust(body: AgentAdjustIn, user=Depends(need("agent"))):
    if not user.get("can_adjust", True):
        raise HTTPException(403, "Seu perfil de promotor não pode movimentar fichas")
    t = await CTX["db"].users.find_one({"user_id": body.user_id, "agent_id": user["user_id"]}, {"_id": 0})
    if not t:
        raise HTTPException(404, "Jogador não vinculado a você")
    m = await agent_metrics(user)
    if body.type == "credit":
        if m["credit_used"] + body.amount > user.get("credit_limit", 0):
            raise HTTPException(400, f"Limite de crédito do promotor atingido ({user.get('credit_limit', 0)})")
        await check_transfer(t, body.amount)
        await CTX["credit"](t["user_id"], body.amount, "agent_credit", note=body.reason, by=user.get("name"), by_agent=user["user_id"])
    elif not await CTX["debit"](t["user_id"], body.amount, "agent_debit", note=body.reason, by=user.get("name"), by_agent=user["user_id"]):
        raise HTTPException(400, "Saldo insuficiente do jogador")
    await audit(user, f"agent.balance.{body.type}", t["user_id"], {"valor": body.amount, "motivo": body.reason})
    return {"ok": True}


class LinkIn(BaseModel):
    code: str = Field(min_length=3, max_length=12)


@router.post("/agent/link")
async def link_agent(body: LinkIn, user=Depends(_user)):
    if user.get("agent_id"):
        raise HTTPException(400, "Você já está vinculado a um promotor")
    a = await CTX["db"].users.find_one({"agent_code": body.code.strip().upper(), "staff_role": "agent", "staff_active": True}, {"_id": 0})
    if not a or a["user_id"] == user["user_id"]:
        raise HTTPException(404, "Código de promotor inválido")
    await CTX["db"].users.update_one({"user_id": user["user_id"]}, {"$set": {"agent_id": a["user_id"]}})
    return {"ok": True, "agent": a.get("name")}

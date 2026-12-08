"""Iteration 19: fire parallel slot spins for one user, then verify Mongo daily ledger + audits never exceed the daily cap."""
import asyncio
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
B = [l.split("=", 1)[1].strip().strip('"') for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0] + "/api"
U = 6
H = {"Authorization": f"Bearer test_token_{U}"}
PB = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=PB, json={"pin": "135790"}).json()["token"]
P = PB | {"X-Admin-Elevation": el, "X-Admin-Pin": "135790"}
cfg = requests.get(B + "/slot/config", headers=H).json()
print("before", cfg["won_today"], cfg["daily_left"], cfg["balance"])
if cfg["balance"] < 4000:
    r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Confirm": "4000"},
                      json={"user_id": f"user_test{U}", "amount": 4000, "type": "credit", "note": "TEST_slot"})
    print("credit", r.status_code)
b0 = requests.get(B + "/auth/me", headers=H).json()["balance"]


def spin(_):
    r = requests.post(B + "/slot/spin", headers=H, json={"bet": 100})
    return r.status_code, r.json()


with ThreadPoolExecutor(20) as ex:
    res = list(ex.map(spin, range(40)))
codes = [c for c, _ in res]
ok = [d for c, d in res if c == 200]
print("codes", {c: codes.count(c) for c in set(codes)})
paid = sum(d["win"] for d in ok)
b1 = requests.get(B + "/auth/me", headers=H).json()["balance"]
print("paid in batch", paid, "balance delta", b1 - b0, "expected", paid - 100 * len(ok))


async def db_check():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    day = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d")
    over = []
    async for d in db.slot_daily.find({"day": day}, {"_id": 0}):
        if d.get("won", 0) > 500:
            over.append(d)
    print("slot_daily rows over cap today:", over)
    start = datetime.now(ZoneInfo("America/Sao_Paulo")).replace(hour=0, minute=0, second=0, microsecond=0)
    agg = await db.slot_spins.aggregate([{"$match": {"at": {"$gte": start}}}, {"$group": {"_id": "$user_id", "paid": {"$sum": "$paid"}}}]).to_list(100)
    print("paid per user today (spins):", agg)
    print("win_capped audits:", await db.audit_log.count_documents({"action": "slot.win_capped"}) if "audit_log" in await db.list_collection_names() else "n/a",
          "collections:", [c for c in await db.list_collection_names() if "audit" in c or "secur" in c])

asyncio.run(db_check())

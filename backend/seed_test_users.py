"""Seed 4 test users with sessions (for testing without Google login). Prints tokens."""
import asyncio
import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv("/app/backend/.env")
import sys; sys.path.insert(0, "/app/backend")
import secure  # noqa: E402


def test_cpf(i):
    """valid fake CPF for test user i"""
    base = f"{900000000 + i:09d}"
    for n in (9, 10):
        tot = sum(int(base[k]) * (n + 1 - k) for k in range(n))
        base += str((tot * 10 % 11) % 10)
    return base


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = datetime.now(timezone.utc)
    for i in range(1, 13):
        uid = f"user_test{i}"
        await db.users.update_one({"user_id": uid}, {"$setOnInsert": {
            "user_id": uid, "email": f"tester{i}@example.com", "name": f"Tester {i}", "picture": None,
            "balance": 0, "role": "player", "created_at": now}}, upsert=True)
        await db.users.update_one({"user_id": uid, "cpf_hash": {"$exists": False}}, {"$set": secure.cpf_fields(test_cpf(i))})
        await db.users.update_one({"user_id": uid, "gender": {"$exists": False}}, {"$set": {"gender": "f" if i % 2 == 0 else "m"}})
        await db.user_sessions.update_one({"session_token": secure.token_hash(f"test_token_{i}")}, {"$set": {
            "session_token": secure.token_hash(f"test_token_{i}"), "user_id": uid, "expires_at": now + timedelta(days=30),
            "created_at": now}}, upsert=True)
    print("seeded test_token_1..12 (players)")
    # Preview-only session for the real promoter account so automated tests can exercise promoter flows.
    promoter = await db.users.find_one({"email": "emersonmegane77@gmail.com"}, {"_id": 0, "user_id": 1})
    if promoter:
        await db.user_sessions.update_one({"session_token": secure.token_hash("test_token_promoter")}, {"$set": {
            "session_token": secure.token_hash("test_token_promoter"), "user_id": promoter["user_id"],
            "expires_at": now + timedelta(days=2), "created_at": now}}, upsert=True)
        print("seeded test_token_promoter")


asyncio.run(main())

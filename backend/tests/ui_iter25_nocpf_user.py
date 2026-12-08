"""Iter25 UI helper: create/remove a TEST_ user without CPF (prints token). usage: mk | rm <uid> <tok>"""
import asyncio, os, sys, uuid
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
from motor.motor_asyncio import AsyncIOMotorClient
load_dotenv("/app/backend/.env")


async def main():
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = datetime.now(timezone.utc)
    if sys.argv[1] == "mk":
        uid = f"TEST_ui_{uuid.uuid4().hex[:8]}"
        tok = f"TEST_uitok_{uuid.uuid4().hex}"
        await db.users.insert_one({"user_id": uid, "email": f"{uid.lower()}@example.com", "name": uid, "picture": None,
                                   "balance": 0, "role": "player", "created_at": now})
        await db.user_sessions.insert_one({"session_token": tok, "user_id": uid, "expires_at": now + timedelta(days=1), "created_at": now})
        print(uid, tok)
    else:
        await db.users.delete_one({"user_id": sys.argv[2]})
        await db.user_sessions.delete_one({"session_token": sys.argv[3]})
        print("removed")

asyncio.run(main())

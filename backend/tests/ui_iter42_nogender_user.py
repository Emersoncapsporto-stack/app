# Iter42 helper: create/reset TEST user without gender (has CPF) + session test_token_nogender. "clean" arg deletes it.
import os, sys, random
from datetime import datetime, timedelta, timezone
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
UID, TOK = "user_test_nogender", "test_token_nogender"
if len(sys.argv) > 1 and sys.argv[1] == "clean":
    db.users.delete_one({"user_id": UID}); db.user_sessions.delete_many({"session_token": TOK}); print("cleaned"); sys.exit()


def cpf():
    n = [9, 8, 7, 6, 5, 4, 3, 2, 1]
    for k in (10, 11):
        s = sum(d * w for d, w in zip(n, range(k, 1, -1)))
        n.append(0 if s % 11 < 2 else 11 - s % 11)
    return "".join(map(str, n))


now = datetime.now(timezone.utc)
db.users.update_one({"user_id": UID}, {"$set": {"user_id": UID, "email": "TEST_nogender@example.com", "name": "TEST Sem Genero",
                     "balance": 500, "cpf": cpf(), "role": "player", "created_at": now, "custom_profile": True},
                     "$unset": {"gender": ""}}, upsert=True)
db.user_sessions.update_one({"session_token": TOK}, {"$set": {"session_token": TOK, "user_id": UID, "expires_at": now + timedelta(days=1),
                            "created_at": now}}, upsert=True)
print("ok", db.users.find_one({"user_id": UID}, {"_id": 0, "gender": 1, "cpf": 1}))

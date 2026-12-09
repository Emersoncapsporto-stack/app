# Iter47 invite-modal helper: viewer test_token_5 seated at a waiting truco 4p table;
# friends user_test6 (kept online: polls /auth/me every 5s) and user_test4 (offline: no requests).
# usage: python ui_iter47_invite_modal.py SECONDS [SECS_ONLINE]   (writes /tmp/iter47_inv_code, cleans up at the end)
import os, sys, time, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
V = "test_token_5"
for r in requests.get(f"{B}/rooms/mine", headers=H(V), timeout=10).json() or []:
    requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(V), timeout=10)
added = []
for a, b in (("user_test5", "user_test6"), ("user_test6", "user_test5"), ("user_test5", "user_test4"), ("user_test4", "user_test5")):
    if not db.friends.find_one({"user_id": a, "friend_id": b}):
        db.friends.insert_one({"user_id": a, "friend_id": b, "test_iter47": True}); added.append((a, b))
code = requests.post(f"{B}/rooms", headers=H(V), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4}, timeout=15).json()["code"]
open("/tmp/iter47_inv_code", "w").write(code)
print("CODE", code, "added", added, flush=True)
end = time.time() + float(sys.argv[1])
t_on = time.time() + float(sys.argv[2] if len(sys.argv) > 2 else sys.argv[1])
try:
    while time.time() < end:
        if time.time() < t_on:  # friend 6 online only for the first SECS_ONLINE seconds
            requests.get(f"{B}/auth/me", headers=H("test_token_6"), timeout=10)
        time.sleep(5)
finally:
    requests.post(f"{B}/rooms/{code}/leave", headers=H(V), timeout=10)
    for a, b in added:
        db.friends.delete_one({"user_id": a, "friend_id": b, "test_iter47": True})
    db.invites.delete_many({"room_code": code, "from_id": "user_test5"})
    print("DONE", flush=True)

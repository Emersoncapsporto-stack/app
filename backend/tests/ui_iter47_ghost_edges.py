# Iter47 ghost edge cases:
#  A) never-seen seat (no room poll since restart) + table >120s old + user offline -> swept
#  B) host polled the room once, then stays ONLINE in the lobby (/auth/me) but not on the room page for 50s -> ? (report)
import os, time, datetime, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
for t in ("test_token_3", "test_token_9"):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
a = requests.post(f"{B}/rooms", headers=H("test_token_3"), json={"game": "truco", "variant": "mineiro", "stake": 1, "players": 2, "public": True}, timeout=15).json()["code"]
db.rooms.update_one({"code": a}, {"$set": {"created_at": datetime.datetime.utcnow() - datetime.timedelta(seconds=300)}})
b = requests.post(f"{B}/rooms", headers=H("test_token_9"), json={"game": "truco", "variant": "mineiro", "stake": 1, "players": 2, "public": True}, timeout=15).json()["code"]
requests.get(f"{B}/rooms/{b}", headers=H("test_token_9"), timeout=10)
print("A", a, "B", b, flush=True)
t0 = time.time()
while time.time() - t0 < 50:
    requests.get(f"{B}/auth/me", headers=H("test_token_9"), timeout=10); time.sleep(5)
codes = [r["code"] for r in requests.get(f"{B}/rooms/open", headers=H("test_token_8"), timeout=15).json()]
for k, c in (("A never-seen", a), ("B online-in-lobby host", b)):
    d = db.rooms.find_one({"code": c}, {"_id": 0, "status": 1, "seats.user_id": 1})
    print(k, c, "listed" if c in codes else "not listed", d, flush=True)
for t in ("test_token_3", "test_token_9"):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
print("DONE", flush=True)

# Iter41 helper: force a mão de onze (team 0 at 11) in test-only rooms and keep all seats "seen" (human, not bot)
# usage: python ui_iter41_onze_setup.py [secs]  -> prints R4/R2 codes + seat maps, then pings GET /rooms for secs
import os, sys, time, json, requests
sys.path.insert(0, "/app/backend")
from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
from pymongo import MongoClient
import truco

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]


def mk(toks, n):
    for t in toks:
        for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
            requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    code = requests.post(f"{B}/rooms", headers=H(toks[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": n}, timeout=15).json()["code"]
    for t in toks[1:]:
        requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
    requests.post(f"{B}/rooms/{code}/start", headers=H(toks[0]), timeout=15)
    g = db.rooms.find_one({"code": code})["state"]
    g["scores"] = [11, 4]
    truco.deal_hand(g)
    g["bots"] = []
    g["deadline"] = time.time() + 600
    db.rooms.update_one({"code": code}, {"$set": {"state": g}})
    seats = {}
    for t in toks:
        v = requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()
        seats[v["my_seat"]] = t
    return code, seats, g.get("onze")


secs = int(sys.argv[1]) if len(sys.argv) > 1 else 240
c4, s4, o4 = mk(["test_token_1", "test_token_2", "test_token_3", "test_token_4"], 4)
c2, s2, o2 = mk(["test_token_5", "test_token_6"], 2)
json.dump({"R4": c4, "S4": s4, "R2": c2, "S2": s2}, open("/tmp/iter41_onze.json", "w"))
print("R4", c4, s4, o4, "\nR2", c2, s2, o2, flush=True)
end = time.time() + secs
while time.time() < end:
    for c, s in ((c4, s4), (c2, s2)):
        for t in s.values():
            try:
                requests.get(f"{B}/rooms/{c}", headers=H(t), timeout=5)
            except Exception:
                pass
    time.sleep(2)

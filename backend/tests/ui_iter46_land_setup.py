# Iter46 helper: frozen truco table for landscape layout checks (host test_token_1 = browser viewer).
# usage: python ui_iter46_land_setup.py new N         -> new N-player room (N=2|4) started, prints CODE, writes /tmp/iter46_land.json
#        python ui_iter46_land_setup.py call           -> bot on my seat + opponent (seat before me) called TRUCO (I answer)
#        python ui_iter46_land_setup.py turn           -> bot on my seat + my turn after 1 trick (TRUCO/COBERTA/CORRER)
#        python ui_iter46_land_setup.py cleanup        -> everybody leaves
# The deadline is pushed 15 min ahead (this test room only) so the bot does not act while measuring.
import os, sys, time, json, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
T = ["test_token_1", "test_token_2", "test_token_3", "test_token_4"]
cmd = sys.argv[1]
if cmd == "new":
    n = int(sys.argv[2])
    for t in T:
        for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
            requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    code = requests.post(f"{B}/rooms", headers=H(T[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": n}, timeout=15).json()["code"]
    for t in T[1:n]:
        requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
    print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(T[0]), timeout=15).status_code)
    me = requests.get(f"{B}/rooms/{code}", headers=H(T[0]), timeout=10).json()["my_seat"]
    json.dump({"code": code, "n": n, "me": me}, open("/tmp/iter46_land.json", "w"))
    db.rooms.update_one({"code": code}, {"$set": {"state.deadline": time.time() + 900, "state.onze": None}})
    print("CODE", code, "me", me)
    sys.exit(0)
d = json.load(open("/tmp/iter46_land.json"))
code, n, me = d["code"], d["n"], d["me"]
if cmd == "cleanup":
    for t in T[:n]:
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    print("left"); sys.exit(0)
s = {"state.bots": [me], "state.deadline": time.time() + 900, "state.phase": "playing", "state.onze": None}
if cmd == "call":
    by = (me - 1) % n
    s.update({"state.pending": {"by_team": by % 2, "by_seat": by, "value": 3}})
elif cmd == "turn":
    s.update({"state.pending": None, "state.turn": me, "state.tricks": [me % 2], "state.played": []})
r = db.rooms.update_one({"code": code}, {"$set": s, "$inc": {"version": 1}})
print(cmd, r.modified_count)

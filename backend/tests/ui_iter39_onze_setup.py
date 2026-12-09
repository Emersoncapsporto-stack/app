# Iter39 helper: create a 4p (tokens 1-4) and 2p (tokens 5,6) truco room, then force a mão de onze (team 0 at 11)
# by editing ONLY these test rooms' state in Mongo. Prints "R4 <code> seatmap" and "R2 <code> seatmap".
import os, sys, requests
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
    print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(toks[0]), timeout=15).status_code)
    room = db.rooms.find_one({"code": code})
    g = room["state"]
    g["scores"] = [11, 4]
    truco.deal_hand(g)
    g["deadline"] = __import__("time").time() + 300  # keep the onze decision open for UI checks
    db.rooms.update_one({"code": code}, {"$set": {"state": g}})
    seats = {}
    for t in toks:
        v = requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()
        seats[v["my_seat"]] = t
    return code, seats, g.get("onze")


c4, s4, o4 = mk(["test_token_1", "test_token_2", "test_token_3", "test_token_4"], 4)
print("R4", c4, s4, o4)
c2, s2, o2 = mk(["test_token_5", "test_token_6"], 2)
print("R2", c2, s2, o2)

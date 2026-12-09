# Iter47 voice helper: 2p truco, host test_token_7 (browser viewer, m) vs test_token_8 (f).
#   hand 1: starter calls TRUCO seco (no card played), the other RUNS  -> expect tv_xo_<runner gender>
#   hand 2: starter plays a card, the other calls TRUCO, starter RUNS    -> expect tv_tofora/tv_vounada_<runner gender>
#   hand 3: starter calls TRUCO seco, the other RUNS                     -> expect tv_xo_<runner gender>
# Usage: rm -f /tmp/iter47_go; python ui_iter47_xo.py SECONDS  (browser touches /tmp/iter47_go). Log: expected lines.
import os, sys, time, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
host, opp = "test_token_7", "test_token_8"
G = {host: "m", opp: "f"}
orig = {u: (db.users.find_one({"user_id": u}, {"_id": 0, "gender": 1}) or {}).get("gender") for u in ("user_test7", "user_test8")}
for t, g in G.items():
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    requests.patch(f"{B}/me", headers=H(t), json={"gender": g}, timeout=10)
code = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15).json()["code"]
requests.post(f"{B}/rooms/{code}/join", headers=H(opp), json={}, timeout=15)
requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15)
seat = {t: requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()["my_seat"] for t in G}
tok = {v: k for k, v in seat.items()}
db.rooms.update_one({"code": code}, {"$set": {"state.onze": None, "state.deadline": time.time() + 900}})
open("/tmp/iter47_code", "w").write(code)
print("CODE", code, seat, flush=True)
GO = "/tmp/iter47_go"
t0 = time.time()
while not os.path.exists(GO) and time.time() < t0 + 90:
    requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10); time.sleep(0.8)
if os.path.exists(GO): os.remove(GO)


def act(t, a, **kw):
    r = requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": a, **kw}, timeout=10)
    print(" ", t[-1], a, r.status_code, r.text[:60], flush=True); return r


def state(t):
    return requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()


def wait_new_hand(prev):
    end = time.time() + 30
    while time.time() < end:
        v = state(opp); st = v.get("state") or {}
        if st.get("phase") == "playing" and st.get("hand_no") != prev and not st.get("pending"):
            db.rooms.update_one({"code": code}, {"$set": {"state.deadline": time.time() + 900, "state.bots": []}})
            return st
        time.sleep(0.8)


try:
    prev = None
    for h in (1, 2, 3):
        st = wait_new_hand(prev)
        if not st: print("no hand", flush=True); break
        prev = st["hand_no"]
        starter = tok[st["turn"]]; other = host if starter == opp else opp
        time.sleep(3)
        if h == 2:
            card = state(starter)["state"]["my_hand"][0]
            act(starter, "play", card=card); time.sleep(3)
            act(other, "truco"); time.sleep(3)
            act(starter, "run")
            print(f"EXPECT hand{h} tv_tofora/vounada_{G[starter]} (runner {starter[-1]})", flush=True)
        else:
            act(starter, "truco"); time.sleep(3)
            act(other, "run")
            print(f"EXPECT hand{h} tv_xo_{G[other]} (runner {other[-1]})", flush=True)
        time.sleep(4)
finally:
    time.sleep(3)
    for t in (opp, host):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    for u, g in orig.items():
        db.users.update_one({"user_id": u}, {"$set": {"gender": g}} if g else {"$unset": {"gender": ""}})
    print("DONE", flush=True)

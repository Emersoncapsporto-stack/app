# Iter46 voice helper: 2p truco, host test_token_7 (browser viewer, m) vs test_token_8 (f).
# Opp team score forced to 10 (Mongo, this test room only). One hand drives the whole ladder:
#   opp TRUCO (closes: 10+3) -> expect tv_fecha_f ; host SEIS (0+6, not closing) -> tv_seis_m ;
#   opp NOVE (closing) -> tv_nove_f (NOT fecha) ; host DOZE -> tv_doze_m ; opp accepts 12 -> tv_desce_f / tv_podejogar_f
# Usage: rm -f /tmp/iter46_voice_go; python ui_iter46_voice.py SECONDS  (browser touches /tmp/iter46_voice_go)
import os, sys, time, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
host, opp = "test_token_7", "test_token_8"
orig = {u: (db.users.find_one({"user_id": u}, {"_id": 0, "gender": 1}) or {}).get("gender") for u in ("user_test7", "user_test8")}
print("orig", orig, flush=True)
for t, g in ((host, "m"), (opp, "f")):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    requests.patch(f"{B}/me", headers=H(t), json={"gender": g}, timeout=10)
code = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15).json()["code"]
requests.post(f"{B}/rooms/{code}/join", headers=H(opp), json={}, timeout=15)
requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15)
oseat = requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10).json()["my_seat"]
sc = [0, 0]; sc[oseat % 2] = 10
db.rooms.update_one({"code": code}, {"$set": {"state.scores": sc, "state.onze": None, "state.deadline": time.time() + 600}})
open("/tmp/iter46_voice_code", "w").write(code)
print("CODE", code, "oseat", oseat, flush=True)
GO = "/tmp/iter46_voice_go"
t0 = time.time()
while not os.path.exists(GO) and time.time() < t0 + 90:
    requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10); time.sleep(0.8)
if os.path.exists(GO): os.remove(GO)
db.rooms.update_one({"code": code}, {"$set": {"state.bots": [], "state.deadline": time.time() + 15}, "$inc": {"version": 1}})
end = time.time() + float(sys.argv[1]); called = False
def act(t, a):
    r = requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": a}, timeout=10)
    print(t[-1], a, r.status_code, r.text[:70], flush=True); return r.status_code
try:
    while time.time() < end:
        vh = requests.get(f"{B}/rooms/{code}", headers=H(host), timeout=10).json()
        v = requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10).json()
        st = v.get("state") or {}
        if st.get("phase") == "game_over":
            print("GAME OVER", st.get("scores"), flush=True); break
        if st.get("phase") != "playing":
            time.sleep(0.8); continue
        p = st.get("pending")
        if p:
            time.sleep(3.5)
            if p["value"] == 3: act(host, "raise")
            elif p["value"] == 6: act(opp, "raise")
            elif p["value"] == 9: act(host, "raise")
            elif p["value"] == 12: act(opp, "accept")
            continue
        if st.get("turn") == oseat and not called:
            time.sleep(3); called = act(opp, "truco") == 200; continue
        turn = st.get("turn")
        tv = vh if turn == vh.get("my_seat") else v
        if (tv.get("state") or {}).get("my_hand") and (called or turn != oseat):
            time.sleep(1.2)
            requests.post(f"{B}/rooms/{code}/action", headers=H(host if tv is vh else opp), json={"action": "play", "card": tv["state"]["my_hand"][0]}, timeout=10)
        time.sleep(0.6)
finally:
    for t in (opp, host):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    for u, g in orig.items():
        db.users.update_one({"user_id": u}, {"$set": {"gender": g}} if g else {"$unset": {"gender": ""}})
    print("restored", flush=True); print("DONE", flush=True)

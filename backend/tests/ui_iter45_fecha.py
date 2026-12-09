# Iter45 helper: 2p truco, host test_token_7 (browser, m) vs test_token_8 (f). Scores forced to 10 for the opponent's team
# (Mongo, this test room only) -> opponent calls truco (closes the game: tv_fecha_f), host accepts via API (tv_podefechar_m).
# Usage: python ui_iter45_fecha.py SECONDS ; restores genders + leaves at the end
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
print("force scores", sc, db.rooms.update_one({"code": code}, {"$set": {"state.scores": sc}}).modified_count, flush=True)
print("CODE", code, flush=True)
GO = "/tmp/iter45_fecha_go"  # the browser creates this file once the table is open
while not os.path.exists(GO) and time.time() < time.time() + 60:
    requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10); time.sleep(0.8)
os.remove(GO)
end = time.time() + float(sys.argv[1]); called = False
try:
    while time.time() < end:
        vh = requests.get(f"{B}/rooms/{code}", headers=H(host), timeout=10).json()
        v = requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10).json()
        st = v.get("state") or {}
        if st.get("phase") == "game_over":
            print("GAME OVER", st.get("scores"), flush=True); break
        if st.get("phase") != "playing":
            time.sleep(0.8); continue
        if st.get("pending") and st["pending"]["by_team"] == oseat % 2:
            time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 3); r = requests.post(f"{B}/rooms/{code}/action", headers=H(host), json={"action": "accept"}, timeout=10)
            print("host accept", r.status_code, r.text[:60], flush=True); time.sleep(2); continue
        if st.get("turn") == oseat and not called and st.get("scores", [0, 0])[oseat % 2] == 10:
            time.sleep(4)
            r = requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "truco"}, timeout=10)
            print("opp truco", r.status_code, r.text[:60], flush=True); called = r.status_code == 200; continue
        turn = st.get("turn")
        if turn is not None and time.time() > 0:
            tv = vh if turn == vh.get("my_seat") else v
            if (tv.get("state") or {}).get("my_hand"):
                time.sleep(1.0)
                requests.post(f"{B}/rooms/{code}/action", headers=H(host if tv is vh else opp), json={"action": "play", "card": tv["state"]["my_hand"][0]}, timeout=10)
        time.sleep(0.6)
finally:
    for t in (opp, host):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    for u, g in orig.items():
        db.users.update_one({"user_id": u}, {"$set": {"gender": g}} if g else {"$unset": {"gender": ""}})
    print("restored", flush=True); print("DONE", flush=True)

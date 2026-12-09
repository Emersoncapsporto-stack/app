# Iter45 helper: 4p truco, tokens 1..4 all driven here (host test_token_1 = seat 0, watched in the browser).
# Genders: seat0 m, seat1 f, seat2 m, seat3 m -> seat 1 answers seat 2's calls, so the fallback (caller+1 = seat 3, m)
# differs from the real answerer (seat 1, f). Script per hand: h1 truco->6->9->run, h2 truco->accept, h3 truco->6->9(fecha)->accept.
# Usage: python ui_iter45_truco4_voice.py SECONDS  (writes /tmp/iter45_4p.json; restores genders + leaves at the end)
import os, sys, time, json, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
T = ["test_token_1", "test_token_2", "test_token_3", "test_token_4"]
uids = [f"user_test{i}" for i in range(1, 5)]
orig = {u: (db.users.find_one({"user_id": u}, {"_id": 0, "gender": 1}) or {}).get("gender") for u in uids}
print("orig genders", orig, flush=True)
for t in T:
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
for t, g in zip(T, "mfmm"):
    print("gender", t, g, requests.patch(f"{B}/me", headers=H(t), json={"gender": g}, timeout=10).status_code, flush=True)
code = requests.post(f"{B}/rooms", headers=H(T[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4}, timeout=15).json()["code"]
for t in T[1:]:
    requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
tok = {}
for t in T:
    tok[requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()["my_seat"]] = t
print("seats", tok, flush=True)
time.sleep(float(sys.argv[2]) if len(sys.argv) > 2 else 12)  # time for the browser to open the room
print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(T[0]), timeout=15).status_code, flush=True)
json.dump({"code": code, "seats": tok}, open("/tmp/iter45_4p.json", "w"))
print("CODE", code, flush=True)
log = []
act = lambda s, body: requests.post(f"{B}/rooms/{code}/action", headers=H(tok[s]), json=body, timeout=10)
end = time.time() + float(sys.argv[1])
try:
    while time.time() < end:
        vs = {s_: requests.get(f"{B}/rooms/{code}", headers=H(tok[s_]), timeout=10).json() for s_ in tok}  # keep every seat online
        v = vs[0]
        st = v.get("state") or {}
        if v.get("status") != "playing" or st.get("phase") == "game_over":
            if st.get("phase") == "game_over":
                print("GAME OVER", st.get("scores"), flush=True); break
            time.sleep(1); continue
        h = st.get("hand_no")
        p = st.get("pending")
        if st.get("onze_pending"):
            d = st.get("onze_decider")
            r = act(d, {"action": "onze_play"}); print("onze", d, r.status_code, flush=True); time.sleep(2); continue
        if p:
            time.sleep(2.0)
            if p["by_team"] == 0:  # seat 1 answers
                a = "raise" if (h % 2 == 1 and p["value"] == 3) else ("run" if (h == 1 and p["value"] == 9) else "accept")
                r = act(1, {"action": a})
            else:  # seat 2 answers
                a = "raise" if p["value"] == 6 else "accept"
                r = act(2, {"action": a})
            e = {"t": time.time(), "hand": h, "call_by": p["by_seat"], "value": p["value"], "ans": a, "status": r.status_code, "txt": r.text[:60] if r.status_code != 200 else ""}
            log.append(e); print("ANS", e, flush=True)
            time.sleep(2.5); continue
        turn = st.get("turn")
        if turn == 2 and st.get("value", 1) == 1 and not st.get("locked") and st.get("last_raise_team") is None and h <= 3:
            r = act(2, {"action": "truco"}); print("CALL truco seat2 hand", h, r.status_code, r.text[:80], flush=True); time.sleep(2.5); continue
        if turn is not None:
            mv = vs[turn]["state"].get("my_hand") or []
            if mv:
                time.sleep(0.8)
                act(turn, {"action": "play", "card": mv[0]})
        time.sleep(0.6)
except Exception as ex:
    print("ERR", ex, flush=True)
finally:
    json.dump({"code": code, "seats": tok, "log": log}, open("/tmp/iter45_4p.json", "w"))
    for t in T:
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    for u, g in orig.items():
        db.users.update_one({"user_id": u}, {"$set": {"gender": g}} if g else {"$unset": {"gender": ""}})
    print("restored", {u: (db.users.find_one({"user_id": u}, {"_id": 0, "gender": 1}) or {}).get("gender") for u in uids}, flush=True)
    print("DONE", flush=True)

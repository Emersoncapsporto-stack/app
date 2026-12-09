# Iter42 helper: truco 2p, host test_token_7 (m) vs test_token_8 (opponent bot driven here).
# Opponent: calls truco on its turn when hand value is 1; answers my calls: accept on odd hands, run on even hands.
# Usage: python ui_iter42_truco_voice.py SECONDS ; writes /tmp/iter42_truco.json {"code":...}
import sys, time, json, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
host, opp = "test_token_7", "test_token_8"
OPP_CALLS = len(sys.argv) > 2 and sys.argv[2] == "calls"
r = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15)
code = r.json()["code"]
requests.post(f"{B}/rooms/{code}/join", headers=H(opp), json={}, timeout=15)
requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15)
json.dump({"code": code}, open("/tmp/iter42_truco.json", "w"))
print("CODE", code, flush=True)
end = time.time() + float(sys.argv[1])
while time.time() < end:
    try:
        requests.get(f"{B}/rooms/{code}", headers=H(host), timeout=10)  # keep host seen
        v = requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10).json()
        st = v.get("state") or {}
        me = v.get("my_seat")
        if v.get("status") != "playing":
            time.sleep(1); continue
        if st.get("onze_pending") and st.get("onze_decider") == me:
            requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "onze_play"}, timeout=10)
        elif st.get("pending") and st["pending"].get("by_team") != me % 2:
            time.sleep(2.5); act = "accept" if st.get("hand_no", 0) % 2 else "run"
            print("answer", act, st.get("hand_no"), flush=True)
            requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": act}, timeout=10)
        elif st.get("turn") == me and st.get("my_hand") and not st.get("pending"):
            if OPP_CALLS and st.get("value", 1) == 1 and st.get("last_raise_team") is None:
                time.sleep(1.5)
                rr = requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "truco"}, timeout=10)
                print("opp truco", rr.status_code, flush=True)
            else:
                requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "play", "card": st["my_hand"][0]}, timeout=10)
    except Exception as e:
        print("ERR", e, flush=True)
    time.sleep(0.8)
for t in (opp, host):
    requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
print("DONE", flush=True)

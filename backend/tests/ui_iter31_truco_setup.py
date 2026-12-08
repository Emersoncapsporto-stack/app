# Iter31 UI helper: truco room hosted by test_token_7 with test_token_8 opponent auto-playing (play first card / accept).
# Usage: python ui_iter31_truco_setup.py SECONDS ; prints "CODE <code>"
import sys, time, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
host, opp = "test_token_7", "test_token_8"
r = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15)
print("create", r.status_code, r.text[:120], flush=True)
code = r.json()["code"]
print("join", requests.post(f"{B}/rooms/{code}/join", headers=H(opp), json={}, timeout=15).status_code, flush=True)
print("start", requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15).status_code, flush=True)
print("CODE", code, flush=True)
end = time.time() + float(sys.argv[1])
while time.time() < end:
    try:
        v = requests.get(f"{B}/rooms/{code}", headers=H(opp), timeout=10).json()
        st = v.get("state") or {}
        if st.get("onze_pending") and st.get("onze_decider") == v.get("my_seat"):
            requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "onze_play"}, timeout=10)
        elif st.get("pending") and st["pending"].get("to") == v.get("my_seat"):
            requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "accept"}, timeout=10)
        elif st.get("turn") == v.get("my_seat") and st.get("my_hand"):
            requests.post(f"{B}/rooms/{code}/action", headers=H(opp), json={"action": "play", "card": st["my_hand"][0]}, timeout=10)
    except Exception as e:
        print("ERR", e, flush=True)
    time.sleep(0.8)
for t in (opp, host):
    requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
print("DONE", flush=True)

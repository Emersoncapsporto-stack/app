# Iter34 UI helper: 9-seat poker room hosted by test_token_8; tokens 9,10,11 join, then the hero test_token_7 joins
# last (seat 4) so an opponent sits on the bottom-right corner slot. Bots check/call for SECONDS. Usage: python ui_iter34_poker9_setup.py SECONDS
import sys, time, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
dur = float(sys.argv[1])
host, hero = "test_token_8", "test_token_7"
bots = [host, "test_token_9", "test_token_10", "test_token_11"]
r = requests.post(f"{B}/rooms", headers=H(host), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 9, "buy_in": 100}, timeout=15)
r.raise_for_status()
code = r.json()["code"]
for t in bots[1:] + [hero]:
    j = requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={"buy_in": 100}, timeout=15)
    print("join", t, j.status_code, j.text[:80], flush=True)
s = requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15)
print("start", s.status_code, s.text[:80], flush=True)
print("CODE", code, flush=True)
end = time.time() + dur
while time.time() < end:
    for t in bots:
        try:
            v = requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()
            st = v.get("state") or {}
            if st.get("phase") == "playing" and st.get("turn") == v.get("my_seat"):
                me = st.get("me") or {}
                requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": "call" if me.get("to_call", 0) > 0 else "check", "amount": 0}, timeout=10)
        except Exception as e:
            print("ERR", e, flush=True)
    time.sleep(0.8)
for t in bots + [hero]:
    try:
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    except Exception:
        pass
print("DONE", flush=True)

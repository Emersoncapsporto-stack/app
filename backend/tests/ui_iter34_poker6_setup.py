# Iter34 UI helper (6p, adds test_token_12): creates poker cash room (players=N) hosted by test_token_7, joins extra tokens, starts, and keeps
# the extra players alive (check/call) for SECONDS. Usage: python ui_iter31_landscape_setup.py PLAYERS NJOIN SECONDS
# Prints "CODE <code>" first. Extra players: test_token_8,9,10,11
import sys, time, requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
players, njoin, dur = int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3])
host = "test_token_7"
others = ["test_token_8", "test_token_9", "test_token_10", "test_token_11", "test_token_12"][:njoin]
r = requests.post(f"{B}/rooms", headers=H(host), json={"game": "poker", "variant": "holdem", "stake": 2, "players": players, "buy_in": 100}, timeout=15)
r.raise_for_status()
code = r.json()["code"]
for t in others:
    j = requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={"buy_in": 100}, timeout=15)
    print("join", t, j.status_code, j.text[:100], flush=True)
s = requests.post(f"{B}/rooms/{code}/start", headers=H(host), timeout=15)
print("start", s.status_code, s.text[:100], flush=True)
print("CODE", code, flush=True)
end = time.time() + dur
while time.time() < end:
    for t in others:
        try:
            v = requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()
            st = v.get("state") or {}
            if st.get("phase") == "playing" and st.get("turn") == v.get("my_seat"):
                me = st.get("me") or {}
                a = "call" if me.get("to_call", 0) > 0 else "check"
                requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": a, "amount": 0}, timeout=10)
        except Exception as e:
            print("ERR", e, flush=True)
    time.sleep(0.8)
# leave cleanly
for t in others + [host]:
    try:
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
    except Exception:
        pass
print("DONE", flush=True)

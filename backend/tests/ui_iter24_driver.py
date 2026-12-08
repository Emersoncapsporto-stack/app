# Iteration 24 poker UI driver: threaded polling (keeps all seats alive incl. hero user 1); bots check/call, user 2 bets the flop
# usage: python ui_iter24_driver.py <N players> <seats> <secs>
import sys, time, threading, requests
B = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0] + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
N, SEATS, DUR = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
for i in range(1, N + 1):
    for r in requests.get(B + "/rooms/mine", headers=H[i], timeout=10).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H[i], timeout=10)
room = requests.post(B + "/rooms", headers=H[1], json={"game": "poker", "variant": "holdem", "stake": 10, "players": SEATS, "buy_in": 200}, timeout=10).json()
code = room["code"]
open("/tmp/ui24_code", "w").write(code)
print("code", code, flush=True)
for i in range(2, N + 1):
    j = requests.post(B + f"/rooms/{code}/join", headers=H[i], json={"buy_in": 200}, timeout=10)
    print("join", i, j.status_code, flush=True)
print("start", requests.post(B + f"/rooms/{code}/start", headers=H[1], timeout=10).status_code, flush=True)
uid2i = {f"user_test{i}": i for i in range(1, 13)}
t0 = time.time()
stop = False


def poll(i):
    S = requests.Session()
    S.mount('https://', requests.adapters.HTTPAdapter(max_retries=3))
    while not stop:
        try:
            v = S.get(B + f"/rooms/{code}", headers=H[i], timeout=8).json()
            st = v.get("state") or {}
            if i != 1 and st.get("phase") == "playing" and st.get("turn") is not None and v["seats"][st["turn"]] and uid2i.get(v["seats"][st["turn"]]["user_id"]) == i:
                a = "raise" if (st.get("street") == "flop" and st.get("current_bet", 0) == 0 and i == 2) else "check"
                r = S.post(B + f"/rooms/{code}/action", headers=H[i], json={"action": a, "amount": (st.get("bb") or 10) * 2}, timeout=8)
                if r.status_code != 200:
                    S.post(B + f"/rooms/{code}/action", headers=H[i], json={"action": "call"}, timeout=8)
        except Exception as e:
            print("poll err", i, e, flush=True)
        time.sleep(1.0)


ts = [threading.Thread(target=poll, args=(i,), daemon=True) for i in range(1, N + 1)]
[t.start() for t in ts]
time.sleep(DUR)
stop = True
time.sleep(1.5)
for i in range(1, N + 1):
    requests.post(B + f"/rooms/{code}/leave", headers=H[i], timeout=10)
print("done", flush=True)

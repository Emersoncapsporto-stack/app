import sys, time, requests
B = [l.split("=",1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0] + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
N = int(sys.argv[1]); MICRO = sys.argv[2] if sys.argv[2] != "none" else None; DUR = int(sys.argv[3])
SEATS = int(sys.argv[4]) if len(sys.argv) > 4 else 9
for i in range(1, N + 1):
    for r in requests.get(B + "/rooms/mine", headers=H[i]).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H[i])
body = {"game": "poker", "variant": "holdem", "stake": 10, "players": SEATS, "buy_in": 200}
if MICRO:
    body.update({"micro": MICRO, "buy_in": 1.5})
room = requests.post(B + "/rooms", headers=H[1], json=body).json()
code = room["code"]
open("/tmp/ui21_code", "w").write(code)
print("code", code, room.get("cents"), flush=True)
for i in range(2, N + 1):
    j = requests.post(B + f"/rooms/{code}/join", headers=H[i], json={"buy_in": 2.37 if MICRO else 200})
    print("join", i, j.status_code, j.text[:100] if j.status_code != 200 else "", flush=True)
print("start", requests.post(B + f"/rooms/{code}/start", headers=H[1]).status_code, flush=True)
uid2i = {f"user_test{i}": i for i in range(1, 13)}
t0 = time.time()
while time.time() - t0 < DUR:
    for i in range(1, N + 1):
        v = requests.get(B + f"/rooms/{code}", headers=H[i]).json()
    st = v.get("state") or {}
    if st.get("phase") == "playing" and st.get("turn") is not None:
        who = uid2i.get(v["seats"][st["turn"]]["user_id"])
        if who and who != 1:
            a = "raise" if (st.get("street") == "flop" and st.get("current_bet", 0) == 0 and who == 2) else "check"
            r = requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": a, "amount": (st.get("bb") or 2) * 2})
            if r.status_code != 200:
                requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": "call"})
    time.sleep(0.7)
for i in range(1, N + 1):
    requests.post(B + f"/rooms/{code}/leave", headers=H[i])
print("done", flush=True)

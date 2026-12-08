"""Rake smoke test: 1% of truco match pot and of poker cash pots goes to the promoter."""
import time

import requests

B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (1, 2)}
P = {"Authorization": "Bearer test_token_promoter"}


def bal(h):
    return requests.get(B + "/auth/me", headers=h).json()["balance"]


for i in (1, 2):
    uid = requests.get(B + "/auth/me", headers=H[i]).json()["user_id"]
    requests.post(B + "/promoter/adjust", headers=P, json={"user_id": uid, "amount": 3000, "type": "credit", "note": "TEST rake"})

# truco: forfeit -> winner gets pot minus 1%
p0, a0 = bal(P), bal(H[1])
room = requests.post(B + "/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 100, "players": 2}).json()
code = room["code"]
requests.post(B + f"/rooms/{code}/join", headers=H[2], json={})
print("start", requests.post(B + f"/rooms/{code}/start", headers=H[1]).status_code)
requests.post(B + f"/rooms/{code}/leave", headers=H[2])
print("truco winner delta", bal(H[1]) - a0, "(expect +98)", "promoter delta", bal(P) - p0, "(expect +2)")

# poker: all-in + call -> rake 1% of 2000 = 20
p0 = bal(P)
room = requests.post(B + "/rooms", headers=H[1], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 2, "buy_in": 1000}).json()
code = room["code"]
requests.post(B + f"/rooms/{code}/join", headers=H[2], json={"buy_in": 1000})
requests.post(B + f"/rooms/{code}/start", headers=H[1])
for _ in range(6):
    r = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
    st = r["state"]
    if st.get("phase") != "playing":
        break
    who = 1 if r["seats"][st["turn"]]["user_id"] == "user_test1" else 2
    act = "allin" if st.get("to_call", 0) == 0 or True else "call"
    res = requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": "allin"})
    if res.status_code != 200:
        requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": "call"})
r = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
print("poker phase", r["state"].get("phase"), "rake", r["state"].get("rake"), "results", r["state"].get("results"))
print("stacks", [s["stack"] for s in r["seats"]], "sum", sum(s["stack"] for s in r["seats"]), "(expect 1980)")
print("promoter delta", bal(P) - p0, "(expect +20)")
for i in (1, 2):
    requests.post(B + f"/rooms/{code}/leave", headers=H[i])

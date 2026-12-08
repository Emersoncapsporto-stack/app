"""Debug: tinfo presence in tournament room view right after start (3 players, default 9 seats)."""
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (1, 2, 3)}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P = P | {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
t = requests.post(B + "/tournaments", headers=P, json={"name": "TEST_dbg", "game": "poker", "variant": "holdem", "max_players": 3,
                                                     "entry_fee": 0, "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 2}).json()
for i in (1, 2, 3):
    requests.post(B + f"/tournaments/{t['tid']}/register", headers=H[i])
r = requests.post(B + f"/tournaments/{t['tid']}/start", headers=P).json()
code = r["room_code"]
v = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
print("start resp room_code", code, "view keys", sorted(v.keys()))
print("tinfo", v.get("tinfo"), "tournament", v.get("tournament"))
print("TID", t["tid"])

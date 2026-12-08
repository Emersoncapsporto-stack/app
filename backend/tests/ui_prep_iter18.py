"""UI prep iter18: running MTT (9 players, 4/table) + truco 1x1 room (users 1 & 2). Prints ids."""
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P = P | {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
for i in range(1, 10):
    requests.post(B + "/promoter/adjust", headers=P, json={"user_id": f"user_test{i}", "amount": 20, "type": "credit"})
t = requests.post(B + "/tournaments", headers=P, json={
    "name": "TEST_UI_LIVE_MTT", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 4,
    "entry_fee": 10, "prize_split": [60, 40], "starting_stack": 5000, "big_blind": 20, "hands_per_level": 50}).json()
tid = t["tid"]
for i in range(1, 10):
    requests.post(B + f"/tournaments/{tid}/register", headers=H[i])
print("start", requests.post(B + f"/tournaments/{tid}/start", headers=P).status_code)
t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
print("TID", tid, "my_room(user1)", t.get("my_room"), "tables", [x["code"] for x in t["live"]["tables"]])

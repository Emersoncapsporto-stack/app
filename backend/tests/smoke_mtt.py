"""Multi-table tournament smoke: 11 players, 4 seats/table -> 3 tables, balancing/breaking to final table."""
import time
import requests

B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P = P | {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
for i in range(1, 12):
    requests.post(B + "/promoter/adjust", headers=P, json={"user_id": f"user_test{i}", "amount": 200, "type": "credit"})
t = requests.post(B + "/tournaments", headers=P, json={
    "name": "MTT teste", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 4,
    "entry_fee": 10, "prize_split": [50, 30, 20], "starting_stack": 300, "big_blind": 20, "hands_per_level": 3}).json()
print("create", t.get("tid"), t.get("detail"))
tid = t["tid"]
for i in range(1, 12):
    r = requests.post(B + f"/tournaments/{tid}/register", headers=H[i])
    assert r.status_code == 200, r.text
t = requests.post(B + f"/tournaments/{tid}/start", headers=P).json()
print("start", t.get("status"), t.get("detail"))
uid2i = {f"user_test{i}": i for i in range(1, 13)}
last = None
for step in range(900):
    t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
    live = t["live"]
    sig = (live["active_tables"], live["remaining"], tuple(x["players"] for x in live["tables"]), live["queue"])
    if sig != last:
        print("tables", live["active_tables"], "rem", live["remaining"], [x["players"] for x in live["tables"]],
              "queue", live["queue"], "avg", live["avg_stack"], "lvl", live["level"], live["bb"])
        last = sig
    if t["status"] == "finished":
        print("FINISHED", [(r["place"], r["name"], r["prize"]) for r in t["results"]], "pool", t["prize_pool"])
        break
    for tb in live["tables"]:
        v = requests.get(B + f"/rooms/{tb['code']}", headers=H[1]).json()
        st = v["state"]
        assert sum(1 for s in v["seats"] if s) <= 4
        if st.get("phase") == "playing" and st.get("turn") is not None:
            u = v["seats"][st["turn"]]["user_id"]
            requests.post(B + f"/rooms/{tb['code']}/action", headers=H[uid2i[u]], json={"action": "allin"})
    time.sleep(0.4)
# chip conservation
t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
print("places", len(t["places"]), "players", len(t["players"]))

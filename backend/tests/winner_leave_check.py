"""Manual check: 2-player poker tournament, winner of the deciding hand leaves within 5s (hand_over).
Also checks hands_to_next on the first hand."""
import time
import requests
from dotenv import dotenv_values

API = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}


def r(m, path, i, **kw):
    res = getattr(requests, m)(API + path, headers=H[i], timeout=20, **kw)
    return res.status_code, res.json()


_, t = r("post", "/tournaments", "p", json={
    "name": "TEST_winner_leave", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 10,
    "prize_split": [100], "starting_stack": 400, "big_blind": 20, "hands_per_level": 5})
tid = t["tid"]
for i in (1, 2):
    r("post", f"/tournaments/{tid}/register", i)
_, t = r("post", f"/tournaments/{tid}/start", "p")
code = t["room_code"]
_, v = r("get", f"/rooms/{code}", 1)
print("first hand: hand_no", v["state"].get("hand_no"), "tinfo hands_to_next", v.get("tinfo", {}).get("hands_to_next"),
      "level", v.get("tinfo", {}).get("level"))
for _ in range(10):
    _, v = r("get", f"/rooms/{code}", 1)
    if v["state"]["phase"] != "playing" or v["state"]["turn"] is None:
        break
    who = int(v["seats"][v["state"]["turn"]]["user_id"][-1])
    r("post", f"/rooms/{code}/action", who, json={"action": "allin"})
time.sleep(1)
_, v = r("get", f"/rooms/{code}", 1)
print("phase", v["state"]["phase"], [(s["name"], s["stack"]) for s in v["seats"]])
stacks = {int(s["user_id"][-1]): s["stack"] for s in v["seats"]}
if all(stacks.values()):
    print("split pot / no bust - rerun")
else:
    winner = max(stacks, key=stacks.get)
    print("winner is tester", winner, "-> leaving immediately")
    print("leave", r("post", f"/rooms/{code}/leave", winner))
    time.sleep(12)
    _, tt = r("get", f"/tournaments/{tid}", 1)
    print("final", tt["status"], tt["results"])
    first = [x for x in tt["results"] if x["place"] == 1]
    print("PASS" if first and first[0]["user_id"] == f"user_test{winner}" else "FAIL: champion is not the hand winner")

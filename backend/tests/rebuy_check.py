"""Manual check: poker tournament rebuy positive path + rebuy while all-in mid-hand."""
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
    "name": "TEST_rebuy", "game": "poker", "variant": "holdem", "max_players": 3, "entry_fee": 10, "prize_split": [100],
    "starting_stack": 400, "big_blind": 20, "hands_per_level": 10, "rebuy_enabled": True, "rebuy_fee": 10,
    "rebuy_stack": 400, "rebuy_levels": 2, "max_rebuys": 2})
tid = t["tid"]
for i in (1, 2, 3):
    r("post", f"/tournaments/{tid}/register", i)
_, t = r("post", f"/tournaments/{tid}/start", "p")
code = t["room_code"]
uid2i = lambda u: int(u[-1])
_, v = r("get", f"/rooms/{code}", 1)
turn = v["state"]["turn"]
first = uid2i(v["seats"][turn]["user_id"])
c, res = r("post", f"/rooms/{code}/action", first, json={"action": "allin"})
print("first allin", c, res.get("detail"))
_, v = r("get", f"/rooms/{code}", 1)
print("phase after first allin:", v["state"]["phase"], "turn", v["state"]["turn"])
c, res = r("post", f"/rooms/{code}/rebuy", first)
print("REBUY WHILE ALL-IN MID-HAND:", c, res.get("detail"), "pending", [s["pending_add"] for s in res.get("seats", [])] if c == 200 else "")
# finish hand: everyone else all-in
for _ in range(10):
    _, v = r("get", f"/rooms/{code}", 1)
    if v["state"]["phase"] != "playing" or v["state"]["turn"] is None:
        break
    who = uid2i(v["seats"][v["state"]["turn"]]["user_id"])
    r("post", f"/rooms/{code}/action", who, json={"action": "allin"})
_, v = r("get", f"/rooms/{code}", 1)
print("after hand stacks:", [(s["name"], s["stack"], s["pending_add"], s["rebuys"]) for s in v["seats"]])
busted = [uid2i(s["user_id"]) for s in v["seats"] if s["stack"] == 0 and s["pending_add"] == 0]
for b in busted:
    c, res = r("post", f"/rooms/{code}/rebuy", b)
    print("rebuy busted", b, c, res.get("detail"))
time.sleep(8)
_, v = r("get", f"/rooms/{code}", 1)
print("next hand:", v["state"]["phase"], v["state"].get("hand_no"), [(s["stack"], s["out"], s["rebuys"]) for s in v["seats"]])
_, tt = r("get", f"/tournaments/{tid}", 1)
print("pool", tt["prize_pool"], "status", tt["status"])
for i in (1, 2, 3):
    r("post", f"/rooms/{code}/leave", i)
time.sleep(12)
_, tt = r("get", f"/tournaments/{tid}", 1)
print("final", tt["status"], tt["results"])

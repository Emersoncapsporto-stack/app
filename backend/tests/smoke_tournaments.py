"""Tournament smoke test: poker (rebuy/addon) and truco 1x1 bracket."""
import time

import requests

B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}


def r(m, path, i, **kw):
    res = getattr(requests, m)(B + path, headers=H[i], **kw)
    return res.status_code, res.json()


print("old promoter blocked:", r("get", "/promoter/users", 1)[0])
print("real promoter ok:", r("get", "/promoter/users", "p")[0])
for i in range(1, 5):
    r("post", "/promoter/adjust", "p", json={"user_id": f"user_test{i}", "amount": 2000, "type": "credit"})

# POKER tournament
s, t = r("post", "/tournaments", "p", json={
    "name": "Poker Sexta", "game": "poker", "variant": "holdem", "max_players": 3, "entry_fee": 100, "bonus": 50,
    "prize_split": [70, 30], "starting_stack": 400, "big_blind": 40, "hands_per_level": 2,
    "rebuy_enabled": True, "rebuy_fee": 100, "rebuy_stack": 400, "rebuy_levels": 2, "addon_enabled": True,
    "addon_fee": 50, "addon_stack": 200})
print("create poker t", s, t.get("detail"))
tid = t["tid"]
print("player cannot create:", r("post", "/tournaments", 2, json={**{"name": "x1", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 0, "prize_split": [100]}})[0])
for i in (1, 2, 3):
    print("reg", r("post", f"/tournaments/{tid}/register", i)[0])
s, t = r("post", f"/tournaments/{tid}/start", "p")
print("start", s, t["status"], "pool", t["prize_pool"])
code = t["room_code"]
seats = {i: int(s["user_id"][-1]) for i, s in enumerate(r("get", f"/rooms/{code}", 1)[1]["seats"])}
print("addon", r("post", f"/rooms/{code}/addon", seats[0])[0])
rebuys = 0
for step in range(400):
    _, v = r("get", f"/rooms/{code}", 1)
    st = v["state"]
    if v["status"] == "finished":
        print("poker tourney finished")
        break
    for i, s in enumerate(v["seats"]):
        if s["stack"] == 0 and not s["out"] and s["pending_add"] == 0 and v["tinfo"]["rebuy_open"] and rebuys < 2:
            c, res = r("post", f"/rooms/{code}/rebuy", seats[i])
            print("rebuy", c, res.get("detail"))
            rebuys += 1
    if st.get("phase") != "playing" or st.get("turn") is None:
        time.sleep(1)
        continue
    u = seats[st["turn"]]
    _, mv = r("get", f"/rooms/{code}", u)
    me = mv["state"].get("me")
    if not me:
        continue
    r("post", f"/rooms/{code}/action", u, json={"action": "allin"})
_, t = r("get", f"/tournaments/{tid}", 1)
print("poker results", t["status"], t["prize_pool"], t["results"])

# TRUCO tournament 1x1 with 3 players (1 bye)
s, t = r("post", "/tournaments", "p", json={"name": "Truco Domingo", "game": "truco", "variant": "mineiro",
                                             "team_size": 1, "max_players": 4, "entry_fee": 10, "prize_split": [100]})
tid = t["tid"]
for i in (1, 2, 3):
    r("post", f"/tournaments/{tid}/register", i)
s, t = r("post", f"/tournaments/{tid}/start", "p")
print("truco start", s, [[m["units"], m["winner"], m["room"]] for m in t["bracket"][0]])
for rnd in range(3):
    _, t = r("get", f"/tournaments/{tid}", 1)
    if t["status"] == "finished":
        break
    for m in t["bracket"][-1]:
        if m["winner"] is None and m["room"]:
            # first seated player abandons -> other wins
            _, v = r("get", f"/rooms/{m['room']}", 1)
            loser = int(v["seats"][0]["user_id"][-1])
            print("leave", r("post", f"/rooms/{m['room']}/leave", loser)[0])
_, t = r("get", f"/tournaments/{tid}", 1)
print("truco results", t["status"], t["results"], len(t["bracket"]))

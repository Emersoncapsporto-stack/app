"""Quick end-to-end smoke test of the game engines via HTTP."""
import requests

B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}


def r(m, path, i, **kw):
    res = getattr(requests, m)(B + path, headers=H[i], **kw)
    return res.status_code, res.json()


print(r("get", "/auth/me", 1))
for i in range(1, 5):
    print(r("post", "/promoter/adjust", 1, json={"user_id": f"user_test{i}", "amount": 5000, "type": "credit"})[0])
print("non-promoter adjust ->", r("post", "/promoter/adjust", 2, json={"user_id": "user_test2", "amount": 5, "type": "credit"})[0])

# TRUCO 4 players
s, room = r("post", "/rooms", 1, json={"game": "truco", "variant": "paulista", "stake": 100, "players": 4})
code = room["code"]
for i in (2, 3, 4):
    assert r("post", f"/rooms/{code}/join", i, json={})[0] == 200
print("start", r("post", f"/rooms/{code}/start", 1)[0])
seat_user = {}
_, v = r("get", f"/rooms/{code}", 1)
for idx, s in enumerate(v["seats"]):
    seat_user[idx] = int(s["user_id"][-1])
hands = 0
for step in range(400):
    _, v = r("get", f"/rooms/{code}", 1)
    st = v["state"]
    if st["phase"] == "game_over":
        print("truco game over", st["scores"], "winner", st["winner_team"])
        break
    if st["phase"] == "hand_over":
        # force next hand by rewinding ended_at isn't possible via API; poll
        import time
        time.sleep(3.2)
        continue
    if st["pending"]:
        responder = next(s for s in range(4) if s % 2 != st["pending"]["by_team"])
        print("pending", r("post", f"/rooms/{code}/action", seat_user[responder], json={"action": "accept"})[0])
        continue
    u = seat_user[st["turn"]]
    _, mv = r("get", f"/rooms/{code}", u)
    if step == 1:
        print("truco call", r("post", f"/rooms/{code}/action", u, json={"action": "truco"})[0])
        continue
    card = mv["state"]["my_hand"][0]
    code_, res = r("post", f"/rooms/{code}/action", u, json={"action": "play", "card": card})
    assert code_ == 200, res
    if step > 60:
        break
print("other hands hidden:", "hands" not in v["state"], v["state"]["hand_counts"])

# POKER 3 players
s, pr = r("post", "/rooms", 1, json={"game": "poker", "variant": "holdem", "stake": 10, "players": 6, "buy_in": 1000})
pc = pr["code"]
for i in (2, 3):
    print("join poker", r("post", f"/rooms/{pc}/join", i, json={"buy_in": 1000})[0])
print("start poker", r("post", f"/rooms/{pc}/start", 1)[0])
seats = {i: int(s["user_id"][-1]) for i, s in enumerate(r("get", f"/rooms/{pc}", 1)[1]["seats"]) if s}
for step in range(40):
    _, v = r("get", f"/rooms/{pc}", 1)
    st = v["state"]
    if st["phase"] != "playing":
        print("poker result", st.get("results"), [s and s["stack"] for s in v["seats"]])
        break
    u = seats[st["turn"]]
    _, mv = r("get", f"/rooms/{pc}", u)
    me = mv["state"]["me"]
    act = "call" if me["to_call"] > 0 else "check"
    if step == 0:
        res = r("post", f"/rooms/{pc}/action", u, json={"action": "raise", "amount": me["min_raise_to"]})
    else:
        res = r("post", f"/rooms/{pc}/action", u, json={"action": act})
    assert res[0] == 200, res
others_hidden = [p["hole"] for s, p in r("get", f"/rooms/{pc}", 2)[1]["state"]["players"].items()]
print("view from 2:", others_hidden)
print("leave", r("post", f"/rooms/{pc}/leave", 3), r("get", "/auth/me", 3)[1]["balance"])
print("wallet", r("get", "/wallet/transactions", 2)[1]["balance"])

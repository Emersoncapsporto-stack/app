"""Micro-stakes 0.01/0.02 cash: buy-in 1.50, centavos exact, rake in centavos, cashout back to wallet."""
import requests
B = "http://localhost:8001/api"
H1 = {"Authorization": "Bearer test_token_3"}; H2 = {"Authorization": "Bearer test_token_4"}
bal = lambda h: requests.get(B + "/auth/me", headers=h).json()["balance"]
b1, b2 = bal(H1), bal(H2)
r = requests.post(B + "/rooms", headers=H1, json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6, "micro": "0.01/0.02", "buy_in": 1.5})
v = r.json(); print("create", r.status_code, v.get("detail"), v.get("cents"), v.get("stake"), v.get("min_buy_in"), v.get("max_buy_in"))
code = v["code"]
r = requests.post(B + "/rooms", headers=H1, json={"game": "poker", "variant": "holdem", "stake": 1, "micro": "0.01/0.02", "buy_in": 0.5}); print("too low", r.status_code, r.json().get("detail"))
print("join", requests.post(B + f"/rooms/{code}/join", headers=H2, json={"buy_in": 2.37}).status_code)
print("start", requests.post(B + f"/rooms/{code}/start", headers=H1).status_code)
print("after buyin", round(b1 - bal(H1), 2), round(b2 - bal(H2), 2))
for _ in range(20):
    v = requests.get(B + f"/rooms/{code}", headers=H1).json(); st = v["state"]
    if st.get("phase") != "playing": break
    h = H1 if v["seats"][st["turn"]]["user_id"] == "user_test3" else H2
    requests.post(B + f"/rooms/{code}/action", headers=h, json={"action": "allin"})
v = requests.get(B + f"/rooms/{code}", headers=H1).json()
print("stacks", [s and s["stack"] for s in v["seats"]], "results", v["state"].get("results"))
for h in (H1, H2):
    requests.post(B + f"/rooms/{code}/leave", headers=h)
n1, n2 = bal(H1), bal(H2)
print("net change", round(n1 - b1, 2), round(n2 - b2, 2), "sum", round(n1 + n2 - b1 - b2, 2))

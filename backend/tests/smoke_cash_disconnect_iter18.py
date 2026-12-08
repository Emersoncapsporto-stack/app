"""Cash poker disconnect: user 6 stops polling -> after >8s folds/stands up, stack back to wallet, you_disconnected flag."""
import time
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (5, 6)}
bal = lambda i: requests.get(B + "/auth/me", headers=H[i]).json()["balance"]
r = requests.post(B + "/rooms", headers=H[5], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 4}).json()
code = r.get("code")
print("create", code, r.get("detail"))
b6 = bal(6)
j = requests.post(B + f"/rooms/{code}/join", headers=H[6], json={"buy_in": 200})
print("join", j.status_code, j.text[:120])
requests.get(B + f"/rooms/{code}", headers=H[6])  # user 6 seen once
s = requests.post(B + f"/rooms/{code}/start", headers=H[5])
print("start", s.status_code, s.text[:100])
b6_seated = bal(6)
print("bal6 before", b6, "after buy-in", b6_seated)
t0 = time.time()
gone = None
while time.time() - t0 < 30:
    v = requests.get(B + f"/rooms/{code}", headers=H[5]).json()
    if not any(x and x["user_id"] == "user_test6" for x in v["seats"]):
        gone = time.time() - t0
        break
    time.sleep(1)
print("user6 stood up after", gone)
v6 = requests.get(B + f"/rooms/{code}", headers=H[6]).json()
print("you_disconnected", v6.get("you_disconnected"), "my_seat", v6.get("my_seat"))
print("bal6 now", bal(6), "(lost blind at most 10)")
print("leave5", requests.post(B + f"/rooms/{code}/leave", headers=H[5]).status_code)

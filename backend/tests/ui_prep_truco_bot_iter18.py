"""UI prep iter18: truco 1x1 room for users 10 (browser) and 11 (idle). Prints room code."""
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (10, 11)}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P = P | {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
for i in (10, 11):
    requests.post(B + "/promoter/adjust", headers=P, json={"user_id": f"user_test{i}", "amount": 10, "type": "credit"})
code = requests.post(B + "/rooms", headers=H[10], json={"game": "truco", "variant": "paulista", "stake": 5, "players": 2}).json()["code"]
print("join", requests.post(B + f"/rooms/{code}/join", headers=H[11], json={}).status_code)
print("start", requests.post(B + f"/rooms/{code}/start", headers=H[10]).status_code)
print("CODE", code)

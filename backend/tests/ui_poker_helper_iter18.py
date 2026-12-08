"""Background helper: user 8 creates cash poker room, waits for user 7 (browser) to join, starts, and check/calls for 90s."""
import sys
import time
import requests
B = "http://localhost:8001/api"
H8 = {"Authorization": "Bearer test_token_8"}
H7 = {"Authorization": "Bearer test_token_7"}
code = requests.post(B + "/rooms", headers=H8, json={"game": "poker", "variant": "holdem", "stake": 10, "players": 2}).json()["code"]
print("CODE", code, flush=True)
requests.post(B + f"/rooms/{code}/join", headers=H7, json={"buy_in": 200})
requests.post(B + f"/rooms/{code}/start", headers=H8)
t0 = time.time()
while time.time() - t0 < float(sys.argv[1] if len(sys.argv) > 1 else 90):
    v = requests.get(B + f"/rooms/{code}", headers=H8).json()
    st = v.get("state") or {}
    if st.get("phase") == "playing" and st.get("turn") == v.get("my_seat"):
        a = requests.post(B + f"/rooms/{code}/action", headers=H8, json={"action": "check"})
        if a.status_code != 200:
            requests.post(B + f"/rooms/{code}/action", headers=H8, json={"action": "call"})
    time.sleep(0.7)
requests.post(B + f"/rooms/{code}/leave", headers=H8)
requests.post(B + f"/rooms/{code}/leave", headers=H7)
print("done", flush=True)

# debug: integer cash hand rake (iteration 21)
import time, requests
from test_iter21_micro_stakes import B, H, PB, me, leave_all
leave_all(3); leave_all(4)
t = time.time()
r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 2, "buy_in": 300})
print("create", r.status_code, r.text[:200] if r.status_code != 200 else "", time.time() - t)
code = r.json()["code"]
r = requests.post(B + f"/rooms/{code}/join", headers=H[4], json={"buy_in": 250}); print("join", r.status_code, r.text[:200] if r.status_code != 200 else "")
r = requests.post(B + f"/rooms/{code}/start", headers=H[3]); print("start", r.status_code, r.text[:200] if r.status_code != 200 else "")
for _ in range(30):
    v = requests.get(B + f"/rooms/{code}", headers=H[3]).json()
    st = v["state"]
    print(st.get("phase"), st.get("turn"), st.get("hand_no"), st.get("rake"), [s and s["stack"] for s in v["seats"]], st.get("results"))
    if st.get("phase") != "playing":
        break
    h = H[3] if v["seats"][st["turn"]]["user_id"] == "user_test3" else H[4]
    a = requests.post(B + f"/rooms/{code}/action", headers=h, json={"action": "allin"}); print(" act", a.status_code, a.text[:150] if a.status_code != 200 else "")
for i in (3, 4):
    requests.post(B + f"/rooms/{code}/leave", headers=H[i])
print("elapsed", time.time() - t)

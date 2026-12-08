"""Truco 1x1: player 2 never acts -> after 15s the bot takes over and plays within ~2s per turn; resume works."""
import time
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in (1, 2)}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P |= {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
for i in (1, 2):
    requests.post(B + "/promoter/adjust", headers=P, json={"user_id": f"user_test{i}", "amount": 50, "type": "credit"})
r = requests.post(B + "/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 5, "players": 2}).json()
code = r["code"]
print("join", requests.post(B + f"/rooms/{code}/join", headers=H[2], json={}).status_code)
print("start", requests.post(B + f"/rooms/{code}/start", headers=H[1]).status_code)
t0 = time.time()
first_bot = None
acts = 0
while time.time() - t0 < 60:
    v = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
    st = v["state"]
    if v["status"] == "finished":
        print("finished", st["scores"]); break
    if st["bots"] and first_bot is None:
        first_bot = time.time() - t0
        print("bot took over after", round(first_bot, 1), "s bots", st["bots"])
    # seat of user 1 acts normally
    me = v["my_seat"]
    if st["phase"] == "playing":
        if st.get("onze") and st["onze"]["team"] == me % 2:
            requests.post(B + f"/rooms/{code}/action", headers=H[1], json={"action": "onze_play"})
        elif st.get("pending") and st["pending"]["by_team"] != me % 2:
            requests.post(B + f"/rooms/{code}/action", headers=H[1], json={"action": "accept"})
        elif st["turn"] == me and not st.get("pending") and not st.get("onze") and st["my_hand"]:
            requests.post(B + f"/rooms/{code}/action", headers=H[1], json={"action": "play", "card": st["my_hand"][0]}); acts += 1
    time.sleep(0.5)
v = requests.get(B + f"/rooms/{code}", headers=H[2]).json()
print("user2 sees bots", v["state"]["bots"], "status", v["status"], "my acts", acts)
print("resume", requests.post(B + f"/rooms/{code}/resume", headers=H[2]).json()["state"]["bots"])

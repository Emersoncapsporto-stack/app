"""Manual check: poker tournament blinds rise every hands_per_level hands (fold every hand)."""
import time
import requests
from dotenv import dotenv_values

API = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}


def r(m, path, i, **kw):
    res = getattr(requests, m)(API + path, headers=H[i], timeout=20, **kw)
    return res.status_code, res.json()


_, t = r("post", "/tournaments", "p", json={"name": "TEST_blinds", "game": "poker", "variant": "holdem", "max_players": 2,
                                           "entry_fee": 0, "prize_split": [100], "starting_stack": 1000, "big_blind": 20,
                                           "hands_per_level": 2})
tid = t["tid"]
r("post", f"/tournaments/{tid}/register", 1)
r("post", f"/tournaments/{tid}/register", 2)
code = r("post", f"/tournaments/{tid}/start", "p")[1]["room_code"]
seen = []
end = time.time() + 45
while time.time() < end and len(seen) < 5:
    _, v = r("get", f"/rooms/{code}", 1)
    st, ti = v["state"], v["tinfo"]
    key = (st.get("hand_no"), ti["level"], ti["sb"], ti["bb"], st.get("bb"))
    if key not in seen:
        seen.append(key)
        print("hand_no/level/sb/bb/state.bb:", key, "hands_to_next", ti["hands_to_next"])
    if st.get("phase") == "playing" and st.get("turn") is not None:
        who = int(v["seats"][st["turn"]]["user_id"][-1])
        r("post", f"/rooms/{code}/action", who, json={"action": "fold"})
    time.sleep(1)
r("post", f"/rooms/{code}/leave", 2)
time.sleep(10)
print("final:", r("get", f"/tournaments/{tid}", 1)[1]["status"])

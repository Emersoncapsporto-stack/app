# Iter32 UI helper: creates TEST_ poker tournament (entry 10, bonus 5) with test_token_9/10 registered and started.
# Prints "TID <tid> ROOM <code>". Cleanup: players leave via /rooms/{code}/leave after the UI check.
import requests
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(f"{B}/admin/elevate", headers=P, json={"pin": "135790"}, timeout=15).json()
P |= {"X-Admin-Elevation": el.get("token", ""), "X-Admin-Pin": "135790"}
body = {"name": "TEST_i32_prize", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 10, "bonus": 5,
        "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 4}
r = requests.post(f"{B}/tournaments", headers=P, json=body, timeout=15)
print("create", r.status_code, r.text[:150])
tid = r.json()["tid"]
for t in ("test_token_9", "test_token_10"):
    print("reg", t, requests.post(f"{B}/tournaments/{tid}/register", headers={"Authorization": f"Bearer {t}"}, json={}, timeout=15).status_code)
s = requests.post(f"{B}/tournaments/{tid}/start", headers=P, timeout=15)
print("start", s.status_code, s.text[:150])
t = requests.get(f"{B}/tournaments/{tid}", headers={"Authorization": "Bearer test_token_9"}, timeout=15).json()
print("TID", tid, "ROOM", t.get("my_room"), "prize_pool", t.get("prize_pool"))

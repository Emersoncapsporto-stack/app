"""Finish a running MTT by all-in on every turn (args: tid), then make users 1..12 leave rooms they sit in."""
import sys
import time
import requests
B = "http://localhost:8001/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
U = {f"user_test{i}": i for i in range(1, 13)}
for tid in sys.argv[1:]:
    for _ in range(600):
        t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
        if t["status"] != "running":
            print(tid, t["status"], [(r["place"], r["prize"]) for r in (t.get("results") or [])][:3]); break
        for tb in t["live"]["tables"]:
            v = requests.get(B + f"/rooms/{tb['code']}", headers=H[1]).json()
            st = v["state"]
            if st.get("phase") == "playing" and st.get("turn") is not None:
                u = v["seats"][st["turn"]]["user_id"]
                requests.post(B + f"/rooms/{tb['code']}/action", headers=H[U[u]], json={"action": "allin"})
        time.sleep(0.3)
for i in range(1, 13):
    for r in requests.get(B + "/rooms/mine", headers=H[i]).json():
        x = requests.post(B + f"/rooms/{r['code']}/leave", headers=H[i])
        print("leave", i, r["code"], r["status"], x.status_code)

# Iteration 24 helper: cancel the toggle test tournament, register users 10/11 in the UI-created micro tournament, start it, keep user 11 polling/acting
import sys, time, requests
B = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0] + "/api"
H = lambda i: {"Authorization": f"Bearer test_token_{i}"}
P = {"Authorization": "Bearer test_token_promoter"}
el = requests.post(B + "/admin/elevate", headers=P, json={"pin": "135790"}).json()
P |= {"X-Admin-Elevation": el["token"], "X-Admin-Pin": "135790"}
cancel_tid, tid, dur = sys.argv[1], sys.argv[2], int(sys.argv[3])
print("cancel", requests.post(B + f"/tournaments/{cancel_tid}/cancel", headers=P).status_code, flush=True)
for i in (10, 11):
    for r in requests.get(B + "/rooms/mine", headers=H(i)).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H(i))
    print("reg", i, requests.post(B + f"/tournaments/{tid}/register", headers=H(i)).status_code, flush=True)
t = requests.get(B + f"/tournaments/{tid}", headers=H(10)).json()
print("pool", t["prize_pool"], flush=True)
print("start", requests.post(B + f"/tournaments/{tid}/start", headers=P).status_code, flush=True)
time.sleep(1)
code = requests.get(B + "/rooms/mine", headers=H(11)).json()[0]["code"]
open("/tmp/ui24_tcode", "w").write(code)
print("code", code, flush=True)
S = requests.Session()
t0 = time.time()
while time.time() - t0 < dur:
    try:
        v = S.get(B + f"/rooms/{code}", headers=H(11), timeout=8).json()
        st = v.get("state") or {}
        if st.get("phase") == "playing" and st.get("turn") is not None and v["seats"][st["turn"]]["user_id"] == "user_test11":
            r = S.post(B + f"/rooms/{code}/action", headers=H(11), json={"action": "call"}, timeout=8)
            if r.status_code != 200:
                S.post(B + f"/rooms/{code}/action", headers=H(11), json={"action": "check"}, timeout=8)
    except Exception as e:
        print("err", e, flush=True)
    time.sleep(1)
print("done", flush=True)

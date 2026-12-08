"""Helper for iteration-11 UI tests: cleanup public rooms / friendship / act as user 2."""
import sys
import requests
from dotenv import dotenv_values
from pymongo import MongoClient

API = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
_e = dotenv_values("/app/backend/.env")
DB = MongoClient(_e["MONGO_URL"])[_e["DB_NAME"]]
H = lambda i: {"Authorization": f"Bearer test_token_{i}"}

cmd = sys.argv[1]
if cmd == "prep":
    for i in (1, 2):
        for r in DB.rooms.find({"public": True, "status": {"$ne": "finished"}, "seats.user_id": f"user_test{i}"}):
            print("leave", i, r["code"], requests.post(f"{API}/rooms/{r['code']}/leave", headers=H(i)).status_code)
    print(requests.post(f"{API}/friends", headers=H(1), json={"code": "TEST2"}).json())
elif cmd == "join2":
    r = requests.post(f"{API}/quickmatch", headers=H(2), json={"game": sys.argv[2], "variant": sys.argv[3], "stake": int(sys.argv[4])})
    print(r.status_code, r.json().get("code"), r.json().get("status"))
    print("invites u2:", [(x["code"], x["from_name"]) for x in requests.get(f"{API}/invites", headers=H(2)).json()])
elif cmd == "act2":
    r = requests.post(f"{API}/rooms/{sys.argv[2]}/action", headers=H(2), json={"action": sys.argv[3], **({"amount": int(sys.argv[4])} if len(sys.argv) > 4 else {})})
    print(r.status_code, r.text[:150])
elif cmd == "state":
    r = requests.get(f"{API}/rooms/{sys.argv[2]}", headers=H(1)).json()
    st = r.get("state") or {}
    print(r["status"], "turn", st.get("turn"), "my_seat", r.get("my_seat"), "scores", st.get("scores"), "phase", st.get("phase"))
elif cmd == "cleanup":
    for i in (1, 2, 3):
        for r in DB.rooms.find({"public": True, "status": {"$ne": "finished"}, "seats.user_id": f"user_test{i}"}):
            print("leave", i, r["code"], requests.post(f"{API}/rooms/{r['code']}/leave", headers=H(i)).status_code)
    print(requests.delete(f"{API}/friends/user_test2", headers=H(1)).json())
    print(requests.delete(f"{API}/friends/user_test3", headers=H(2)).json())

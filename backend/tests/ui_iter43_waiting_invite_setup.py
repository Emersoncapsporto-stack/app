# Iter43 helper: 2p truco waiting room hosted by test_token_11 (only host seated); test_token_9 becomes host's friend;
# test_token_12 is a plain lobby user. Both viewers get gender 'm' so the invite feed is enabled. Writes /tmp/iter43_wait.json
# usage: python ui_iter43_waiting_invite_setup.py            (setup)
#        python ui_iter43_waiting_invite_setup.py cleanup    (leave room, unfriend 11-9, drop iter43 invites)
import os, sys, json, time, requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
HOST, FRIEND, LOBBY = "test_token_11", "test_token_9", "test_token_12"

if len(sys.argv) > 1 and sys.argv[1] == "cleanup":
    d = json.load(open("/tmp/iter43_wait.json"))
    for t in (HOST, FRIEND, LOBBY):
        print("leave", t, requests.post(f"{B}/rooms/{d['code']}/leave", headers=H(t), timeout=10).status_code)
    print("unfriend", requests.delete(f"{B}/friends/user_test9", headers=H(HOST), timeout=10).status_code)
    print("reqs", db.friend_requests.delete_many({"$or": [{"from_id": "user_test11", "to_id": "user_test9"}, {"from_id": "user_test9", "to_id": "user_test11"}]}).deleted_count)
    print("invites", db.invites.delete_many({"from_id": "user_test11", "room_code": d["code"]}).deleted_count)
    sys.exit(0)

for t in (HOST, FRIEND, LOBBY):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)
    print("gender", t, requests.patch(f"{B}/me", headers=H(t), json={"gender": "m"}, timeout=10).status_code)
r = requests.post(f"{B}/friends/by-id", headers=H(HOST), json={"user_id": "user_test9"}, timeout=10)
print("friend req", r.status_code, r.text[:120])
inc = requests.get(f"{B}/friends", headers=H(FRIEND), timeout=10).json()["incoming"]
for i in inc:
    if i["user_id"] == "user_test11":
        print("accept", requests.post(f"{B}/friends/requests/{i['rid']}/accept", headers=H(FRIEND), timeout=10).status_code)
r = requests.post(f"{B}/rooms", headers=H(HOST), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15)
print("create", r.status_code, r.text[:100])
code = r.json()["code"]
json.dump({"code": code}, open("/tmp/iter43_wait.json", "w"))
print("CODE", code, "friends of host:", [f["user_id"] for f in requests.get(f"{B}/friends", headers=H(HOST), timeout=10).json()["friends"]])

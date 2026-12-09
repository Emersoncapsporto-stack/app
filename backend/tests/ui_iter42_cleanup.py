# Iter42 cleanup: leave test rooms, remove friendships/requests/invites created by iter42 UI runs, drop TEST no-gender user
import os, time, requests
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
for f in ("/tmp/iter42_inv_code", "/tmp/iter42_t2code"):
    if os.path.exists(f):
        c = open(f).read().strip()
        for t in ("test_token_10", "test_token_9", "test_token_8", "test_token_7", "test_token_5"):
            requests.post(f"{B}/rooms/{c}/leave", headers=H(t), timeout=10)
print("unfriend 9-5", requests.delete(f"{B}/friends/user_test5", headers=H("test_token_9"), timeout=10).status_code)
ids = ["user_test5", "user_test7", "user_test8", "user_test9", "user_test11"]
pairs = [("user_test7", "user_test8"), ("user_test9", "user_test5"), ("user_test11", "user_test5")]
print("reqs", db.friend_requests.delete_many({"$or": [{"from_id": a, "to_id": b} for a, b in pairs]}).deleted_count)
print("invites", db.invites.delete_many({"from_id": {"$in": ["user_test7", "user_test9", "user_test10", "user_test11"]}, "at": {"$gte": time.time() - 30 * 60}}).deleted_count)
db.users.delete_one({"user_id": "user_test_nogender"}); db.user_sessions.delete_many({"session_token": "test_token_nogender"})
for t in ("test_token_8", "test_token_10"):
    requests.patch(f"{B}/me", headers=H(t), json={"gender": "m"}, timeout=10)
print("open rooms of test users:", db.rooms.count_documents({"seats.user_id": {"$in": ids + ["user_test10"]}, "status": {"$in": ["waiting", "playing"]}}))

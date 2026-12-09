# Iter46: POST /api/invites (friend + lobby) after duplicate route removal, GET /api/invites/feed fields
import os, time, requests, pytest
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
HOST, FRIEND, OTHER = "test_token_5", "test_token_6", "test_token_7"
U_HOST, U_FRIEND, U_OTHER = "user_test5", "user_test6", "user_test7"


def leave_all(t):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)


@pytest.fixture(scope="module")
def room():
    for t in (HOST, FRIEND, OTHER):
        leave_all(t)
    added = []
    for a, b in ((U_HOST, U_FRIEND), (U_FRIEND, U_HOST)):
        if not db.friends.find_one({"user_id": a, "friend_id": b}):
            db.friends.insert_one({"user_id": a, "friend_id": b, "test_iter46": True}); added.append((a, b))
    r = requests.post(f"{B}/rooms", headers=H(HOST), json={"game": "poker", "variant": "holdem", "stake": 1, "players": 2}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    yield code
    leave_all(HOST)
    for a, b in added:
        db.friends.delete_one({"user_id": a, "friend_id": b, "test_iter46": True})
    db.invites.delete_many({"room_code": code, "from_id": U_HOST})


class TestInvites:
    def test_friend_invite(self, room):
        r = requests.post(f"{B}/invites", headers=H(HOST), json={"room_code": room, "friend_id": U_FRIEND}, timeout=10)
        assert r.status_code == 200 and r.json() == {"ok": True}, r.text
        feed = requests.get(f"{B}/invites/feed", headers=H(FRIEND), timeout=10).json()["invites"]
        mine = [i for i in feed if i["room_code"] == room and i["to_id"] == U_FRIEND]
        assert mine, feed
        i = mine[0]
        assert i["sb"] == 1  # server small blind sent so the banner shows real blinds
        assert i["game"] == "poker" and i["stake"] == 1 and i["free"] == 1 and i["players"] == 2 and "_id" not in i
        # other user does not see the friend-only invite
        feed2 = requests.get(f"{B}/invites/feed", headers=H(OTHER), timeout=10).json()["invites"]
        assert not [x for x in feed2 if x["room_code"] == room and x.get("to_id")]

    def test_non_friend_refused(self, room):
        r = requests.post(f"{B}/invites", headers=H(HOST), json={"room_code": room, "friend_id": U_OTHER}, timeout=10)
        assert r.status_code == 400

    def test_lobby_invite(self, room):
        r = requests.post(f"{B}/invites", headers=H(HOST), json={"room_code": room}, timeout=10)
        if r.status_code == 429:
            time.sleep(61); r = requests.post(f"{B}/invites", headers=H(HOST), json={"room_code": room}, timeout=10)
        assert r.status_code == 200, r.text
        feed = requests.get(f"{B}/invites/feed", headers=H(OTHER), timeout=10).json()["invites"]
        assert [x for x in feed if x["room_code"] == room and x["to_id"] is None]
        # rate limit: second lobby invite within a minute
        assert requests.post(f"{B}/invites", headers=H(HOST), json={"room_code": room}, timeout=10).status_code == 429

    def test_not_seated_refused(self, room):
        r = requests.post(f"{B}/invites", headers=H(OTHER), json={"room_code": room}, timeout=10)
        assert r.status_code == 400

    def test_missing_room_code_422(self):
        assert requests.post(f"{B}/invites", headers=H(HOST), json={}, timeout=10).status_code == 422

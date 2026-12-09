# Iter42: gender PATCH, seat voice, friend requests (accept/decline/reverse auto-accept), table invites + feed
import os, time
import pytest
import requests
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv("/app/backend/.env")
BASE_URL = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
mdb = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
H = lambda t: {"Authorization": f"Bearer {t}"}
T9, T10, T11, T12 = "test_token_9", "test_token_10", "test_token_11", "test_token_6"
U9, U10, U11, U12 = "user_test9", "user_test10", "user_test11", "user_test6"
START = time.time()


def code_of(tok):
    return requests.get(f"{BASE_URL}/auth/me", headers=H(tok), timeout=15).json()["friend_code"]


def unfriend_all():
    for a, b in ((T9, U11), (T9, U12), (T11, U12), (T10, U11)):
        requests.delete(f"{BASE_URL}/friends/{b}", headers=H(a), timeout=15)
    mdb.friend_requests.delete_many({"$or": [{"from_id": x, "to_id": y} for x in (U9, U10, U11, U12) for y in (U9, U10, U11, U12)]})


@pytest.fixture(scope="module", autouse=True)
def cleanup():
    unfriend_all()
    yield
    unfriend_all()
    mdb.invites.delete_many({"from_id": {"$in": [U9, U10]}, "at": {"$gte": START}})
    requests.patch(f"{BASE_URL}/me", headers=H(T10), json={"gender": "m"}, timeout=15)


# ---------- gender
class TestGender:
    def test_patch_invalid_gender_422(self):
        for g in ("x", "M", "male", ""):
            r = requests.patch(f"{BASE_URL}/me", headers=H(T10), json={"gender": g}, timeout=15)
            assert r.status_code == 422, (g, r.status_code)

    def test_patch_f_and_me_returns(self):
        r = requests.patch(f"{BASE_URL}/me", headers=H(T10), json={"gender": "f"}, timeout=15)
        assert r.status_code == 200 and r.json()["gender"] == "f"
        assert requests.get(f"{BASE_URL}/auth/me", headers=H(T10), timeout=15).json()["gender"] == "f"


# ---------- friend requests
class TestFriends:
    def test_request_accept_flow(self):
        r = requests.post(f"{BASE_URL}/friends", headers=H(T9), json={"code": code_of(T11)}, timeout=15)
        assert r.status_code == 200 and r.json()["status"] == "requested"
        out = requests.get(f"{BASE_URL}/friends", headers=H(T9), timeout=15).json()
        assert any(o["user_id"] == U11 for o in out["outgoing"])
        inc = requests.get(f"{BASE_URL}/friends", headers=H(T11), timeout=15).json()["incoming"]
        rid = next(i["rid"] for i in inc if i["user_id"] == U9)
        # wrong user cannot accept
        assert requests.post(f"{BASE_URL}/friends/requests/{rid}/accept", headers=H(T9), timeout=15).status_code == 404
        assert requests.post(f"{BASE_URL}/friends/requests/{rid}/bogus", headers=H(T11), timeout=15).status_code == 404
        assert requests.post(f"{BASE_URL}/friends/requests/{rid}/accept", headers=H(T11), timeout=15).status_code == 200
        f9 = requests.get(f"{BASE_URL}/friends", headers=H(T9), timeout=15).json()
        f11 = requests.get(f"{BASE_URL}/friends", headers=H(T11), timeout=15).json()
        assert any(f["user_id"] == U11 for f in f9["friends"]) and any(f["user_id"] == U9 for f in f11["friends"])
        assert not f9["outgoing"] and not any(i["user_id"] == U9 for i in f11["incoming"])

    def test_already_friends_400(self):
        r = requests.post(f"{BASE_URL}/friends/by-id", headers=H(T9), json={"user_id": U11}, timeout=15)
        assert r.status_code == 400

    def test_reverse_auto_accept(self):
        r = requests.post(f"{BASE_URL}/friends/by-id", headers=H(T12), json={"user_id": U11}, timeout=15)
        assert r.status_code == 200 and r.json()["status"] == "requested"
        r = requests.post(f"{BASE_URL}/friends", headers=H(T11), json={"code": code_of(T12)}, timeout=15)
        assert r.status_code == 200 and r.json()["status"] == "friends"
        assert any(f["user_id"] == U12 for f in requests.get(f"{BASE_URL}/friends", headers=H(T11), timeout=15).json()["friends"])

    def test_decline(self):
        r = requests.post(f"{BASE_URL}/friends/by-id", headers=H(T12), json={"user_id": U9}, timeout=15)
        assert r.json()["status"] == "requested"
        rid = next(i["rid"] for i in requests.get(f"{BASE_URL}/friends", headers=H(T9), timeout=15).json()["incoming"] if i["user_id"] == U12)
        assert requests.post(f"{BASE_URL}/friends/requests/{rid}/decline", headers=H(T9), timeout=15).status_code == 200
        f9 = requests.get(f"{BASE_URL}/friends", headers=H(T9), timeout=15).json()
        assert not any(f["user_id"] == U12 for f in f9["friends"]) and not any(i["user_id"] == U12 for i in f9["incoming"])

    def test_self_and_unknown(self):
        assert requests.post(f"{BASE_URL}/friends/by-id", headers=H(T9), json={"user_id": U9}, timeout=15).status_code == 400
        assert requests.post(f"{BASE_URL}/friends/by-id", headers=H(T9), json={"user_id": "user_nope_x"}, timeout=15).status_code == 404
        assert requests.post(f"{BASE_URL}/friends", headers=H(T9), json={"code": code_of(T9)}, timeout=15).status_code == 400


# ---------- invites (T9 hosts a 4p truco room; T10 seated; T11 friend of T9 in lobby; T12 lobby)
@pytest.fixture(scope="class")
def room():
    r = requests.post(f"{BASE_URL}/rooms", headers=H(T9), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert requests.post(f"{BASE_URL}/rooms/{code}/join", headers=H(T10), json={}, timeout=15).status_code == 200
    yield code
    for t in (T10, T9):
        requests.post(f"{BASE_URL}/rooms/{code}/leave", headers=H(t), timeout=15)


class TestInvites:
    def test_seat_voice(self, room):
        v = requests.get(f"{BASE_URL}/rooms/{room}", headers=H(T9), timeout=15).json()
        voices = {s["user_id"]: s.get("voice") for s in v["seats"] if s}
        assert voices.get(U9) == "m" and voices.get(U10) == "f", voices

    def test_not_seated_400(self, room):
        r = requests.post(f"{BASE_URL}/invites", headers=H(T12), json={"room_code": room}, timeout=15)
        assert r.status_code == 400

    def test_friend_only(self, room):
        r = requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"room_code": room, "friend_id": U12}, timeout=15)
        assert r.status_code == 400

    def test_lobby_and_friend_invite_feed(self, room):
        r = requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"room_code": room}, timeout=15)
        assert r.status_code == 200, r.text
        assert requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"room_code": room}, timeout=15).status_code == 429
        assert requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"room_code": room, "friend_id": U11}, timeout=15).status_code == 200
        f11 = requests.get(f"{BASE_URL}/invites/feed", headers=H(T11), timeout=15).json()["invites"]
        mine = [i for i in f11 if i["room_code"] == room]
        assert any(i["to_id"] == U11 for i in mine) and any(i["to_id"] is None for i in mine), f11
        f12 = [i for i in requests.get(f"{BASE_URL}/invites/feed", headers=H(T12), timeout=15).json()["invites"] if i["room_code"] == room]
        assert f12 and all(i["to_id"] is None for i in f12)
        assert requests.get(f"{BASE_URL}/invites/feed", headers=H(T10), timeout=15).json()["invites"] == []  # seated
        assert requests.get(f"{BASE_URL}/invites/feed", headers=H(T9), timeout=15).json()["invites"] == []

    def test_friend_rate_limit(self, room):
        codes = [requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"room_code": room, "friend_id": U11}, timeout=15).status_code for _ in range(3)]
        assert codes[-1] == 429, codes

    def test_legacy_invite_payload_rejected(self, room):
        # old {friend_id, code} body is rejected: invite-friends.tsx was switched to {room_code, friend_id} in iter42
        r = requests.post(f"{BASE_URL}/invites", headers=H(T9), json={"friend_id": U11, "code": room}, timeout=15)
        assert r.status_code == 422


class TestFullTable:
    def test_full_table_400(self):
        r = requests.post(f"{BASE_URL}/rooms", headers=H(T11), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15)
        code = r.json()["code"]
        try:
            assert requests.post(f"{BASE_URL}/rooms/{code}/join", headers=H(T12), json={}, timeout=15).status_code == 200
            r = requests.post(f"{BASE_URL}/invites", headers=H(T11), json={"room_code": code}, timeout=15)
            assert r.status_code == 400 and "cheia" in r.text
        finally:
            for t in (T12, T11):
                requests.post(f"{BASE_URL}/rooms/{code}/leave", headers=H(t), timeout=15)

# Iteration 12: profile (PATCH /me, avatar upload), referral bonus, daily rewards=1, open tables (/rooms/open)
import base64
import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")).rstrip("/")
API = f"{BASE_URL}/api"
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]

PNG_1PX = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==")


def H(tok):
    return {"Authorization": f"Bearer {tok}"}


def leave(tok, code):
    requests.post(f"{API}/rooms/{code}/leave", headers=H(tok), timeout=20)


@pytest.fixture(scope="module")
def temp_users():
    """Creates TEST_ users (inviter/invitee/extra) with sessions; cleans up only by their ids."""
    now = datetime.now(timezone.utc)
    users = {}
    for role in ("inviter", "invitee", "extra"):
        hexid = uuid.uuid4().hex[:6]
        uid = f"user_t{hexid}"
        tok = f"TEST_tok_{uuid.uuid4().hex}"
        db.users.insert_one({"user_id": uid, "email": f"TEST_{hexid}@example.com", "name": f"TEST_{role}",
                             "picture": None, "balance": 100, "role": "player", "created_at": now})
        db.user_sessions.insert_one({"session_token": tok, "user_id": uid, "expires_at": now + timedelta(days=1),
                                     "created_at": now})
        users[role] = {"uid": uid, "tok": tok, "code": hexid.upper()}
    yield users
    ids = [u["uid"] for u in users.values()]
    db.users.delete_many({"user_id": {"$in": ids}})
    db.user_sessions.delete_many({"user_id": {"$in": ids}})
    db.transactions.delete_many({"user_id": {"$in": ids}})
    db.friends.delete_many({"$or": [{"user_id": {"$in": ids}}, {"friend_id": {"$in": ids}}]})
    db.avatars.delete_many({"owner_id": {"$in": ids}})
    db.rooms.update_many({"seats.user_id": {"$in": ids}, "status": {"$ne": "finished"}}, {"$set": {"status": "finished"}})


# ---- profile
class TestProfile:
    def test_auth_me_has_friend_code_and_referred_by(self, temp_users):
        u = temp_users["extra"]
        r = requests.get(f"{API}/auth/me", headers=H(u["tok"]))
        assert r.status_code == 200
        d = r.json()
        assert d["friend_code"] == u["code"] and d["referred_by"] is False

    def test_patch_name_and_icon(self, temp_users):
        u = temp_users["extra"]
        r = requests.patch(f"{API}/me", headers=H(u["tok"]), json={"name": "  TEST   Zé  ", "picture": "icon:panda"})
        assert r.status_code == 200, r.text
        assert r.json()["name"] == "TEST Zé" and r.json()["picture"] == "icon:panda"
        doc = db.users.find_one({"user_id": u["uid"]})
        assert doc["custom_profile"] is True and doc["name"] == "TEST Zé"

    @pytest.mark.parametrize("body", [{"name": "a"}, {"name": "x" * 25}, {"name": "   a  "},
                                      {"picture": "icon:dragon"}, {"picture": "https://evil.com/x.png"},
                                      {"picture": "/api/avatar/deadbeef"}])
    def test_patch_invalid(self, temp_users, body):
        r = requests.patch(f"{API}/me", headers=H(temp_users["extra"]["tok"]), json=body)
        assert r.status_code in (400, 422), r.text

    def test_patch_offensive_name(self, temp_users):
        r = requests.patch(f"{API}/me", headers=H(temp_users["extra"]["tok"]), json={"name": "caralho"})
        assert r.status_code == 400

    def test_avatar_upload_get_and_ownership(self, temp_users):
        u = temp_users["extra"]
        r = requests.post(f"{API}/me/avatar", headers=H(u["tok"]), files={"file": ("a.png", PNG_1PX, "image/png")})
        assert r.status_code == 200, r.text
        pic = r.json()["picture"]
        assert pic.startswith("/api/avatar/")
        g = requests.get(f"{BASE_URL}{pic}")
        assert g.status_code == 200 and g.content == PNG_1PX and g.headers["content-type"].startswith("image/png")
        assert requests.patch(f"{API}/me", headers=H(u["tok"]), json={"picture": pic}).json()["picture"] == pic
        # someone else can't claim my avatar
        r2 = requests.patch(f"{API}/me", headers=H(temp_users["invitee"]["tok"]), json={"picture": pic})
        assert r2.status_code == 400

    def test_avatar_bad_type_and_unknown(self, temp_users):
        r = requests.post(f"{API}/me/avatar", headers=H(temp_users["extra"]["tok"]),
                          files={"file": ("a.gif", b"GIF89a", "image/gif")})
        assert r.status_code == 400
        big = requests.post(f"{API}/me/avatar", headers=H(temp_users["extra"]["tok"]),
                            files={"file": ("a.png", b"0" * (3 * 1024 * 1024 + 10), "image/png")})
        assert big.status_code == 400
        assert requests.get(f"{API}/avatar/doesnotexist123").status_code == 404


# ---- referral
class TestReferral:
    def test_referral_errors(self, temp_users):
        inv = temp_users["invitee"]
        assert requests.post(f"{API}/referral", headers=H(inv["tok"]), json={"code": inv["code"]}).status_code == 400
        assert requests.post(f"{API}/referral", headers=H(inv["tok"]), json={"code": "ZZZZZ9"}).status_code == 404

    def test_referral_flow_and_bonus_once(self, temp_users):
        inviter, inv = temp_users["inviter"], temp_users["invitee"]
        r = requests.post(f"{API}/referral", headers=H(inv["tok"]), json={"code": inviter["code"].lower()})
        assert r.status_code == 200, r.text
        assert r.json()["inviter"] == "TEST_inviter"
        assert requests.get(f"{API}/auth/me", headers=H(inv["tok"])).json()["referred_by"] is True
        assert requests.post(f"{API}/referral", headers=H(inv["tok"]), json={"code": inviter["code"]}).status_code == 400
        fr = requests.get(f"{API}/friends", headers=H(inv["tok"])).json()
        assert inviter["uid"] in str(fr)
        before = db.users.find_one({"user_id": inviter["uid"]})["balance"]
        for _ in range(2):
            a = requests.post(f"{API}/promoter/adjust", headers=H("test_token_promoter"),
                              json={"user_id": inv["uid"], "amount": 1, "type": "credit", "note": "TEST_ref"})
            assert a.status_code == 200, a.text
        after = db.users.find_one({"user_id": inviter["uid"]})["balance"]
        assert after == before + 1
        assert db.transactions.count_documents({"user_id": inviter["uid"], "kind": "referral_bonus"}) == 1


# ---- rewards
def test_rewards_one_chip_each():
    d = requests.get(f"{API}/rewards", headers=H("test_token_4")).json()
    assert len(d["tasks"]) == 3 and all(t["reward"] == 1 for t in d["tasks"])


# ---- open tables
class TestOpenTables:
    def test_public_listed_private_not(self, temp_users):
        host = temp_users["inviter"]["tok"]
        pub = requests.post(f"{API}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1,
                                                                    "players": 2, "public": True})
        prv = requests.post(f"{API}/rooms", headers=H(host), json={"game": "truco", "variant": "mineiro", "stake": 1,
                                                                    "players": 2, "public": False})
        assert pub.status_code == 200 and prv.status_code == 200, pub.text + prv.text
        pc, vc = pub.json()["code"], prv.json()["code"]
        try:
            other = requests.get(f"{API}/rooms/open", headers=H("test_token_4")).json()
            codes = [r["code"] for r in other]
            assert pc in codes and vc not in codes
            row = next(r for r in other if r["code"] == pc)
            assert row["players"] == 1 and row["max_players"] == 2 and row["host"] == "TEST_inviter"
            mine = [r["code"] for r in requests.get(f"{API}/rooms/open", headers=H(host)).json()]
            assert pc not in mine
            # joining a full public truco table auto-starts -> disappears from list
            j = requests.post(f"{API}/rooms/{pc}/join", headers=H(temp_users["extra"]["tok"]), json={})
            assert j.status_code == 200, j.text
            assert db.rooms.find_one({"code": pc})["status"] == "playing"
            codes2 = [r["code"] for r in requests.get(f"{API}/rooms/open", headers=H("test_token_4")).json()]
            assert pc not in codes2
        finally:
            for c in (pc, vc):
                leave(host, c)
                leave(temp_users["extra"]["tok"], c)

    def test_quickmatch_room_listed(self, temp_users):
        tok = temp_users["invitee"]["tok"]
        q = requests.post(f"{API}/quickmatch", headers=H(tok), json={"game": "truco", "variant": "mineiro", "stake": 3})
        assert q.status_code == 200, q.text
        code = q.json()["code"]
        try:
            codes = [r["code"] for r in requests.get(f"{API}/rooms/open", headers=H("test_token_4")).json()]
            if q.json()["status"] == "waiting":
                assert code in codes
        finally:
            leave(tok, code)

    def test_tournament_rooms_excluded(self):
        rows = requests.get(f"{API}/rooms/open", headers=H("test_token_4")).json()
        codes = [r["code"] for r in rows]
        assert db.rooms.count_documents({"code": {"$in": codes}, "tournament": {"$exists": True}}) == 0
        assert db.rooms.count_documents({"code": {"$in": codes}, "public": {"$ne": True}}) == 0

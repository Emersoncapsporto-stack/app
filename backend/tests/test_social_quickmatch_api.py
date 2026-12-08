"""Iteration 11: truco 'correr' (fold), quickmatch, daily rewards, friends & invites (public URL)."""
import os
import pytest
import requests
from dotenv import dotenv_values
from pymongo import MongoClient

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = BASE_URL + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
UID = {i: f"user_test{i}" for i in range(1, 5)}
_env = dotenv_values("/app/backend/.env")
DB = MongoClient(_env["MONGO_URL"])[_env["DB_NAME"]]


def call(m, path, i=None, **kw):
    return getattr(requests, m)(API + path, headers=H[i] if i else {}, timeout=20, **kw)


def bal(i):
    return call("get", "/auth/me", i).json()["balance"]


def leave_public(i):
    for r in DB.rooms.find({"public": True, "status": {"$ne": "finished"}, "seats.user_id": UID[i]}, {"code": 1}):
        call("post", f"/rooms/{r['code']}/leave", i)


@pytest.fixture(scope="module", autouse=True)
def clean_public():
    for i in range(1, 5):
        leave_public(i)
    yield
    for i in range(1, 5):
        leave_public(i)


# ---- quickmatch + truco fold
class TestQuickmatchTruco:
    def test_quickmatch_truco_autostart_and_fold(self):
        b1, b2 = bal(1), bal(2)
        r1 = call("post", "/quickmatch", 1, json={"game": "truco", "variant": "paulista", "stake": 7})
        assert r1.status_code == 200, r1.text
        room = r1.json()
        code = room["code"]
        assert room["status"] == "waiting" and room["max_players"] == 2
        # calling again returns same room
        again = call("post", "/quickmatch", 1, json={"game": "truco", "variant": "paulista", "stake": 7})
        assert again.json()["code"] == code
        r2 = call("post", "/quickmatch", 2, json={"game": "truco", "variant": "paulista", "stake": 7})
        assert r2.status_code == 200, r2.text
        assert r2.json()["code"] == code
        assert r2.json()["status"] == "playing"
        assert bal(1) == b1 - 7 and bal(2) == b2 - 7
        # fold: not-your-turn -> 400, your-turn -> opponents score
        st = call("get", f"/rooms/{code}", 1).json()
        g = st["state"]
        turn = g["turn"]
        seats = [s["user_id"] if s else None for s in st["seats"]]
        me = 1 if seats[turn] == UID[1] else 2
        other = 2 if me == 1 else 1
        bad = call("post", f"/rooms/{code}/action", other, json={"action": "fold"})
        assert bad.status_code == 400, bad.text
        before = list(g["scores"])
        value = g["value"]
        ok = call("post", f"/rooms/{code}/action", me, json={"action": "fold"})
        assert ok.status_code == 200, ok.text
        after = ok.json()["state"]["scores"]
        my_team = turn % 2
        assert after[1 - my_team] == before[1 - my_team] + value, (before, after, value)
        assert after[my_team] == before[my_team]
        call("post", f"/rooms/{code}/leave", 1)
        call("post", f"/rooms/{code}/leave", 2)

    def test_quickmatch_insufficient_balance(self):
        r = call("post", "/quickmatch", 3, json={"game": "truco", "variant": "paulista", "stake": 1_000_000})
        assert r.status_code == 400, r.text

    def test_quickmatch_invalid_variant(self):
        r = call("post", "/quickmatch", 3, json={"game": "truco", "variant": "holdem", "stake": 7})
        assert r.status_code == 400


class TestQuickmatchPoker:
    def test_quickmatch_poker_6max_autostart(self):
        b3 = bal(3)
        r1 = call("post", "/quickmatch", 3, json={"game": "poker", "variant": "holdem", "stake": 3})
        assert r1.status_code == 200, r1.text
        code = r1.json()["code"]
        assert r1.json()["max_players"] == 6
        assert bal(3) == b3 - 150  # buy-in 50x BB
        r2 = call("post", "/quickmatch", 4, json={"game": "poker", "variant": "holdem", "stake": 3})
        assert r2.json()["code"] == code
        assert r2.json()["status"] == "playing"
        call("post", f"/rooms/{code}/leave", 3)
        call("post", f"/rooms/{code}/leave", 4)


# ---- daily rewards
class TestRewards:
    def test_rewards_list(self):
        r = call("get", "/rewards", 4)
        assert r.status_code == 200
        ids = [t["id"] for t in r.json()["tasks"]]
        assert ids == ["login", "play3", "win1"]
        for t in r.json()["tasks"]:
            assert {"progress", "goal", "reward", "claimed"} <= set(t)

    def test_claim_login_once(self):
        tasks = {t["id"]: t for t in call("get", "/rewards", 4).json()["tasks"]}
        b = bal(4)
        r = call("post", "/rewards/claim", 4, json={"task": "login"})
        if tasks["login"]["claimed"]:
            assert r.status_code == 400
        else:
            assert r.status_code == 200 and r.json()["reward"] == 100
            assert bal(4) == b + 100
            tx = DB.transactions.find_one({"user_id": UID[4], "kind": "daily_reward"}, sort=[("created_at", -1)])
            assert tx and tx["amount"] == 100
        r2 = call("post", "/rewards/claim", 4, json={"task": "login"})
        assert r2.status_code == 400
        assert call("get", "/rewards", 4).json()["tasks"][0]["claimed"] is True

    def test_claim_unfinished(self):
        tasks = {t["id"]: t for t in call("get", "/rewards", 4).json()["tasks"]}
        if tasks["win1"]["progress"] >= 1:
            pytest.skip("win1 already completed today")
        r = call("post", "/rewards/claim", 4, json={"task": "win1"})
        assert r.status_code == 400

    def test_claim_bad_task(self):
        assert call("post", "/rewards/claim", 4, json={"task": "nope"}).status_code == 422


# ---- friends & invites
class TestFriends:
    def test_my_code(self):
        r = call("get", "/friends", 1)
        assert r.status_code == 200 and r.json()["my_code"] == "TEST1"

    def test_add_own_and_unknown(self):
        assert call("post", "/friends", 1, json={"code": "TEST1"}).status_code == 400
        assert call("post", "/friends", 1, json={"code": "ZZZZZZ"}).status_code == 404

    def test_add_mutual_invite_and_remove(self):
        r = call("post", "/friends", 1, json={"code": "test2"})
        assert r.status_code == 200 and r.json()["user_id"] == UID[2]
        assert any(f["user_id"] == UID[1] for f in call("get", "/friends", 2).json()["friends"])
        # invite: user1 must be seated
        room = call("post", "/rooms", 1, json={"game": "truco", "variant": "paulista", "stake": 5, "players": 2})
        assert room.status_code == 200, room.text
        code = room.json()["code"]
        assert call("post", "/invites", 3, json={"friend_id": UID[2], "code": code}).status_code == 403
        assert call("post", "/invites", 1, json={"friend_id": UID[3], "code": code}).status_code == 403
        assert call("post", "/invites", 1, json={"friend_id": UID[2], "code": code}).status_code == 200
        inv = call("get", "/invites", 2).json()
        mine = [x for x in inv if x["code"] == code]
        assert mine and mine[0]["game"] == "truco"
        assert call("post", f"/invites/{mine[0]['invite_id']}/dismiss", 2).status_code == 200
        assert not [x for x in call("get", "/invites", 2).json() if x["code"] == code]
        call("post", f"/rooms/{code}/leave", 1)
        assert call("delete", f"/friends/{UID[2]}", 1).status_code == 200
        assert not any(f["user_id"] == UID[2] for f in call("get", "/friends", 1).json()["friends"])
        assert not any(f["user_id"] == UID[1] for f in call("get", "/friends", 2).json()["friends"])

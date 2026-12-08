"""Regression tests: sole promoter, tournaments (poker rebuy/add-on, truco bracket), background sweeper. Run with -n 0."""
import os
import time
import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = BASE_URL + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}
# iter18: owner actions (adjust/tournament create) need PIN elevation headers
_EL = requests.post(API + "/admin/elevate", headers=H["p"], json={"pin": "135790"}).json()
H["p"] = H["p"] | {"X-Admin-Elevation": _EL.get("token", ""), "X-Admin-Pin": "135790"}
UID = {i: f"user_test{i}" for i in range(1, 5)}
CREATED = []


def call(m, path, i, **kw):
    return getattr(requests, m)(API + path, headers=H[i], timeout=20, **kw)


def bal(i):
    return call("get", "/auth/me", i).json()["balance"]


def poker_body(**kw):
    b = {"name": "TEST_poker", "game": "poker", "variant": "holdem", "max_players": 4, "entry_fee": 100,
         "bonus": 0, "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 2}
    b.update(kw)
    return b


def truco_body(**kw):
    b = {"name": "TEST_truco", "game": "truco", "variant": "paulista", "team_size": 1, "max_players": 8,
         "entry_fee": 100, "bonus": 0, "prize_split": [70, 30]}
    b.update(kw)
    return b


def create(body):
    r = call("post", "/tournaments", "p", json=body)
    assert r.status_code == 200, r.text
    CREATED.append(r.json()["tid"])
    return r.json()


def wait(pred, timeout=40, step=2):
    end = time.time() + timeout
    while time.time() < end:
        v = pred()
        if v:
            return v
        time.sleep(step)
    return None


@pytest.fixture(scope="module", autouse=True)
def fund_and_cleanup():
    for i in range(1, 5):
        if bal(i) < 5000:
            call("post", "/promoter/adjust", "p", json={"user_id": UID[i], "amount": 10000, "type": "credit", "note": "TEST_fund"})
    yield
    for tid in CREATED:  # cancel only our own still-registering tournaments
        call("post", f"/tournaments/{tid}/cancel", "p")


# ---- sole promoter
class TestSolePromoter:
    def test_promoter_access(self):
        assert call("get", "/auth/me", "p").json()["role"] == "promoter"
        assert call("get", "/promoter/users", "p").status_code == 200

    def test_players_forbidden(self):
        for i in range(1, 5):
            assert call("get", "/auth/me", i).json()["role"] == "player"
            assert call("get", "/promoter/users", i).status_code == 403
            assert call("post", "/tournaments", i, json=poker_body()).status_code == 403

    def test_role_endpoint_removed(self):
        assert call("post", "/promoter/role", "p", json={"user_id": UID[1], "role": "promoter"}).status_code in (404, 405)


# ---- validation
class TestValidation:
    @pytest.mark.parametrize("body,code", [
        (poker_body(prize_split=[60, 30]), 400),
        (poker_body(prize_split=[100, 0]), 400),
        (poker_body(max_players=1), 400),  # iter18: poker max_players 0 = open, any N>=2 valid
        (poker_body(starting_stack=150, big_blind=20), 400),
        (poker_body(rebuy_enabled=True, rebuy_stack=0), 400),
        (poker_body(addon_enabled=True, addon_stack=0), 400),
        (poker_body(variant="paulista"), 400),
        (truco_body(team_size=3), 422),
        (truco_body(team_size=2, max_players=5), 400),
        (truco_body(team_size=2, max_players=2), 400),
    ])
    def test_invalid(self, body, code):
        r = call("post", "/tournaments", "p", json=body)
        assert r.status_code == code, r.text


# ---- registration lifecycle
class TestRegistration:
    def test_register_unregister_cancel(self):
        t = create(poker_body(name="TEST_reg", bonus=50, entry_fee=120))
        assert t["prize_pool"] == 50 and t["status"] == "registering"
        tid = t["tid"]
        b1, b2 = bal(1), bal(2)
        r = call("post", f"/tournaments/{tid}/register", 1)
        assert r.status_code == 200 and r.json()["registered"] and r.json()["prize_pool"] == 170
        assert bal(1) == b1 - 120
        assert call("post", f"/tournaments/{tid}/register", 1).status_code == 400  # duplicate
        call("post", f"/tournaments/{tid}/register", 2)
        assert call("get", f"/tournaments/{tid}", 3).json()["prize_pool"] == 290
        r = call("post", f"/tournaments/{tid}/unregister", 1)
        assert r.status_code == 200 and r.json()["prize_pool"] == 170 and bal(1) == b1
        assert call("post", f"/tournaments/{tid}/cancel", 2).status_code == 403
        assert call("post", f"/tournaments/{tid}/start", 2).status_code == 403
        assert call("post", f"/tournaments/{tid}/cancel", "p").status_code == 200
        assert bal(2) == b2
        assert call("get", f"/tournaments/{tid}", 1).json()["status"] == "cancelled"
        assert tid not in [x["tid"] for x in call("get", "/tournaments", 1).json()]
        assert call("post", f"/tournaments/{tid}/register", 3).status_code == 400

    def test_full_and_start_min(self):
        t = create(poker_body(name="TEST_full", max_players=2, entry_fee=0))
        tid = t["tid"]
        assert call("post", f"/tournaments/{tid}/start", "p").status_code == 400  # <2 players
        call("post", f"/tournaments/{tid}/register", 1)
        call("post", f"/tournaments/{tid}/register", 2)
        assert call("post", f"/tournaments/{tid}/register", 3).status_code == 400  # full


# ---- poker tournament
class TestPokerTournament:
    def test_poker_flow_rebuy_addon_leave_payout(self):
        t = create(poker_body(name="TEST_pk", max_players=3, entry_fee=100, bonus=30, prize_split=[70, 30],
                              rebuy_enabled=True, rebuy_fee=100, rebuy_stack=1000, rebuy_levels=2, max_rebuys=1,
                              addon_enabled=True, addon_fee=50, addon_stack=500))
        tid = t["tid"]
        for i in (1, 2, 3):
            assert call("post", f"/tournaments/{tid}/register", i).status_code == 200
        b = {i: bal(i) for i in (1, 2, 3)}
        r = call("post", f"/tournaments/{tid}/start", "p")
        assert r.status_code == 200 and r.json()["status"] == "running" and r.json()["prize_pool"] == 330
        code = r.json()["room_code"]
        assert call("post", f"/tournaments/{tid}/start", "p").status_code == 400
        assert call("get", f"/tournaments/{tid}", 1).json()["my_room"] == code
        v = call("get", f"/rooms/{code}", 1).json()
        assert v["tournament"] == tid and v["tinfo"]["level"] == 1 and v["tinfo"]["bb"] == 20
        assert all(s["stack"] + 0 <= 1000 for s in v["seats"] if s)  # iter18: tables keep seats_per_table slots (None = empty)
        assert call("post", f"/rooms/{code}/join", 4, json={}).status_code == 400  # cannot join tourney table
        # rebuy refused while stack > 0
        r = call("post", f"/rooms/{code}/rebuy", 1)
        assert r.status_code == 400 and "fichas" in r.json()["detail"]
        # add-on once
        r = call("post", f"/rooms/{code}/addon", 1)
        assert r.status_code == 200, r.text
        assert call("post", f"/rooms/{code}/addon", 1).status_code == 400
        assert bal(1) == b[1] - 50
        assert call("get", f"/tournaments/{tid}", 1).json()["prize_pool"] == 380
        # non-seated cannot rebuy
        assert call("post", f"/rooms/{code}/rebuy", 4).status_code == 400
        # players 2 and 3 leave -> eliminated, no cashout; no polling -> sweeper must finish the tourney
        assert call("post", f"/rooms/{code}/leave", 3).status_code == 200
        time.sleep(1)
        assert call("post", f"/rooms/{code}/leave", 2).status_code == 200
        assert bal(2) == b[2] and bal(3) == b[3]
        fin = wait(lambda: (lambda x: x if x["status"] == "finished" else None)(call("get", f"/tournaments/{tid}", 4).json()), 45, 3)
        assert fin, "poker tournament did not finish via sweeper"
        res = {x["user_id"]: x for x in fin["results"]}
        assert res[UID[1]]["place"] == 1 and res[UID[1]]["prize"] == 380 * 70 // 100
        assert res[UID[2]]["place"] == 2 and res[UID[2]]["prize"] == 380 * 30 // 100
        assert res[UID[3]]["place"] == 3 and res[UID[3]]["prize"] == 0
        assert sum(x["prize"] for x in fin["results"]) == 380
        assert bal(1) == b[1] - 50 + 266 and bal(2) == b[2] + 114
        assert call("get", f"/rooms/{code}", 1).json()["status"] == "finished"


# ---- truco tournament
class TestTrucoTournament:
    def test_truco_3_players_bracket_bye(self):
        t = create(truco_body(name="TEST_tr3", max_players=4))
        tid = t["tid"]
        for i in (1, 2, 3):
            call("post", f"/tournaments/{tid}/register", i)
        b = {i: bal(i) for i in (1, 2, 3)}
        r = call("post", f"/tournaments/{tid}/start", "p")
        assert r.status_code == 200, r.text
        tv = r.json()
        rnd = tv["bracket"][0]
        assert len(rnd) == 2 and sum(1 for m in rnd if m["units"][1] is None) == 1
        real = next(m for m in rnd if m["units"][1] is not None)
        room = call("get", f"/rooms/{real['room']}", 1).json()
        assert room["status"] == "playing" and room["tournament"] == tid
        seated = [int(s["user_id"][-1]) for s in room["seats"]]
        assert call("get", f"/tournaments/{tid}", seated[0]).json()["my_room"] == real["room"]
        call("post", f"/rooms/{real['room']}/leave", seated[0])  # forfeit
        tv = call("get", f"/tournaments/{tid}", 1).json()
        assert len(tv["bracket"]) == 2 and tv["bracket"][0][[m["room"] for m in rnd].index(real["room"])]["winner"] == 1
        final = tv["bracket"][1][0]
        assert final["room"] and final["winner"] is None
        froom = call("get", f"/rooms/{final['room']}", 1).json()
        fseats = [int(s["user_id"][-1]) for s in froom["seats"]]
        assert seated[0] not in fseats and len(fseats) == 2
        call("post", f"/rooms/{final['room']}/leave", fseats[0])
        tv = call("get", f"/tournaments/{tid}", 1).json()
        assert tv["status"] == "finished"
        res = {x["user_id"]: x for x in tv["results"]}
        assert res[UID[fseats[1]]]["place"] == 1 and res[UID[fseats[1]]]["prize"] == 210
        assert res[UID[fseats[0]]]["place"] == 2 and res[UID[fseats[0]]]["prize"] == 90
        assert res[UID[seated[0]]]["place"] == 3
        assert bal(fseats[1]) == b[fseats[1]] + 210

    def test_truco_duplas_4_players(self):
        t = create(truco_body(name="TEST_tr22", team_size=2, max_players=4, prize_split=[100], bonus=20))
        tid = t["tid"]
        for i in (1, 2, 3, 4):
            assert call("post", f"/tournaments/{tid}/register", i).status_code == 200
        b = {i: bal(i) for i in (1, 2, 3, 4)}
        tv = call("post", f"/tournaments/{tid}/start", "p").json()
        m = tv["bracket"][0][0]
        room = call("get", f"/rooms/{m['room']}", 1).json()
        assert room["max_players"] == 4 and room["status"] == "playing"
        order = [int(s["user_id"][-1]) for s in room["seats"]]
        call("post", f"/rooms/{m['room']}/leave", order[0])  # team 0 forfeits
        tv = call("get", f"/tournaments/{tid}", 1).json()
        assert tv["status"] == "finished"
        winners = {order[1], order[3]}
        for w in winners:
            assert bal(w) == b[w] + 210  # (400+20)/2
        for l in (order[0], order[2]):
            assert bal(l) == b[l]


# ---- sweeper
class TestSweeper:
    def test_truco_timeout_without_polling(self):
        t = create(truco_body(name="TEST_sw", max_players=2, entry_fee=0, prize_split=[100]))
        tid = t["tid"]
        call("post", f"/tournaments/{tid}/register", 1)
        call("post", f"/tournaments/{tid}/register", 2)
        tv = call("post", f"/tournaments/{tid}/start", "p").json()
        code = tv["bracket"][0][0]["room"]
        v0 = call("get", f"/rooms/{code}", 1).json()["version"]
        time.sleep(48)  # truco turn timeout 40s, no polling in between
        from pymongo import MongoClient
        env = dotenv_values("/app/backend/.env")
        doc = MongoClient(env["MONGO_URL"])[env["DB_NAME"]].rooms.find_one({"code": code}, {"_id": 0, "version": 1})
        assert doc["version"] > v0, "sweeper did not advance the room (read directly from DB, no GET)"
        call("post", f"/rooms/{code}/leave", 1)

"""House fee (rake 1%) tests: truco cash matches, poker cash pots, tournaments (no rake)."""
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
ROOMS = []


def call(m, path, i, **kw):
    return getattr(requests, m)(API + path, headers=H[i], timeout=20, **kw)


def bal(i):
    return call("get", "/auth/me", i).json()["balance"]


def promoter_rake_txs(code):
    txs = call("get", "/wallet/transactions", "p").json()
    txs = txs.get("transactions", txs) if isinstance(txs, dict) else txs
    return [t for t in txs if t.get("kind") == "rake" and t.get("room") == code]


def make_room(host, body):
    r = call("post", "/rooms", host, json=body)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    ROOMS.append(code)
    return code


@pytest.fixture(scope="module", autouse=True)
def fund_and_cleanup():
    for i in range(1, 5):
        if bal(i) < 5000:
            call("post", "/promoter/adjust", "p", json={"user_id": UID[i], "amount": 10000, "type": "credit", "note": "TEST_fund"})
    yield
    for code in ROOMS:
        for i in range(1, 5):
            call("post", f"/rooms/{code}/leave", i)


# ---- truco cash rake
class TestTrucoRake:
    def test_truco_2p_forfeit_rake(self):
        code = make_room(1, {"game": "truco", "variant": "paulista", "stake": 100, "players": 2})
        assert call("get", f"/rooms/{code}", 1).json()["rake_percent"] == 1
        assert call("post", f"/rooms/{code}/join", 2, json={}).status_code == 200
        b1, bp = bal(1), bal("p")
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        assert call("post", f"/rooms/{code}/leave", 2).status_code == 200
        v = call("get", f"/rooms/{code}", 1).json()
        assert v["status"] == "waiting" and v["state"] is None  # loser left -> room reset for rematch
        assert bal(1) - b1 == 98  # stake taken at start (-100) + 198 prize
        assert bal("p") - bp == 2
        txs = promoter_rake_txs(code)
        assert len(txs) == 1 and txs[0]["amount"] == 2

    def test_truco_4p_stake50_rake(self):
        code = make_room(1, {"game": "truco", "variant": "paulista", "stake": 50, "players": 4})
        for i in (2, 3, 4):
            assert call("post", f"/rooms/{code}/join", i, json={}).status_code == 200
        b = {i: bal(i) for i in (1, 2, 3, 4)}
        bp = bal("p")
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        v = call("get", f"/rooms/{code}", 1).json()
        seats = [int(s["user_id"][-1]) for s in v["seats"]]
        assert v["pot"] == 200
        loser = seats[1]  # seat 1 -> team 1 loses, team 0 (seats 0,2) wins
        assert call("post", f"/rooms/{code}/leave", loser).status_code == 200
        for s in (0, 2):
            assert bal(seats[s]) - b[seats[s]] == 49, f"winner seat {s}"  # -50 + 99
        for s in (1, 3):
            assert bal(seats[s]) - b[seats[s]] == -50
        assert bal("p") - bp == 2
        assert sum(t["amount"] for t in promoter_rake_txs(code)) == 2


# ---- poker cash rake
def play_allin(code, players):
    for _ in range(12):
        r = call("get", f"/rooms/{code}", players[0]).json()
        st = r["state"]
        if st.get("phase") != "playing" or st.get("turn") is None:
            return r
        who = int(r["seats"][st["turn"]]["user_id"][-1])
        res = call("post", f"/rooms/{code}/action", who, json={"action": "allin"})
        if res.status_code != 200:
            call("post", f"/rooms/{code}/action", who, json={"action": "call"})
    return call("get", f"/rooms/{code}", players[0]).json()


class TestPokerRake:
    def test_poker_allin_heads_up_rake20(self):
        code = make_room(1, {"game": "poker", "variant": "holdem", "stake": 10, "players": 2, "buy_in": 1000})
        assert call("post", f"/rooms/{code}/join", 2, json={"buy_in": 1000}).status_code == 200
        bp = bal("p")
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        r = play_allin(code, [1, 2])
        assert r["state"]["phase"] == "hand_over", r["state"]
        assert r["state"]["rake"] == 20
        stacks = [s["stack"] for s in r["seats"] if s]
        assert sum(stacks) == 1980
        assert sum(x["amount"] for x in r["state"]["results"]) == 1980
        assert bal("p") - bp == 20
        assert sum(t["amount"] for t in promoter_rake_txs(code)) == 20

    def test_poker_small_pot_no_rake(self):
        code = make_room(1, {"game": "poker", "variant": "holdem", "stake": 10, "players": 2, "buy_in": 1000})
        assert call("post", f"/rooms/{code}/join", 2, json={"buy_in": 1000}).status_code == 200
        bp = bal("p")
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        r = call("get", f"/rooms/{code}", 1).json()
        who = int(r["seats"][r["state"]["turn"]]["user_id"][-1])
        assert call("post", f"/rooms/{code}/action", who, json={"action": "fold"}).status_code == 200
        r = call("get", f"/rooms/{code}", 1).json()
        assert r["state"]["phase"] == "hand_over" and r["state"]["rake"] == 0
        assert sum(s["stack"] for s in r["seats"] if s) == 2000
        assert bal("p") == bp

    def test_poker_3p_side_pots_conserved(self):
        code = make_room(1, {"game": "poker", "variant": "holdem", "stake": 10, "players": 3, "buy_in": 1000})
        assert call("post", f"/rooms/{code}/join", 2, json={"buy_in": 500}).status_code == 200
        assert call("post", f"/rooms/{code}/join", 3, json={"buy_in": 200}).status_code == 200
        bp = bal("p")
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        r = play_allin(code, [1, 2, 3])
        assert r["state"]["phase"] == "hand_over", r["state"]
        rake = r["state"]["rake"]
        total = sum(s["stack"] for s in r["seats"] if s)
        print("3p rake", rake, "stacks", [s["stack"] for s in r["seats"]], "results", r["state"]["results"])
        assert total + rake == 1700
        assert bal("p") - bp == rake
        # contested pot is 500+500+200 = 1200 (A's 500 excess is uncalled) -> fair rake 12
        assert rake == 12, f"rake charged on uncalled chips: {rake}"


# ---- tournaments: no rake
class TestTournamentNoRake:
    def test_truco_tournament_no_rake(self):
        r = call("post", "/tournaments", "p", json={"name": "TEST_rk", "game": "truco", "variant": "paulista", "team_size": 1,
                                                    "max_players": 2, "entry_fee": 100, "bonus": 0, "prize_split": [100]})
        assert r.status_code == 200, r.text
        tid = r.json()["tid"]
        for i in (1, 2):
            assert call("post", f"/tournaments/{tid}/register", i).status_code == 200
        r = call("post", f"/tournaments/{tid}/start", "p")
        assert r.status_code == 200, r.text
        room = r.json()["bracket"][0][0]["room"]
        v = call("get", f"/rooms/{room}", 1).json()
        assert v["rake_percent"] == 0
        b = {i: bal(i) for i in (1, 2)}
        loser = int(v["seats"][0]["user_id"][-1])
        winner = 3 - loser
        call("post", f"/rooms/{room}/leave", loser)
        tv = call("get", f"/tournaments/{tid}", 1).json()
        assert tv["status"] == "finished" and tv["prize_pool"] == 200
        assert bal(winner) - b[winner] == 200
        assert promoter_rake_txs(room) == []

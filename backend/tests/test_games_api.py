"""Regression tests: auth, promoter, wallet, truco rooms, poker rooms (public URL)."""
import os
import time
import pytest
import requests
from dotenv import dotenv_values

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = BASE_URL + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}
H["p"] = {"Authorization": "Bearer test_token_promoter"}  # sole promoter (emersonmegane77@gmail.com)
# iter18: owner actions (adjust/tournament create) need PIN elevation headers
_EL = requests.post(API + "/admin/elevate", headers=H["p"], json={"pin": "135790"}).json()
H["p"] = H["p"] | {"X-Admin-Elevation": _EL.get("token", ""), "X-Admin-Pin": "135790"}
UID = {i: f"user_test{i}" for i in range(1, 5)}


def call(m, path, i=None, **kw):
    return getattr(requests, m)(API + path, headers=H[i] if i else {}, timeout=20, **kw)


def bal(i):
    return call("get", "/auth/me", i).json()["balance"]


@pytest.fixture(scope="module", autouse=True)
def fund():
    for i in range(1, 5):
        if bal(i) < 20000:
            call("post", "/promoter/adjust", "p", json={"user_id": UID[i], "amount": 20000, "type": "credit",
                                                     "note": "TEST_fund"})


# ---- auth
class TestAuth:
    def test_me_ok(self):
        r = call("get", "/auth/me", 1)
        assert r.status_code == 200 and r.json()["user_id"] == "user_test1" and r.json()["role"] == "player"

    def test_me_no_token(self):
        assert call("get", "/auth/me").status_code == 401

    def test_me_bad_token(self):
        assert requests.get(API + "/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401


# ---- promoter
class TestPromoter:
    def test_users_list_and_search(self):
        r = call("get", "/promoter/users", "p", params={"q": "tester2"})
        assert r.status_code == 200 and any(u["user_id"] == "user_test2" for u in r.json())

    def test_non_promoter_403(self):
        assert call("get", "/promoter/users", 2).status_code == 403
        assert call("post", "/promoter/adjust", 2, json={"user_id": UID[2], "amount": 5, "type": "credit"}).status_code == 403
        assert call("get", "/promoter/transactions", 2).status_code == 403

    def test_credit_debit_and_insufficient(self):
        b0 = bal(2)
        r = call("post", "/promoter/adjust", "p", json={"user_id": UID[2], "amount": 50, "type": "credit", "note": "TEST_c"})
        assert r.status_code == 200 and r.json()["balance"] == b0 + 50
        r = call("post", "/promoter/adjust", "p", json={"user_id": UID[2], "amount": 50, "type": "debit", "note": "TEST_d"})
        assert r.status_code == 200 and r.json()["balance"] == b0
        r = call("post", "/promoter/adjust", "p", json={"user_id": UID[2], "amount": b0 + 1, "type": "debit"})
        assert r.status_code == 400 and bal(2) == b0
        assert call("post", "/promoter/adjust", "p", json={"user_id": UID[2], "amount": 0, "type": "credit"}).status_code == 422
        assert call("post", "/promoter/adjust", "p", json={"user_id": "nobody", "amount": 1, "type": "credit"}).status_code == 404
        txs = call("get", "/promoter/transactions", "p", params={"user_id": UID[2]}).json()
        assert txs[0]["kind"] == "promoter_debit" and txs[1]["kind"] == "promoter_credit" and txs[0]["user_name"]

    def test_role_endpoint_removed_and_players_403(self):
        assert call("post", "/promoter/role", "p", json={"user_id": UID[4], "role": "promoter"}).status_code in (404, 405)
        for i in range(1, 5):
            assert call("get", "/promoter/users", i).status_code == 403


# ---- truco
def truco_room(n, variant="paulista", stake=100):
    r = call("post", "/rooms", 1, json={"game": "truco", "variant": variant, "stake": stake, "players": n})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    for i in range(2, n + 1):
        assert call("post", f"/rooms/{code}/join", i, json={}).status_code == 200
    return code


def seat_map(code):
    v = call("get", f"/rooms/{code}", 1).json()
    return {idx: int(s["user_id"][-1]) for idx, s in enumerate(v["seats"]) if s}


class TestTruco:
    def test_invalid_variant(self):
        assert call("post", "/rooms", 1, json={"game": "truco", "variant": "holdem", "stake": 10}).status_code == 400

    def test_start_rules_and_hidden_hands(self):
        r = call("post", "/rooms", 1, json={"game": "truco", "variant": "mineiro", "stake": 10, "players": 2})
        code = r.json()["code"]
        assert call("post", f"/rooms/{code}/start", 1).status_code == 400  # not full
        call("post", f"/rooms/{code}/join", 2, json={})
        assert call("post", f"/rooms/{code}/join", 3, json={}).status_code == 400  # full
        assert call("post", f"/rooms/{code}/start", 2).status_code == 403  # not host
        b1, b2 = bal(1), bal(2)
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        assert bal(1) == b1 - 10 and bal(2) == b2 - 10
        v = call("get", f"/rooms/{code}", 1).json()
        st = v["state"]
        assert "hands" not in st and len(st["my_hand"]) == 3 and st["vira"] is None and st["value"] == 2
        v2 = call("get", f"/rooms/{code}", 2).json()["state"]
        assert set(v2["my_hand"]).isdisjoint(st["my_hand"])
        # leave mid game = forfeit -> other wins pot
        b2 = bal(2)
        call("post", f"/rooms/{code}/leave", 1)
        assert bal(2) == b2 + 20
        tx = call("get", "/wallet/transactions", 2).json()["transactions"]
        assert tx[0]["kind"] == "truco_win" and tx[0]["amount"] == 20
        call("post", f"/rooms/{code}/leave", 2)

    def test_full_game_4p_truco_to_12_and_payout(self):
        code = truco_room(4, "paulista", 100)
        bals = {i: bal(i) for i in range(1, 5)}
        assert call("post", f"/rooms/{code}/start", 1).status_code == 200
        sm = seat_map(code)
        st = call("get", f"/rooms/{code}", 1).json()["state"]
        t = st["turn"]
        # out of turn play rejected
        other = sm[(t + 1) % 4]
        card = call("get", f"/rooms/{code}", other).json()["state"]["my_hand"][0]
        assert call("post", f"/rooms/{code}/action", other, json={"action": "play", "card": card}).status_code == 400
        # truco ladder up to 12: 3 -> 6 -> 9 -> 12
        assert call("post", f"/rooms/{code}/action", sm[t], json={"action": "truco"}).status_code == 200
        resp = sm[(t + 1) % 4]
        r = call("post", f"/rooms/{code}/action", resp, json={"action": "raise"})
        assert r.status_code == 200 and r.json()["state"]["value"] == 3 and r.json()["state"]["pending"]["value"] == 6
        assert call("post", f"/rooms/{code}/action", sm[t], json={"action": "raise"}).json()["state"]["pending"]["value"] == 9
        assert call("post", f"/rooms/{code}/action", resp, json={"action": "raise"}).json()["state"]["pending"]["value"] == 12
        r = call("post", f"/rooms/{code}/action", sm[t], json={"action": "accept"})
        assert r.status_code == 200 and r.json()["state"]["value"] == 12
        for _ in range(12):
            st = call("get", f"/rooms/{code}", 1).json()["state"]
            if st["phase"] != "playing":
                break
            u = sm[st["turn"]]
            c = call("get", f"/rooms/{code}", u).json()["state"]["my_hand"][0]
            assert call("post", f"/rooms/{code}/action", u, json={"action": "play", "card": c}).status_code == 200
        v = call("get", f"/rooms/{code}", 1).json()
        st = v["state"]
        if st["phase"] == "hand_over":  # tie hand (empate) -> no points
            pytest.skip("hand tied; payout not reached")
        assert st["phase"] == "game_over" and v["status"] == "finished" and 12 in st["scores"]
        w = st["winner_team"]
        for seat, u in sm.items():
            exp = bals[u] - 100 + ((400 - 400 * v["rake_percent"] // 100) // 2 if seat % 2 == w else 0)  # 1% house fee
            assert bal(u) == exp, (u, bal(u), exp)
        # rematch -> waiting
        r = call("post", f"/rooms/{code}/rematch", 1)
        assert r.status_code == 200 and r.json()["status"] == "waiting"
        for i in range(1, 5):
            call("post", f"/rooms/{code}/leave", i)

    def test_run_gives_points(self):
        code = truco_room(2, "paulista", 5)
        call("post", f"/rooms/{code}/start", 1)
        sm = seat_map(code)
        st = call("get", f"/rooms/{code}", 1).json()["state"]
        t = st["turn"]
        call("post", f"/rooms/{code}/action", sm[t], json={"action": "truco"})
        # same team cannot answer own truco
        assert call("post", f"/rooms/{code}/action", sm[t], json={"action": "accept"}).status_code == 400
        r = call("post", f"/rooms/{code}/action", sm[1 - t], json={"action": "run"})
        st = r.json()["state"]
        assert st["phase"] == "hand_over" and st["scores"][t % 2] == 1
        for i in (1, 2):
            call("post", f"/rooms/{code}/leave", i)


# ---- poker
def poker_room(variant, bb, buyins):
    r = call("post", "/rooms", 1, json={"game": "poker", "variant": variant, "stake": bb, "players": 6,
                                        "buy_in": buyins[0]})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    for k, amt in enumerate(buyins[1:], start=2):
        assert call("post", f"/rooms/{code}/join", k, json={"buy_in": amt}).status_code == 200
    return code


class TestPoker:
    def test_buyin_limits(self):
        r = call("post", "/rooms", 1, json={"game": "poker", "variant": "holdem", "stake": 10, "buy_in": 100})
        assert r.status_code == 400
        r = call("post", "/rooms", 1, json={"game": "poker", "variant": "holdem", "stake": 10, "buy_in": 2001})
        assert r.status_code == 400

    def test_heads_up_flow_and_cashout(self):
        b1, b2 = bal(1), bal(2)
        code = poker_room("holdem", 10, [500, 300])
        assert bal(1) == b1 - 500 and bal(2) == b2 - 300
        assert call("post", f"/rooms/{code}/start", 2).status_code == 403
        r = call("post", f"/rooms/{code}/start", 1)
        assert r.status_code == 200
        st = r.json()["state"]
        assert st["pot"] == 15 and st["turn"] == st["dealer"] == st["sb_seat"]
        assert st["players"][str(1 - r.json()["my_seat"])]["hole"] is None  # opponent hidden
        sm = seat_map(code)
        sb = sm[st["sb_seat"]]
        bbp = sm[st["bb_seat"]]
        assert call("post", f"/rooms/{code}/action", bbp, json={"action": "check"}).status_code == 400  # not turn
        assert call("post", f"/rooms/{code}/action", sb, json={"action": "check"}).status_code == 400  # must call
        assert call("post", f"/rooms/{code}/action", sb, json={"action": "raise", "amount": 15}).status_code == 400  # < min
        assert call("post", f"/rooms/{code}/action", sb, json={"action": "raise", "amount": 30}).status_code == 200
        r = call("post", f"/rooms/{code}/action", bbp, json={"action": "call"})
        st = r.json()["state"]
        assert st["street"] == "flop" and len(st["board"]) == 3 and st["pot"] == 60 and st["turn"] == st["bb_seat"]
        call("post", f"/rooms/{code}/action", bbp, json={"action": "check"})
        r = call("post", f"/rooms/{code}/action", sb, json={"action": "fold"})
        st = r.json()["state"]
        assert st["phase"] == "hand_over" and st["results"][0]["amount"] == 60
        seats = {int(s["user_id"][-1]): s["stack"] for s in r.json()["seats"] if s}
        assert sum(seats.values()) == 800
        time.sleep(6)
        st = call("get", f"/rooms/{code}", 1).json()["state"]
        assert st["hand_no"] == 2 and st["phase"] == "playing"
        # leave mid-hand -> cash out stack; other wins
        v = call("get", f"/rooms/{code}", 1).json()
        stack1 = next(s["stack"] for s in v["seats"] if s and s["user_id"] == UID[1])
        b1 = bal(1)
        assert call("post", f"/rooms/{code}/leave", 1).json()["ok"]
        assert bal(1) == b1 + stack1
        v = call("get", f"/rooms/{code}", 2).json()
        assert v["host_id"] == UID[2] and v["state"]["phase"] in ("hand_over", "waiting")
        b2 = bal(2)
        stack2 = next(s["stack"] for s in v["seats"] if s)
        call("post", f"/rooms/{code}/leave", 2)
        assert bal(2) == b2 + stack2
        tx = call("get", "/wallet/transactions", 2).json()["transactions"]
        assert tx[0]["kind"] == "poker_cashout"

    def test_omaha_pot_limit(self):
        code = poker_room("omaha", 10, [1000, 1000])
        r = call("post", f"/rooms/{code}/start", 1)
        st = r.json()["state"]
        sm = seat_map(code)
        sb = sm[st["sb_seat"]]
        me = call("get", f"/rooms/{code}", sb).json()["state"]
        assert len(me["players"][str(st["sb_seat"])]["hole"]) == 4
        assert me["me"]["max_raise_to"] == 30
        assert call("post", f"/rooms/{code}/action", sb, json={"action": "raise", "amount": 31}).status_code == 400
        assert call("post", f"/rooms/{code}/action", sb, json={"action": "allin"}).json()["state"]["current_bet"] == 30
        for i in (1, 2):
            call("post", f"/rooms/{code}/leave", i)

    def test_side_pots_chip_conservation(self):
        code = poker_room("holdem", 10, [200, 400, 1000])
        call("post", f"/rooms/{code}/start", 1)
        sm = seat_map(code)
        for _ in range(6):
            st = call("get", f"/rooms/{code}", 1).json()["state"]
            if st["phase"] != "playing" or st["turn"] is None:
                break
            u = sm[st["turn"]]
            to_call = call("get", f"/rooms/{code}", u).json()["state"]["me"]["to_call"]
            a = "allin"
            if st["players"][str(st["turn"])]["allin"]:
                break
            r = call("post", f"/rooms/{code}/action", u, json={"action": a})
            assert r.status_code == 200, r.text
        v = call("get", f"/rooms/{code}", 1).json()
        assert v["state"]["phase"] == "hand_over" and v["state"]["street"] == "showdown"
        rake = v["state"]["rake"]  # 1% house fee on cash pots
        # 600 of the 1000 stack is uncalled and returned (never raked); contested pot = 1000
        assert rake == 1000 * v["rake_percent"] // 100
        assert sum(s["stack"] for s in v["seats"] if s) + rake == 1600
        assert sum(x["amount"] for x in v["state"]["results"]) + rake + 600 == 1600
        for i in (1, 2, 3):
            call("post", f"/rooms/{code}/leave", i)


class TestWallet:
    def test_ledger_kinds(self):
        r = call("get", "/wallet/transactions", 1)
        assert r.status_code == 200
        kinds = {t["kind"] for t in r.json()["transactions"]}
        assert {"poker_buyin", "truco_stake"} <= kinds
        t = r.json()["transactions"][0]
        assert r.json()["balance"] == t["balance_after"]
        assert call("get", "/wallet/transactions").status_code == 401

# Iteration 19: Tigre da Sorte slot, daily win cap, two-step high-value chip adjust, tournament elevation, offline detection
import os
import time
import pytest
import requests


def _base():
    u = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
    if not u:
        for line in open("/app/frontend/.env"):
            if line.startswith("EXPO_PUBLIC_BACKEND_URL="):
                u = line.split("=", 1)[1].strip().strip('"')
    return u.rstrip("/") + "/api"


B = _base()
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
PIN = "135790"
PB = {"Authorization": "Bearer test_token_promoter"}


@pytest.fixture(scope="module")
def P():
    r = requests.post(B + "/admin/elevate", headers=PB, json={"pin": PIN})
    assert r.status_code == 200, r.text
    return PB | {"X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}


def bal(i):
    return requests.get(B + "/auth/me", headers=H[i]).json()["balance"]


def credit(P, i, amount, **extra):
    hdr = P | ({"X-Admin-Confirm": str(amount)} if amount >= 1000 else {})
    r = requests.post(B + "/promoter/adjust", headers=hdr, json={"user_id": f"user_test{i}", "amount": amount, "type": "credit", **extra})
    assert r.status_code == 200, r.text


# ---------------- slot basics
class TestSlot:
    def test_config(self):
        r = requests.get(B + "/slot/config", headers=H[7])
        assert r.status_code == 200
        d = r.json()
        assert d["enabled"] is True
        assert d["bets"] == [1, 2, 5, 10, 25, 50, 100]
        assert "daily_win_cap" in d and "daily_left" in d
        assert len(d["lines"]) == 5

    def test_spin_debits_and_shape(self, P):
        if bal(7) < 50:
            credit(P, 7, 200)
        b0 = bal(7)
        r = requests.post(B + "/slot/spin", headers=H[7], json={"bet": 5})
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d["grid"]) == 9
        for k in ("wins", "mult", "win", "balance", "raw_win", "capped", "capped_daily", "daily_left"):
            assert k in d
        assert d["balance"] == b0 - 5 + d["win"]
        assert d["win"] == d["raw_win"] or d["capped"]

    def test_bet_out_of_range(self):
        assert requests.post(B + "/slot/spin", headers=H[7], json={"bet": 101}).status_code == 400
        assert requests.post(B + "/slot/spin", headers=H[7], json={"bet": 0}).status_code in (400, 422)

    def test_insufficient_balance(self, P):
        # user 12: drain balance below 100 via promoter debit
        b = bal(12)
        if b >= 100:
            amt = b - 50
            hdr = P | ({"X-Admin-Confirm": str(amt)} if amt >= 1000 else {})
            r = requests.post(B + "/promoter/adjust", headers=hdr, json={"user_id": "user_test12", "amount": amt, "type": "debit"})
            assert r.status_code == 200, r.text
        r = requests.post(B + "/slot/spin", headers=H[12], json={"bet": 100})
        assert r.status_code == 400 and "Saldo" in r.json()["detail"]

    def test_history(self):
        r = requests.get(B + "/slot/history", headers=H[7])
        assert r.status_code == 200
        rows = r.json()
        assert isinstance(rows, list) and rows and "bet" in rows[0] and "_id" not in rows[0]

    def test_stats_needs_elevation(self, P):
        assert requests.get(B + "/admin/slot/stats", headers=PB).status_code == 423
        r = requests.get(B + "/admin/slot/stats", headers=P)
        assert r.status_code == 200
        d = r.json()
        for k in ("total", "today", "split", "config"):
            assert k in d
        assert d["total"]["house"] == d["total"]["bets"] - d["total"]["paid"]

    def test_feature_off_503(self, P):
        s = requests.get(B + "/admin/settings", headers=P).json()
        s.pop("_id", None)
        try:
            off = {**s, "features": {**s["features"], "slot": False}}
            r = requests.put(B + "/admin/settings", headers=P, json=off)
            assert r.status_code == 200, r.text
            assert requests.post(B + "/slot/spin", headers=H[7], json={"bet": 1}).status_code == 503
            assert requests.get(B + "/slot/config", headers=H[7]).json()["enabled"] is False
        finally:
            on = {**s, "features": {**s["features"], "slot": True}}
            r = requests.put(B + "/admin/settings", headers=P, json=on)
            assert r.status_code == 200, r.text
        assert requests.get(B + "/slot/config", headers=H[7]).json()["enabled"] is True


# ---------------- daily win cap
class TestDailyCap:
    def test_cap_never_exceeded(self, P):
        cfg = requests.get(B + "/slot/config", headers=H[8]).json()
        cap = cfg["daily_win_cap"]
        assert cap == 500
        won0 = cfg["won_today"]
        if bal(8) < 3000:
            credit(P, 8, 3000)
        total, capped_seen = won0, False
        for _ in range(80):
            r = requests.post(B + "/slot/spin", headers=H[8], json={"bet": 100})
            assert r.status_code == 200, r.text
            d = r.json()
            total += d["win"]
            assert d["won_today"] <= cap
            assert d["daily_left"] == cap - d["won_today"]
            if d["capped_daily"]:
                capped_seen = True
                assert d["raw_win"] > d["win"]
            if d["daily_left"] == 0 and capped_seen:
                break
        assert total <= cap
        print("won today", total, "capped_seen", capped_seen)


# ---------------- two-step high-value adjust
class TestStepUp:
    def test_promoter_high_value_428_then_ok(self, P):
        body = {"user_id": "user_test9", "amount": 1500, "type": "credit", "note": "TEST_stepup"}
        r = requests.post(B + "/promoter/adjust", headers=P, json=body)
        assert r.status_code == 428, r.text
        r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Confirm": "1499"}, json=body)
        assert r.status_code == 428
        r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Confirm": "1500", "X-Admin-Pin": "000000"}, json=body)
        assert r.status_code == 403
        b0 = bal(9)
        r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Confirm": "1500"}, json=body)
        assert r.status_code == 200, r.text
        assert bal(9) == b0 + 1500
        # revert
        r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Confirm": "1500"}, json={**body, "type": "debit"})
        assert r.status_code == 200

    def test_low_value_no_confirm(self, P):
        b0 = bal(9)
        r = requests.post(B + "/promoter/adjust", headers=P, json={"user_id": "user_test9", "amount": 50, "type": "credit"})
        assert r.status_code == 200, r.text
        assert bal(9) == b0 + 50
        r = requests.post(B + "/promoter/adjust", headers=P | {"X-Admin-Pin": "000000"}, json={"user_id": "user_test9", "amount": 50, "type": "credit"})
        assert r.status_code == 403

    def test_admin_users_adjust(self, P):
        body = {"amount": 1000, "type": "credit", "reason": "TEST_stepup admin"}
        r = requests.post(B + "/admin/users/user_test9/adjust", headers=P, json=body)
        assert r.status_code == 428, r.text
        r = requests.post(B + "/admin/users/user_test9/adjust", headers=P | {"X-Admin-Confirm": "1000"}, json=body)
        assert r.status_code == 200, r.text
        r = requests.post(B + "/admin/users/user_test9/adjust", headers=P | {"X-Admin-Confirm": "1000"}, json={**body, "type": "debit"})
        assert r.status_code == 200, r.text
        r = requests.post(B + "/admin/users/user_test9/adjust", headers=P, json={**body, "amount": 999})
        assert r.status_code == 200, r.text
        requests.post(B + "/admin/users/user_test9/adjust", headers=P, json={**body, "amount": 999, "type": "debit"})

    def test_settings_threshold_and_slot(self, P):
        s = requests.get(B + "/admin/settings", headers=P).json()
        s.pop("_id", None)
        assert s["high_value_threshold"] == 1000 and "slot" in s
        try:
            r = requests.put(B + "/admin/settings", headers=P, json={**s, "high_value_threshold": 2000, "slot": {**s["slot"], "rtp": 94}})
            assert r.status_code == 200, r.text
            g = requests.get(B + "/admin/settings", headers=P).json()
            assert g["high_value_threshold"] == 2000 and g["slot"]["rtp"] == 94
            assert requests.get(B + "/platform/status").json()["high_value_threshold"] == 2000
            bad = requests.put(B + "/admin/settings", headers=P, json={**s, "slot": {**s["slot"], "min_bet": 200, "max_bet": 100}})
            assert bad.status_code == 400
        finally:
            assert requests.put(B + "/admin/settings", headers=P, json=s).status_code == 200


# ---------------- tournament elevation
class TestTournamentElevation:
    def test_start_cancel_need_elevation(self, P):
        d = {"name": "TEST_elev19", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 4,
             "entry_fee": 0, "prize_split": [100], "starting_stack": 300, "big_blind": 20, "hands_per_level": 3}
        r = requests.post(B + "/tournaments", headers=P, json=d)
        assert r.status_code == 200, r.text
        tid = r.json()["tid"]
        assert requests.post(B + f"/tournaments/{tid}/start", headers=PB).status_code == 423
        assert requests.post(B + f"/tournaments/{tid}/cancel", headers=PB).status_code == 423
        r = requests.post(B + f"/tournaments/{tid}/cancel", headers=P)
        assert r.status_code == 200, r.text


# ---------------- offline detection for never-polling seated player
class TestOffline:
    def test_never_polling_player_stood_up(self, P):
        for i in (10, 11):
            if bal(i) < 400:
                credit(P, i, 500)
        r = requests.post(B + "/rooms", headers=H[10], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 4})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            j = requests.post(B + f"/rooms/{code}/join", headers=H[11], json={"buy_in": 200})
            assert j.status_code == 200, j.text
            # user 11 never polls again
            t0, gone = time.time(), None
            while time.time() - t0 < 25:
                v = requests.get(B + f"/rooms/{code}", headers=H[10]).json()
                if not any(x and x["user_id"] == "user_test11" for x in v["seats"]):
                    gone = time.time() - t0
                    break
                time.sleep(1)
            print("stood up after", gone)
            assert gone is not None and gone < 15
        finally:
            requests.post(B + f"/rooms/{code}/leave", headers=H[11])
            requests.post(B + f"/rooms/{code}/leave", headers=H[10])

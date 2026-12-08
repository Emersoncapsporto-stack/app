# Iteration 21: micro-stakes poker cash (centavos), decimal topup, insufficient balance, 9-seat + integer rake regression
import os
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
PB = {"Authorization": "Bearer test_token_promoter"}
PIN = "135790"


def me(h):
    return requests.get(B + "/auth/me", headers=h).json()


def cents_of(h):
    m = me(h)
    return round(m["balance"] * 100)


def leave_all(i):
    for r in requests.get(B + "/rooms/mine", headers=H[i]).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H[i])


def play_allin(code, a, b, uid_a):
    v = None
    for _ in range(30):
        v = requests.get(B + f"/rooms/{code}", headers=H[a]).json()
        requests.get(B + f"/rooms/{code}", headers=H[b])
        st = v["state"]
        if st.get("phase") != "playing":
            break
        h = H[a] if v["seats"][st["turn"]]["user_id"] == uid_a else H[b]
        requests.post(B + f"/rooms/{code}/action", headers=h, json={"action": "allin"})
    return v


@pytest.fixture(scope="module")
def P():
    r = requests.post(B + "/admin/elevate", headers=PB, json={"pin": PIN})
    assert r.status_code == 200, r.text
    return PB | {"X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}


# ---------- micro create / validation
class TestMicroCreate:
    def test_create_micro_room(self):
        leave_all(3)
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6,
                                                            "micro": "0.01/0.02", "buy_in": 1.5})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["cents"] is True and d["stake"] == 2
        assert d["min_buy_in"] == 100 and d["max_buy_in"] == 400
        my = [s for s in d["seats"] if s and s["user_id"] == "user_test3"][0]
        assert my["stack"] == 150
        requests.post(B + f"/rooms/{d['code']}/leave", headers=H[3])

    def test_buyin_too_low(self):
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 1,
                                                            "micro": "0.01/0.02", "buy_in": 0.5})
        assert r.status_code == 400
        assert r.json()["detail"] == "Buy-in deve ser entre 1,00 e 4,00"

    @pytest.mark.parametrize("micro,sb,bb,lo,hi", [("0.02/0.05", 2, 5, 100, 1000), ("0.05/0.10", 5, 10, 200, 2000)])
    def test_other_micro_levels(self, micro, sb, bb, lo, hi):
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 1, "micro": micro,
                                                            "buy_in": lo / 100})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["stake"] == bb and d["min_buy_in"] == lo and d["max_buy_in"] == hi
        assert d["state"]["sb"] == sb and d["state"]["bb"] == bb
        requests.post(B + f"/rooms/{d['code']}/leave", headers=H[3])

    def test_insufficient_balance_rejected(self):
        if me(H[12])["balance"] >= 1:
            pytest.skip("user 12 has balance")
        before = me(H[12])["balance"]
        r = requests.post(B + "/rooms", headers=H[12], json={"game": "poker", "variant": "holdem", "stake": 1,
                                                             "micro": "0.01/0.02", "buy_in": 1.0})
        assert r.status_code == 400 and "Saldo insuficiente" in r.json()["detail"]
        assert me(H[12])["balance"] == before


# ---------- micro full hand: exact centavos + rake
class TestMicroHand:
    def test_hand_centavos_exact(self):
        leave_all(3); leave_all(4)
        b3, b4, bp = cents_of(H[3]), cents_of(H[4]), cents_of(PB)
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6,
                                                            "micro": "0.01/0.02", "buy_in": 1.5})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        r = requests.post(B + f"/rooms/{code}/join", headers=H[4], json={"buy_in": 2.37})
        assert r.status_code == 200, r.text
        assert [s for s in r.json()["seats"] if s and s["user_id"] == "user_test4"][0]["stack"] == 237
        assert b3 - cents_of(H[3]) == 150 and b4 - cents_of(H[4]) == 237
        assert requests.post(B + f"/rooms/{code}/start", headers=H[3]).status_code == 200
        v = play_allin(code, 3, 4, "user_test3")
        stacks = [s["stack"] for s in v["seats"] if s]
        rake = v["state"].get("rake", 0)
        print("stacks", stacks, "rake", rake, "results", v["state"].get("results"))
        assert all(isinstance(x, int) for x in stacks)
        assert sum(stacks) + rake == 387
        # pot = 300 (150 matched each), rake floor(1%)=3
        assert rake == 3
        for i in (3, 4):
            requests.post(B + f"/rooms/{code}/leave", headers=H[i])
        d3, d4, dp = cents_of(H[3]) - b3, cents_of(H[4]) - b4, cents_of(PB) - bp
        print("deltas", d3, d4, dp)
        assert d3 + d4 == -rake
        assert dp == rake
        m3 = me(H[3])
        assert 0 <= m3["cents"] <= 99 and abs(m3["balance"] * 100 - round(m3["balance"] * 100)) < 1e-6


# ---------- decimal topup
class TestMicroTopup:
    def test_topup_decimal(self):
        leave_all(3)
        b3 = cents_of(H[3])
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 1,
                                                            "micro": "0.01/0.02", "buy_in": 1.0})
        code = r.json()["code"]
        r = requests.post(B + f"/rooms/{code}/topup", headers=H[3], json={"amount": 0.73})
        assert r.status_code == 200, r.text
        assert [s for s in r.json()["seats"] if s][0]["stack"] == 173
        assert b3 - cents_of(H[3]) == 173
        r = requests.post(B + f"/rooms/{code}/topup", headers=H[3], json={"amount": 3.0})
        assert r.status_code == 400 and "4,00" in r.json()["detail"]
        requests.post(B + f"/rooms/{code}/leave", headers=H[3])
        assert cents_of(H[3]) == b3


# ---------- regression: integer rooms, 9 seats, integer rake
class TestIntegerRegression:
    def test_9seat_create(self):
        leave_all(3)
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 9, "buy_in": 200})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["max_players"] == 9 and len(d["seats"]) == 9 and d["cents"] is False
        assert d["min_buy_in"] == 200 and d["max_buy_in"] == 2000
        requests.post(B + f"/rooms/{d['code']}/leave", headers=H[3])

    def test_integer_hand_rake(self):
        leave_all(3); leave_all(4)
        b3, b4, bp = me(H[3])["balance"], me(H[4])["balance"], me(PB)["balance"]
        r = requests.post(B + "/rooms", headers=H[3], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 2, "buy_in": 300})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        assert requests.post(B + f"/rooms/{code}/join", headers=H[4], json={"buy_in": 250}).status_code == 200
        assert requests.post(B + f"/rooms/{code}/start", headers=H[3]).status_code == 200
        v = play_allin(code, 3, 4, "user_test3")
        rake = v["state"].get("rake", 0)
        assert rake == 5  # floor(1% of 500)
        for i in (3, 4):
            requests.post(B + f"/rooms/{code}/leave", headers=H[i])
        d3, d4, dp = me(H[3])["balance"] - b3, me(H[4])["balance"] - b4, me(PB)["balance"] - bp
        assert round(d3 + d4, 2) == -5 and round(dp, 2) == 5

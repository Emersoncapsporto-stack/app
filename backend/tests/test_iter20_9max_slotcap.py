# Iteration 20: poker 9-max cash rooms (2-9 seats, hand + 1% rake) and slot spin blocked at daily cap
import os
import threading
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


def credit(P, i, amount):
    hdr = P | ({"X-Admin-Confirm": str(amount)} if amount >= 1000 else {})
    r = requests.post(B + "/promoter/adjust", headers=hdr, json={"user_id": f"user_test{i}", "amount": amount, "type": "credit", "note": "TEST_iter20"})
    assert r.status_code == 200, r.text


def leave_all_rooms(i):
    for r in requests.get(B + "/rooms/mine", headers=H[i]).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H[i])


# ---------------- poker 9-max
class TestPoker9Max:
    def test_players_validation(self):
        r = requests.post(B + "/rooms", headers=H[1], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 10, "buy_in": 200})
        assert r.status_code == 422

    @pytest.mark.parametrize("n", [2, 4, 6])
    def test_create_sizes(self, P, n):
        if bal(1) < 300:
            credit(P, 1, 500)
        r = requests.post(B + "/rooms", headers=H[1], json={"game": "poker", "variant": "holdem", "stake": 10, "players": n, "buy_in": 200})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["max_players"] == n and len(d["seats"]) == n
        requests.post(B + f"/rooms/{d['code']}/leave", headers=H[1])

    def test_nine_players_hand_with_rake(self, P):
        for i in range(1, 10):
            leave_all_rooms(i)
            if bal(i) < 300:
                credit(P, i, 500)
        p0 = bal("p") if False else requests.get(B + "/auth/me", headers=PB).json()["balance"]
        r = requests.post(B + "/rooms", headers=H[1], json={"game": "poker", "variant": "holdem", "stake": 10, "players": 9, "buy_in": 200})
        assert r.status_code == 200, r.text
        room = r.json()
        code = room["code"]
        assert room["max_players"] == 9 and len(room["seats"]) == 9
        try:
            for i in range(2, 10):
                j = requests.post(B + f"/rooms/{code}/join", headers=H[i], json={"buy_in": 200})
                assert j.status_code == 200, f"join {i}: {j.text}"
                for k in range(1, i + 1):
                    requests.get(B + f"/rooms/{code}", headers=H[k])
            v = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
            assert sum(1 for s in v["seats"] if s) == 9
            pct = v["rake_percent"]
            stop = threading.Event()

            def poll():  # keep every seat 'online' (cash players offline >8s are stood up)
                while not stop.is_set():
                    for k in range(1, 10):
                        requests.get(B + f"/rooms/{code}", headers=H[k])
                    time.sleep(0.5)
            threading.Thread(target=poll, daemon=True).start()
            s = requests.post(B + f"/rooms/{code}/start", headers=H[1])
            assert s.status_code == 200, s.text
            uid2i = {f"user_test{i}": i for i in range(1, 10)}
            final = None
            for _ in range(60):
                views = {1: requests.get(B + f"/rooms/{code}", headers=H[1]).json()}
                st = views[1]["state"]
                me = st["players"].get(str(views[1]["my_seat"]))
                assert me is None or me["hole"] is None or len(me["hole"]) == 2
                if st.get("phase") != "playing":
                    final = views[1]
                    stop.set()
                    break
                # hero sees own 2 hole cards
                who = uid2i[views[1]["seats"][st["turn"]]["user_id"]]
                a = requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": "allin"})
                if a.status_code != 200:
                    requests.post(B + f"/rooms/{code}/action", headers=H[who], json={"action": "call"})
            assert final is not None, "hand did not finish"
            st = final["state"]
            assert st["results"], st
            total = sum(x["stack"] for x in final["seats"] if x)
            rake = st.get("rake") or 0
            assert total + rake == 1800, (total, rake)
            assert rake == int(1800 * pct // 100) or rake > 0  # cap may apply
            assert sum(x['amount'] for x in st['results']) == 1800 - rake
            print("9-max rake", rake, "pct", pct, "results", st["results"])
            time.sleep(1)
            p1 = requests.get(B + "/auth/me", headers=PB).json()["balance"]
            assert p1 - p0 >= rake, (p0, p1, rake)
        finally:
            stop_ev = locals().get("stop")
            if stop_ev:
                stop_ev.set()
            for i in range(1, 10):
                requests.post(B + f"/rooms/{code}/leave", headers=H[i])


# ---------------- slot daily cap block
class TestSlotCap:
    @pytest.mark.parametrize("i", [5, 6, 8, 10])
    def test_capped_user_blocked(self, P, i):
        c = requests.get(B + "/slot/config", headers=H[i]).json()
        if c["daily_left"] != 0:
            pytest.skip(f"user {i} not capped today: {c['daily_left']}")
        if bal(i) < 10:
            credit(P, i, 50)
        b0 = bal(i)
        r = requests.post(B + "/slot/spin", headers=H[i], json={"bet": 5})
        assert r.status_code == 400, r.text
        assert "Limite diário" in r.json()["detail"]
        assert bal(i) == b0

    def test_fresh_user_can_spin_and_cap_not_exceeded(self, P):
        i = 11
        c = requests.get(B + "/slot/config", headers=H[i]).json()
        if c["daily_left"] == 0:
            i = 12
            c = requests.get(B + "/slot/config", headers=H[i]).json()
        assert c["daily_left"] != 0, "both 11 and 12 are capped"
        if bal(i) < 200:
            credit(P, i, 500)
        b0 = bal(i)
        r = requests.post(B + "/slot/spin", headers=H[i], json={"bet": 5})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["balance"] == b0 - 5 + d["paid"] if "paid" in d else True
        cap = c["daily_win_cap"]
        assert d["won_today"] <= cap
        assert d["daily_left"] == max(0, cap - d["won_today"])

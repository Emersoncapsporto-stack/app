# Iter38: poker Aposta bônus (POST /rooms/{code}/bonus) + Mostrar cartas (POST /rooms/{code}/show)
import time
import pytest
import requests

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}
A, Bt = "test_token_7", "test_token_8"


def wallet(t):
    r = requests.get(f"{B}/auth/me", headers=H(t), timeout=15)
    r.raise_for_status()
    j = r.json()
    return j.get("balance", j.get("wallet", j.get("user", {}).get("balance")))


def room(code, t):
    return requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=15).json()


def mk(variant="holdem", micro=None):
    body = {"game": "poker", "variant": variant, "stake": 2, "players": 2, "buy_in": 100}
    if micro:
        body["micro"] = micro
        body.pop("buy_in")
    r = requests.post(f"{B}/rooms", headers=H(A), json=body, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    j = requests.post(f"{B}/rooms/{code}/join", headers=H(Bt), json={"buy_in": 100 if not micro else None}, timeout=15)
    assert j.status_code == 200, j.text
    return code


def leave(code):
    for t in (Bt, A):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=15)


@pytest.fixture
def table():
    code = mk()
    s = requests.post(f"{B}/rooms/{code}/start", headers=H(A), timeout=15)
    assert s.status_code == 200, s.text
    yield code
    leave(code)


def actor_token(code):
    v = room(code, A)
    st = v["state"]
    return (A if st.get("turn") == v["my_seat"] else Bt), st


class TestBonus:
    def test_bonus_field_and_rules(self, table):
        v = room(table, A)
        assert v["bonus"]["max"] == 10 and v["bonus"]["pending"] is None
        assert requests.post(f"{B}/rooms/{table}/bonus", headers=H(A), json={"amount": 11}, timeout=15).status_code == 400
        w0 = wallet(A)
        r = requests.post(f"{B}/rooms/{table}/bonus", headers=H(A), json={"amount": 2}, timeout=15)
        assert r.status_code == 200, r.text
        assert wallet(A) == w0 - 2
        assert room(table, A)["bonus"]["pending"] == 2
        r2 = requests.post(f"{B}/rooms/{table}/bonus", headers=H(A), json={"amount": 2}, timeout=15)
        assert r2.status_code == 400

    def test_bonus_settles_next_hand(self, table):
        r = requests.post(f"{B}/rooms/{table}/bonus", headers=H(A), json={"amount": 1}, timeout=15)
        assert r.status_code == 200, r.text
        t, st = actor_token(table)
        h0 = st["hand_no"]
        assert requests.post(f"{B}/rooms/{table}/action", headers=H(t), json={"action": "fold", "amount": 0}, timeout=15).status_code == 200
        # natural flow: hand_over -> auto next hand after ~5s (tick)
        for _ in range(20):
            time.sleep(1)
            v = room(table, A)
            if (v["state"] or {}).get("hand_no", h0) > h0:
                break
        assert v["state"]["hand_no"] > h0, "next hand not started"
        print("bonus after next hand:", v["bonus"])
        assert v["bonus"]["pending"] is None, f"bonus not settled on next hand: {v['bonus']}"
        assert v["bonus"]["last"] and v["bonus"]["last"]["hand_no"] == v["state"]["hand_no"]

    def test_leave_refunds_pending(self):
        code = mk()
        requests.post(f"{B}/rooms/{code}/start", headers=H(A), timeout=15)
        w0 = wallet(Bt)
        assert requests.post(f"{B}/rooms/{code}/bonus", headers=H(Bt), json={"amount": 3}, timeout=15).status_code == 200
        assert wallet(Bt) == w0 - 3
        stack = next(s for s in room(code, Bt)["seats"] if s and s.get("user_id") == "user_test8") if False else None
        requests.post(f"{B}/rooms/{code}/leave", headers=H(Bt), timeout=15)
        w1 = wallet(Bt)
        # refund 3 + stack (<=100) returned; must be >= w0 - 100 + 3
        print("wallet before", w0, "after leave", w1)
        assert w1 >= w0 - 100 + 0 and (w1 - (w0 - 3)) >= 3
        requests.post(f"{B}/rooms/{code}/leave", headers=H(A), timeout=15)

    def test_bonus_rejected_on_omaha(self):
        code = mk("omaha")
        requests.post(f"{B}/rooms/{code}/start", headers=H(A), timeout=15)
        r = requests.post(f"{B}/rooms/{code}/bonus", headers=H(A), json={"amount": 1}, timeout=15)
        assert r.status_code == 400
        leave(code)


class TestShow:
    def test_show_only_after_fold(self, table):
        t, st = actor_token(table)
        other = Bt if t == A else A
        assert requests.post(f"{B}/rooms/{table}/show", headers=H(t), timeout=15).status_code == 400
        assert requests.post(f"{B}/rooms/{table}/action", headers=H(t), json={"action": "fold", "amount": 0}, timeout=15).status_code == 200
        r = requests.post(f"{B}/rooms/{table}/show", headers=H(t), timeout=15)
        assert r.status_code == 200, r.text
        v = room(table, other)
        myseat = room(table, t)["my_seat"]
        p = v["state"]["players"][str(myseat)]
        assert p["shown"] is True and p["hole"] and len(p["hole"]) == 2

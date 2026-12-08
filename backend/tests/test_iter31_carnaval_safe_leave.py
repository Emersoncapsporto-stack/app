# Iter31: Carnaval slot config/spin, shared free spin, safe all-in exit (leave during runout keeps pot share), normal leave folds
import time, requests, pytest

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
A, O = "test_token_7", "test_token_8"
H = lambda t: {"Authorization": f"Bearer {t}"}
TOK = {}


def bal(t):
    return requests.get(f"{B}/auth/me", headers=H(t), timeout=15).json()["balance"]


def get(code, t):
    return requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=15).json()


def act(code, t, action, amount=0):
    return requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": action, "amount": amount}, timeout=15)


def txs(t, room):
    r = requests.get(f"{B}/wallet/transactions", headers=H(t), timeout=15).json()["transactions"]
    return [x for x in r if x.get("room") == room]


# ---------------- Slot: Carnaval
class TestCarnavalSlot:
    def test_config(self):
        r = requests.get(f"{B}/slot/config", params={"game_id": "carnaval"}, headers=H(A), timeout=15)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["name"] == "Carnaval da Sorte"
        assert d["feature"] == "respin"
        assert d["wild"] == "arara"
        assert [s["id"] for s in d["symbols"]] == ["arara", "mascara", "pandeiro", "coco", "abacaxi", "caju", "confete"]

    def test_unknown_game_404(self):
        r = requests.get(f"{B}/slot/config", params={"game_id": "nope"}, headers=H(A), timeout=15)
        assert r.status_code == 404

    def test_spin_debit_credit(self):
        for _ in range(8):
            b0 = bal(A)
            r = requests.post(f"{B}/slot/spin", json={"bet": 1, "game": "carnaval"}, headers=H(A), timeout=20)
            assert r.status_code == 200, r.text
            d = r.json()
            assert len(d["grid"]) == 9
            ok = {"arara", "mascara", "pandeiro", "coco", "abacaxi", "caju", "confete", "blank"}
            assert set(d["grid"]) <= ok, d["grid"]
            assert abs(d["balance"] - (b0 - 1 + d["win"])) < 0.001, (b0, d)
            assert abs(bal(A) - d["balance"]) < 0.001

    def test_spin_other_games_regression(self):
        for g in ("tiger", "dragon"):
            r = requests.post(f"{B}/slot/spin", json={"bet": 1, "game": g}, headers=H(A), timeout=20)
            assert r.status_code == 200, (g, r.text)
            assert len(r.json()["grid"]) == 9

    def test_free_spin_shared(self):
        # use the free spin on carnaval (if available) -> no free spin on tiger/dragon
        c = requests.get(f"{B}/slot/config", params={"game_id": "carnaval"}, headers=H(O), timeout=15).json()
        if c["free_spin"]:
            r = requests.post(f"{B}/slot/spin", json={"bet": 1, "game": "carnaval", "free": True}, headers=H(O), timeout=20)
            assert r.status_code == 200, r.text
            assert r.json()["free_spin"] is False
        for g in ("tiger", "dragon", "carnaval"):
            assert requests.get(f"{B}/slot/config", params={"game_id": g}, headers=H(O), timeout=15).json()["free_spin"] is False
            r = requests.post(f"{B}/slot/spin", json={"bet": 1, "game": g, "free": True}, headers=H(O), timeout=20)
            assert r.status_code == 400, (g, r.text)


# ---------------- Poker cash: safe all-in exit
def make_room():
    for t in (A, O):
        me = requests.get(f"{B}/auth/me", headers=H(t), timeout=15).json()
        TOK[me["user_id"]] = t
    r = requests.post(f"{B}/rooms", headers=H(A), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 100}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert requests.post(f"{B}/rooms/{code}/join", headers=H(O), json={"buy_in": 100}, timeout=15).status_code == 200
    v = requests.post(f"{B}/rooms/{code}/start", headers=H(A), timeout=15).json()
    assert v["state"]["phase"] == "playing"
    return code


def wait_turn(code, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        va = get(code, A); get(code, O)
        if va["state"].get("phase") == "playing" and va["state"].get("turn") is not None:
            return va
        time.sleep(0.5)
    pytest.fail("no playable hand")


def seat_of(v, tok):
    for i, s in enumerate(v["seats"]):
        if s and TOK.get(s["user_id"]) == tok:
            return i
    return None


class TestSafeAllinLeave:
    def test_leave_during_runout_keeps_share(self):
        before = bal(A) + bal(O)
        a0 = bal(A)
        code = make_room()
        try:
            v = wait_turn(code)
            first = TOK[v["seats"][v["state"]["turn"]]["user_id"]]
            assert act(code, first, "allin").status_code == 200
            v2 = get(code, A)
            second = TOK[v2["seats"][v2["state"]["turn"]]["user_id"]]
            assert act(code, second, "call").status_code == 200
            v3 = get(code, O)
            assert v3["state"].get("runout") is True, v3["state"]
            sa = seat_of(v3, A)
            r = requests.post(f"{B}/rooms/{code}/leave", headers=H(A), timeout=15)
            assert r.status_code == 200, r.text
            j = r.json()
            print("LEAVE", j)
            assert j.get("ok") is True and j.get("pending") is True, j
            vb = get(code, O)
            assert vb["seats"][sa] is not None, "seat removed during runout"
            assert vb["state"]["players"][str(sa)]["folded"] is False, "A folded out of the pot"
            assert vb["state"]["phase"] == "playing"
            # after leaving, A's wallet unchanged until hand ends
            assert abs(bal(A) - (a0 - 100)) < 0.001
            # B keeps polling until A is cashed out
            end = time.time() + 20
            last_stack = None
            res = None
            while time.time() < end:
                vb = get(code, O)
                if vb["seats"][sa] is not None:
                    last_stack = vb["seats"][sa]["stack"]
                    res = vb["state"].get("last_result") or res
                else:
                    break
                time.sleep(0.4)
            print("A final stack seen", last_stack, "result", res)
            assert vb["seats"][sa] is None, "A not cashed out after hand"
            cash = [x for x in txs(A, code) if x["kind"] == "poker_cashout"]
            got = cash[0]["amount"] if cash else 0  # A lost the all-in -> stack 0, nothing to credit
            assert len(cash) <= 1, cash
            print("A cashout", got)
            assert abs(bal(A) - (a0 - 100 + got)) < 0.001
            if last_stack is not None:
                assert abs(got - last_stack) < 0.001
        finally:
            requests.post(f"{B}/rooms/{code}/leave", headers=H(O), timeout=15)
            requests.post(f"{B}/rooms/{code}/leave", headers=H(A), timeout=15)
        time.sleep(1)
        after = bal(A) + bal(O)
        rake = before - after
        print("before", before, "after", after, "rake", rake)
        assert 0 <= rake <= 20, f"chips not conserved: diff {rake}"

    def test_leave_not_allin_folds_and_cashes_out(self):
        a0 = bal(A)
        code = make_room()
        try:
            v = wait_turn(code)
            sa = seat_of(v, A)
            r = requests.post(f"{B}/rooms/{code}/leave", headers=H(A), timeout=15)
            assert r.status_code == 200, r.text
            assert not r.json().get("pending"), r.json()
            vb = get(code, O)
            assert vb["seats"][sa] is None
            cash = [x for x in txs(A, code) if x["kind"] == "poker_cashout"]
            assert len(cash) == 1, cash
            assert 96 <= cash[0]["amount"] <= 100, cash
            assert abs(bal(A) - (a0 - 100 + cash[0]["amount"])) < 0.001
        finally:
            requests.post(f"{B}/rooms/{code}/leave", headers=H(O), timeout=15)
            requests.post(f"{B}/rooms/{code}/leave", headers=H(A), timeout=15)

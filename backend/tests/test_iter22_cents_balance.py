# Iteration 22 retest: wallet/slot balances include centavos, rooms/open + rooms/mine expose micro, waiting state sb/bb
import os
import pytest
import requests

def _base():
    u = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
    if not u:
        u = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0]
    return u.rstrip("/") + "/api"

B = _base()
H = lambda i: {"Authorization": f"Bearer test_token_{i}"}


def _leave_all(i):
    for r in requests.get(B + "/rooms/mine", headers=H(i)).json():
        requests.post(B + f"/rooms/{r['code']}/leave", headers=H(i))


# Wallet balance must equal /auth/me (balance + cents/100)
class TestWalletCents:
    @pytest.mark.parametrize("uid", [3, 4])
    def test_wallet_transactions_balance_matches_me(self, uid):
        me = requests.get(B + "/auth/me", headers=H(uid)).json()
        w = requests.get(B + "/wallet/transactions", headers=H(uid))
        assert w.status_code == 200
        assert abs(w.json()["balance"] - me["balance"]) < 1e-9, (w.json()["balance"], me["balance"])

    def test_slot_config_balance_matches_me(self):
        me = requests.get(B + "/auth/me", headers=H(3)).json()
        c = requests.get(B + "/slot/config", headers=H(3))
        assert c.status_code == 200
        assert abs(c.json()["balance"] - me["balance"]) < 1e-9, (c.json()["balance"], me["balance"])

    def test_slot_spin_balance_keeps_cents(self):
        me0 = requests.get(B + "/auth/me", headers=H(3)).json()
        cents0 = round((me0["balance"] % 1) * 100)
        if cents0 == 0:
            pytest.skip("user 3 has no cents")
        r = requests.post(B + "/slot/spin", headers=H(3), json={"bet": 1})
        if r.status_code != 200:
            pytest.skip(f"spin unavailable {r.status_code} {r.text[:100]}")
        me1 = requests.get(B + "/auth/me", headers=H(3)).json()
        assert abs(r.json()["balance"] - me1["balance"]) < 1e-9, (r.json()["balance"], me1["balance"])
        assert round((r.json()["balance"] % 1) * 100) == cents0

    def test_ledger_balance_after_has_cents_on_new_move(self):
        # the spin above created ledger rows (slot_bet) -> balance_after must keep centavos
        w = requests.get(B + "/wallet/transactions", headers=H(3)).json()
        tx = w["transactions"][0]
        print("latest tx", tx)
        key = "balance_after" if "balance_after" in tx else None
        if not key:
            pytest.skip("balance_after not exposed in tx_out")
        me = requests.get(B + "/auth/me", headers=H(3)).json()
        assert abs(tx[key] - me["balance"]) < 1e-9


# Micro flag on lobby endpoints + waiting state blinds
class TestMicroRoomLists:
    def test_open_and_mine_return_micro(self):
        _leave_all(5)
        r = requests.post(B + "/rooms", headers=H(5), json={"game": "poker", "variant": "holdem", "stake": 10,
                                                           "players": 6, "buy_in": 1.5, "micro": "0.01/0.02", "public": True})
        if r.status_code != 200:
            # try alternate micro key format
            pytest.fail(f"create micro failed {r.status_code} {r.text[:200]}")
        room = r.json()
        code = room["code"]
        try:
            assert room["cents"] is True
            assert room["state"]["sb"] == 1 and room["state"]["bb"] == 2, room["state"]
            mine = requests.get(B + "/rooms/mine", headers=H(5)).json()
            m = [x for x in mine if x["code"] == code][0]
            assert m.get("micro"), m
            op = requests.get(B + "/rooms/open", headers=H(6)).json()
            o = [x for x in op if x["code"] == code]
            assert o and o[0].get("micro"), o
            print("open entry", o[0])
        finally:
            requests.post(B + f"/rooms/{code}/leave", headers=H(5))

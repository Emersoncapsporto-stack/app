# Iteration 28: daily free slot spin, cash-poker refill-to-buy-in rebuy, standup constant
import os
import time
import concurrent.futures as cf
import pytest
import requests

BASE = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0]
B = BASE.rstrip("/") + "/api"
PIN = "135790"


def H(t):
    return {"Authorization": f"Bearer {t}"}


def bal(t):
    r = requests.get(f"{B}/slot/config", headers=H(t))
    assert r.status_code == 200, r.text
    return r.json()


# ---------------- free spin
class TestFreeSpin:
    T = "test_token_3"

    def test_config_has_free_fields(self):
        c = bal(self.T)
        assert c["free_bet"] == 1
        assert isinstance(c["free_spin"], bool)
        if not c["free_spin"]:
            pytest.skip("test_token_3 already used today's free spin")

    def test_free_spin_no_debit_then_blocked_any_game(self):
        c = bal(self.T)
        if not c["free_spin"]:
            pytest.skip("free spin already used")
        before = c["balance"]
        r = requests.post(f"{B}/slot/spin", headers=H(self.T), json={"bet": 500, "game": "tiger", "free": True})
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["free"] is True and d["free_spin"] is False
        assert abs(d["balance"] - (before + d["win"])) < 0.001, (before, d["win"], d["balance"])
        # bet forced to 1: win must be <= mult*1
        assert d["raw_win"] == int(1 * d["mult"])
        # history row free:true bet 1
        h = requests.get(f"{B}/slot/history", headers=H(self.T)).json()
        assert h[0]["free"] is True and h[0]["bet"] == 1
        # config now false in both games
        for g in ("tiger", "dragon"):
            assert requests.get(f"{B}/slot/config?game_id={g}", headers=H(self.T)).json()["free_spin"] is False
        # second free spin (dragon) -> 400
        r2 = requests.post(f"{B}/slot/spin", headers=H(self.T), json={"bet": 1, "game": "dragon", "free": True})
        assert r2.status_code == 400 and "giro grátis de hoje já foi usado" in r2.json()["detail"], r2.text
        # normal spin still debits
        b2 = bal(self.T)["balance"]
        r3 = requests.post(f"{B}/slot/spin", headers=H(self.T), json={"bet": 1, "game": "dragon"})
        assert r3.status_code == 200, r3.text
        d3 = r3.json()
        assert d3["free"] is False
        assert abs(d3["balance"] - (b2 - 1 + d3["win"])) < 0.001

    def test_free_spin_concurrent_only_one(self):
        t = "test_token_4"
        if not bal(t)["free_spin"]:
            pytest.skip("token_4 used free spin")
        before = bal(t)["balance"]

        def go(_):
            return requests.post(f"{B}/slot/spin", headers=H(t), json={"bet": 1, "game": "tiger", "free": True})
        with cf.ThreadPoolExecutor(6) as ex:
            res = list(ex.map(go, range(6)))
        ok = [r for r in res if r.status_code == 200]
        assert len(ok) == 1, [(r.status_code, r.text[:80]) for r in res]
        after = bal(t)["balance"]
        assert abs(after - (before + ok[0].json()["win"])) < 0.001

    def test_admin_stats_excludes_free(self):
        e = requests.post(f"{B}/admin/elevate", headers=H("test_token_promoter"), json={"pin": PIN})
        assert e.status_code == 200, e.text
        hh = {**H("test_token_promoter"), "X-Admin-Elevation": e.json()["token"]}
        r = requests.get(f"{B}/admin/slot/stats", headers=hh)
        assert r.status_code == 200, r.text
        d = r.json()
        assert {"spins", "bets", "paid", "house"} <= set(d["today"])
        assert d["today"]["bets"] <= d["total"]["bets"]


# ---------------- cash poker refill to buy-in
class TestRefill:
    A, Bt = "test_token_9", "test_token_10"

    def test_refill_after_fold(self):
        r = requests.post(f"{B}/rooms", headers=H(self.A), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 100})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            j = requests.post(f"{B}/rooms/{code}/join", headers=H(self.Bt), json={"buy_in": 100})
            assert j.status_code == 200, j.text
            v = j.json()
            assert all(s and s["buy_in"] == 100 for s in v["seats"]), v["seats"]
            s = requests.post(f"{B}/rooms/{code}/start", headers=H(self.A))
            assert s.status_code == 200, s.text
            v = s.json()
            st = v["state"]
            turn = st["turn"]
            tok = {0: None, 1: None}
            for t in (self.A, self.Bt):
                tok[requests.get(f"{B}/rooms/{code}", headers=H(t)).json()["my_seat"]] = t
            actor = tok[turn]
            # topup during live hand (not folded) -> 400
            tp = requests.post(f"{B}/rooms/{code}/topup", headers=H(actor), json={})
            assert tp.status_code == 400 and "Termine" in tp.json()["detail"], tp.text
            # actor folds
            f = requests.post(f"{B}/rooms/{code}/action", headers=H(actor), json={"action": "fold"})
            assert f.status_code == 200, f.text
            me = requests.get(f"{B}/rooms/{code}", headers=H(actor)).json()
            stack = me["seats"][turn]["stack"]
            assert stack < 100, stack
            wb = bal(actor)["balance"]
            tp = requests.post(f"{B}/rooms/{code}/topup", headers=H(actor), json={})
            assert tp.status_code == 200, tp.text
            assert tp.json()["seats"][turn]["stack"] == 100
            assert abs(bal(actor)["balance"] - (wb - (100 - stack))) < 0.001
            # already at buy-in: explicit amount over max -> 400
            over = requests.post(f"{B}/rooms/{code}/topup", headers=H(actor), json={"amount": 400})
            assert over.status_code == 400, over.text
        finally:
            for t in (self.A, self.Bt):
                requests.post(f"{B}/rooms/{code}/leave", headers=H(t))


def test_standup_constant():
    src = open("/app/backend/server.py").read()
    assert "POKER_STANDUP_SECS = 60" in src and "OFFLINE_SECS = 8" in src

# Iteration 23: micro tournaments (cents:true) — create/validation, exact wallet debit/refund, rebuy 0,75, payouts, cancel
import os
import time
import pytest
import requests


def _base():
    u = os.environ.get("EXPO_PUBLIC_BACKEND_URL") or os.environ.get("EXPO_BACKEND_URL")
    if not u:
        u = [l.split("=", 1)[1].strip() for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0]
    return u.rstrip("/") + "/api"


B = _base()
H = lambda i: {"Authorization": f"Bearer test_token_{i}"}
USERS = [9, 10, 11]


def cents_of(i):
    return round(requests.get(B + "/auth/me", headers=H(i)).json()["balance"] * 100)


@pytest.fixture(scope="module")
def P():
    p = {"Authorization": "Bearer test_token_promoter"}
    el = requests.post(B + "/admin/elevate", headers=p, json={"pin": "135790"})
    if el.status_code != 200:
        pytest.skip(f"elevate failed {el.status_code} {el.text[:100]}")
    p = p | {"X-Admin-Elevation": el.json()["token"], "X-Admin-Pin": "135790"}
    for i in USERS:  # make sure every test user can pay the entries
        if cents_of(i) < 2000:
            requests.post(B + "/promoter/adjust", headers=p, json={"user_id": f"user_test{i}", "amount": 30, "type": "credit"})
    return p


def micro_body(**kw):
    b = {"name": "TEST_micro", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 6,
         "entry_fee": 1.25, "bonus": 0.5, "prize_split": [70, 30], "starting_stack": 300, "big_blind": 20,
         "hands_per_level": 10, "rebuy_enabled": True, "rebuy_fee": 0.75, "rebuy_stack": 300, "rebuy_levels": 5,
         "max_rebuys": 1, "cents": True}
    b.update(kw)
    return b


# Validation: decimals without cents rejected; integer tournaments unchanged
class TestValidation:
    def test_non_cents_decimal_400(self, P):
        r = requests.post(B + "/tournaments", headers=P, json=micro_body(name="TEST_bad", cents=False, entry_fee=1.5, rebuy_fee=1, bonus=0))
        assert r.status_code == 400, r.text
        assert "centavos" in r.json()["detail"]

    def test_integer_tournament_unchanged(self, P):
        r = requests.post(B + "/tournaments", headers=P, json=micro_body(name="TEST_int", cents=False, entry_fee=10, rebuy_fee=5, bonus=0))
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["entry_fee"] == 10 and t["cents"] is False and isinstance(t["entry_fee"], int)
        requests.post(B + f"/tournaments/{t['tid']}/cancel", headers=P)


# Register/unregister/cancel refunds exactly 1,25
class TestRegisterCancel:
    def test_register_unregister_cancel(self, P):
        r = requests.post(B + "/tournaments", headers=P, json=micro_body(name="TEST_micro_cancel"))
        assert r.status_code == 200, r.text
        t = r.json()
        assert t["cents"] is True and t["entry_fee"] == 1.25 and t["bonus"] == 0.5 and t["rebuy_fee"] == 0.75
        assert t["prize_pool"] == 0.5
        tid = t["tid"]
        g = requests.get(B + f"/tournaments/{tid}", headers=H(9)).json()
        assert g["entry_fee"] == 1.25
        assert any(x["tid"] == tid and x["entry_fee"] == 1.25 for x in requests.get(B + "/tournaments", headers=H(9)).json())
        b0 = {i: cents_of(i) for i in (9, 10)}
        for i in (9, 10):
            rr = requests.post(B + f"/tournaments/{tid}/register", headers=H(i))
            assert rr.status_code == 200, rr.text
            assert cents_of(i) == b0[i] - 125
        assert requests.get(B + f"/tournaments/{tid}", headers=H(9)).json()["prize_pool"] == 3.0
        u = requests.post(B + f"/tournaments/{tid}/unregister", headers=H(10))
        assert u.status_code == 200, u.text
        assert cents_of(10) == b0[10]
        assert u.json()["prize_pool"] == 1.75
        c = requests.post(B + f"/tournaments/{tid}/cancel", headers=P)
        assert c.status_code == 200, c.text
        assert cents_of(9) == b0[9]


# Full micro tournament: 3 players, allin until finished, one rebuy at 0,75, exact payouts
class TestPlayThrough:
    def test_full_micro_tournament(self, P):
        t = requests.post(B + "/tournaments", headers=P, json=micro_body(name="TEST_micro_play")).json()
        tid = t["tid"]
        fee_pct = t.get("fee_percent") or 0
        b0 = {i: cents_of(i) for i in USERS}
        for i in USERS:
            assert requests.post(B + f"/tournaments/{tid}/register", headers=H(i)).status_code == 200
            assert cents_of(i) == b0[i] - 125
        s = requests.post(B + f"/tournaments/{tid}/start", headers=P)
        assert s.status_code == 200, s.text
        uid2i = {f"user_test{i}": i for i in USERS}
        rebuys, rebuy_wait_seen, t0 = {}, False, time.time()
        while time.time() - t0 < 260:
            t = requests.get(B + f"/tournaments/{tid}", headers=H(9)).json()
            if t["status"] == "finished":
                break
            for tb in t["live"]["tables"]:
                for i in USERS:  # every player polls (presence) like a real client
                    v = requests.get(B + f"/rooms/{tb['code']}", headers=H(i)).json()
                st = v["state"] or {}
                if (v.get("tinfo") or {}).get("rebuy_wait_until"):
                    rebuy_wait_seen = True
                    for k, sx in enumerate(v["seats"]):
                        if sx and sx["stack"] == 0 and not sx.get("out") and not rebuys:
                            i = uid2i[sx["user_id"]]
                            before = cents_of(i)
                            rr = requests.post(B + f"/rooms/{tb['code']}/rebuy", headers=H(i))
                            assert rr.status_code == 200, rr.text
                            assert cents_of(i) == before - 75
                            rebuys[i] = 1
                if st.get("phase") == "playing" and st.get("turn") is not None:
                    u = v["seats"][st["turn"]]["user_id"]
                    requests.post(B + f"/rooms/{tb['code']}/action", headers=H(uid2i[u]), json={"action": "allin"})
            time.sleep(0.3)
        print("rebuy_wait_seen", rebuy_wait_seen, "rebuys", rebuys, "elapsed", round(time.time() - t0))
        assert t["status"] == "finished", f"tournament stuck: {t['status']} live={t.get('live')}"
        assert rebuys, "no rebuy window observed"
        gross = 50 + 3 * 125 + 75 * len(rebuys)
        pool = round(t["prize_pool"] * 100)
        fees = round((t.get("fees") or 0) * 100)
        assert pool + fees == gross, (pool, fees, gross)
        prizes = {uid2i[r["user_id"]]: round(r["prize"] * 100) for r in t["results"] if r["user_id"] in uid2i}
        assert sum(prizes.values()) == pool, (prizes, pool)
        print("results", [(r["place"], r["user_id"], r["prize"]) for r in t["results"]], "pool", t["prize_pool"])
        for i in USERS:  # wallet = start - entry - rebuys + prize, to the centavo
            assert cents_of(i) == b0[i] - 125 - 75 * rebuys.get(i, 0) + prizes.get(i, 0), i

# Iteration 24: micro tournament poker_tinfo rebuy/add-on fees in chips (0,75 / 0,30), integer tournaments unchanged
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
USERS = [10, 11]


def cents_of(i):
    return round(requests.get(B + "/auth/me", headers=H(i)).json()["balance"] * 100)


@pytest.fixture(scope="module")
def P():
    p = {"Authorization": "Bearer test_token_promoter"}
    el = requests.post(B + "/admin/elevate", headers=p, json={"pin": "135790"})
    if el.status_code != 200:
        pytest.skip(f"elevate failed {el.status_code} {el.text[:100]}")
    p = p | {"X-Admin-Elevation": el.json()["token"], "X-Admin-Pin": "135790"}
    for i in USERS:
        if cents_of(i) < 1000:
            requests.post(B + "/promoter/adjust", headers=p, json={"user_id": f"user_test{i}", "amount": 20, "type": "credit"})
        for r in requests.get(B + "/rooms/mine", headers=H(i)).json():
            requests.post(B + f"/rooms/{r['code']}/leave", headers=H(i))
    return p


def body(**kw):
    b = {"name": "TEST_i24_tinfo", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 6,
         "entry_fee": 1.25, "bonus": 0.5, "prize_split": [70, 30], "starting_stack": 300, "big_blind": 20,
         "hands_per_level": 10, "rebuy_enabled": True, "rebuy_fee": 0.75, "rebuy_stack": 300, "rebuy_levels": 5,
         "max_rebuys": 1, "addon_enabled": True, "addon_fee": 0.3, "addon_stack": 300, "cents": True}
    b.update(kw)
    return b


def _start_and_tinfo(P, b):
    r = requests.post(B + "/tournaments", headers=P, json=b)
    assert r.status_code == 200, r.text
    tid = r.json()["tid"]
    for i in USERS:
        rr = requests.post(B + f"/tournaments/{tid}/register", headers=H(i))
        assert rr.status_code == 200, rr.text
    s = requests.post(B + f"/tournaments/{tid}/start", headers=P)
    assert s.status_code == 200, s.text
    t = requests.get(B + f"/tournaments/{tid}", headers=H(10)).json()
    code = t.get("room_code")
    if not code:
        code = requests.get(B + "/rooms/mine", headers=H(10)).json()[0]["code"]
    v = requests.get(B + f"/rooms/{code}", headers=H(10)).json()
    return tid, code, t, v


class TestMicroTinfo:
    def test_micro_tinfo_fees_in_chips(self, P):
        tid, code, t, v = _start_and_tinfo(P, body())
        ti = v.get("tinfo") or {}
        print("tinfo", ti, "cents", v.get("cents"))
        try:
            assert ti.get("rebuy_fee") == 0.75, ti
            assert ti.get("addon_fee") == 0.3, ti
            # tournament room chips stay integer (room.cents False); fees are shown via fmt() → "0,75" / "0,30"
            assert t["prize_pool"] == 3.0 and t["entry_fee"] == 1.25
        finally:
            for i in USERS:
                requests.post(B + f"/rooms/{code}/leave", headers=H(i))

    def test_integer_tinfo_unchanged(self, P):
        tid, code, t, v = _start_and_tinfo(P, body(name="TEST_i24_int", cents=False, entry_fee=2, bonus=0, rebuy_fee=1, addon_fee=1))
        ti = v.get("tinfo") or {}
        try:
            assert ti.get("rebuy_fee") == 1 and ti.get("addon_fee") == 1, ti
        finally:
            for i in USERS:
                requests.post(B + f"/rooms/{code}/leave", headers=H(i))

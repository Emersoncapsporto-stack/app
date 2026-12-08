# Iteration 36: tournament add-on 1-minute window, rebuy-until-level, slot win_freq/prize_size admin controls
import sys
import time
import pytest
import requests
from dotenv import dotenv_values

B = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
PB = {"Authorization": "Bearer test_token_promoter"}
PIN = "135790"
sys.path.insert(0, "/app/backend")


# ---------- unit: addon_level formula
class TestAddonLevelUnit:
    def test_formula(self):
        from server import addon_level
        assert addon_level({"late_reg_levels": 2, "rebuy_levels": 5, "rebuy_enabled": True}) == 3
        assert addon_level({"late_reg_levels": 0, "rebuy_levels": 4, "rebuy_enabled": True}) == 5
        assert addon_level({"late_reg_levels": 0, "rebuy_levels": 4, "rebuy_enabled": False}) == 2


def room(code, i=1):
    return requests.get(f"{B}/rooms/{code}", headers=H[i], timeout=20).json()


def uid2i(uid):
    return int(uid.split("test")[-1])


# ---------- tournament add-on window
@pytest.fixture(scope="module")
def tourney():
    r = requests.post(f"{B}/tournaments", headers=elev(), json={
        "name": "TEST_addon_window", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 0,
        "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 2,
        "rebuy_enabled": True, "rebuy_fee": 0, "rebuy_stack": 1000, "rebuy_levels": 1, "max_rebuys": 2,
        "addon_enabled": True, "addon_fee": 0, "addon_stack": 500, "late_reg_levels": 1})
    assert r.status_code == 200, r.text
    tid = r.json()["tid"]
    for i in (1, 2):
        rr = requests.post(f"{B}/tournaments/{tid}/register", headers=H[i])
        assert rr.status_code == 200, rr.text
    rr = requests.post(f"{B}/tournaments/{tid}/start", headers=elev())
    assert rr.status_code == 200, rr.text
    code = rr.json()["room_code"]
    yield tid, code
    for i in (1, 2):
        requests.post(f"{B}/rooms/{code}/leave", headers=H[i])


class TestAddonWindow:
    def test_level1_closed(self, tourney):
        tid, code = tourney
        v = room(code)
        ti = v["tinfo"]
        print("L1 tinfo", {k: ti.get(k) for k in ("level", "addon_level", "addon_until", "addon_open", "rebuy_open")})
        assert ti["level"] == 1 and ti["addon_level"] == 2
        assert ti["addon_until"] is None and ti["addon_open"] is False
        r = requests.post(f"{B}/rooms/{code}/addon", headers=H[1])
        assert r.status_code == 400 and r.json()["detail"] == "Add-on indisponível neste nível"

    def test_reach_level2_opens_window(self, tourney):
        tid, code = tourney
        t0 = time.time()
        for _ in range(60):
            v = room(code)
            if v["tinfo"].get("level", 1) >= 2 and v["tinfo"].get("addon_until"):
                break
            st = v["state"]
            if st.get("phase") == "playing" and st.get("turn") is not None:
                who = uid2i(v["seats"][st["turn"]]["user_id"])
                requests.post(f"{B}/rooms/{code}/action", headers=H[who], json={"action": "fold"})
            time.sleep(1)
        ti = room(code)["tinfo"]
        print("L2 tinfo", {k: ti.get(k) for k in ("level", "addon_level", "addon_until", "addon_open", "rebuy_open")}, "elapsed", round(time.time() - t0))
        assert ti["level"] >= 2  # level 2 lasts only 2 hands (~10s), may already be 3
        assert ti["addon_until"] and 50 <= ti["addon_until"] - time.time() <= 61
        assert ti["addon_open"] is True
        assert ti["rebuy_open"] is False
        td = requests.get(f"{B}/tournaments/{tid}", headers=H[1]).json()
        assert td.get("addon_until") == ti["addon_until"]

    def test_addon_buy_in_window(self, tourney):
        tid, code = tourney
        r = requests.post(f"{B}/rooms/{code}/addon", headers=H[1])
        assert r.status_code == 200, r.text
        me = [s for s in r.json()["seats"] if s and s["user_id"] == "user_test1"][0]
        assert me["addon_used"] is True
        r2 = requests.post(f"{B}/rooms/{code}/addon", headers=H[1])
        assert r2.status_code == 400 and r2.json()["detail"] == "Você já fez o add-on"

    def test_rebuy_closed_after_level(self, tourney):
        tid, code = tourney
        r = requests.post(f"{B}/rooms/{code}/rebuy", headers=H[2])
        assert r.status_code == 400 and r.json()["detail"] == "Período de recompra encerrado"

    def test_addon_rejected_after_window(self, tourney):
        tid, code = tourney
        until = room(code)["tinfo"]["addon_until"]
        time.sleep(max(0, until - time.time()) + 1.5)
        r = requests.post(f"{B}/rooms/{code}/addon", headers=H[2])
        assert r.status_code == 400 and r.json()["detail"] == "Add-on indisponível neste nível"


# ---------- slot admin controls
def elev():
    r = requests.post(f"{B}/admin/elevate", headers=PB, json={"pin": PIN})
    assert r.status_code == 200, r.text
    return {**PB, "X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}


def set_slot(h, wf, ps):
    s = requests.get(f"{B}/admin/settings", headers=h).json()
    s["slot"]["win_freq"], s["slot"]["prize_size"] = wf, ps
    return requests.put(f"{B}/admin/settings", headers=h, json=s)


def ret(i, n, bet=10):
    from concurrent.futures import ThreadPoolExecutor

    def one(_):
        r = requests.post(f"{B}/slot/spin", headers=H[i], json={"bet": bet, "game": "tiger"}, timeout=30)
        assert r.status_code == 200, r.text
        return r.json()["raw_win"]
    with ThreadPoolExecutor(8) as ex:
        wins = list(ex.map(one, range(n)))
    return sum(wins) / (bet * n)


class TestSlotControls:
    def test_validation_bounds(self):
        h = elev()
        assert set_slot(h, 5, 100).status_code == 422
        assert set_slot(h, 100, 20).status_code == 422

    def test_persist_and_return_drop(self):
        h = elev()
        try:
            r = set_slot(h, 50, 50)
            assert r.status_code == 200, r.text
            s = requests.get(f"{B}/admin/settings", headers=h).json()["slot"]
            assert s["win_freq"] == 50 and s["prize_size"] == 50
            low = ret(1, 300)
            assert set_slot(h, 100, 100).status_code == 200
            high = ret(2, 300)
            print(f"RETURN 50/50={low:.3f} 100/100={high:.3f}")
            open("/tmp/iter36_slot_return.txt", "w").write(f"{low:.3f} {high:.3f}")
            assert low < high * 0.6
        finally:
            set_slot(h, 100, 100)
            s = requests.get(f"{B}/admin/settings", headers=h).json()["slot"]
            assert s["win_freq"] == 100 and s["prize_size"] == 100

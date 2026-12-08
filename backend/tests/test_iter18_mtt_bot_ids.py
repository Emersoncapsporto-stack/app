# Iteration 18: multi-table poker tournaments, truco bot takeover, public player IDs, regressions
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
UID2I = {f"user_test{i}": i for i in range(1, 13)}
PIN = "135790"


@pytest.fixture(scope="module")
def P():
    p = {"Authorization": "Bearer test_token_promoter"}
    r = requests.post(B + "/admin/elevate", headers=p, json={"pin": PIN})
    assert r.status_code == 200, r.text
    return p | {"X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}


def credit(P, i, amount):
    r = requests.post(B + "/promoter/adjust", headers=P, json={"user_id": f"user_test{i}", "amount": amount, "type": "credit"})
    assert r.status_code == 200, r.text


def mtt_payload(**kw):
    d = {"name": "TEST_MTT", "game": "poker", "variant": "holdem", "max_players": 0, "seats_per_table": 4,
         "entry_fee": 10, "prize_split": [50, 30, 20], "starting_stack": 300, "big_blind": 20, "hands_per_level": 3}
    d.update(kw)
    return d


def drive_tournament(tid, spt, max_steps=700, on_step=None):
    """All-in every turn until the tournament finishes. Asserts no table exceeds spt."""
    max_seen = 0
    my_rooms_ok = True
    for step in range(max_steps):
        t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
        if t["status"] == "finished":
            return t, max_seen
        if on_step:
            on_step(step, t)
        for tb in t["live"]["tables"]:
            v = requests.get(B + f"/rooms/{tb['code']}", headers=H[1]).json()
            occ = sum(1 for s in v["seats"] if s)
            max_seen = max(max_seen, occ, tb["players"])
            assert occ <= spt, f"table {tb['code']} has {occ} seats > {spt}"
            st = v["state"]
            if st.get("phase") == "playing" and st.get("turn") is not None:
                u = v["seats"][st["turn"]]["user_id"]
                requests.post(B + f"/rooms/{tb['code']}/action", headers=H[UID2I[u]], json={"action": "allin"})
        time.sleep(0.3)
    pytest.fail("tournament did not finish")


# --- Player public numeric IDs ---
class TestPlayerNumber:
    def test_me_has_player_number(self):
        r = requests.get(B + "/auth/me", headers={"Authorization": "Bearer test_token_promoter"})
        assert r.status_code == 200
        assert r.json()["player_number"] == 1
        nums = set()
        for i in range(1, 13):
            n = requests.get(B + "/auth/me", headers=H[i]).json()["player_number"]
            assert isinstance(n, int) and n > 1
            nums.add(n)
        assert len(nums) == 12

    def test_promoter_search_hash(self, P):
        r = requests.get(B + "/promoter/users", headers=P, params={"q": "#3"})
        assert r.status_code == 200
        d = r.json()
        assert len(d) == 1 and d[0]["player_number"] == 3
        r2 = requests.get(B + "/promoter/users", headers=P, params={"q": "3"}).json()
        assert [u["player_number"] for u in r2] == [3]

    def test_admin_search(self, P):
        r = requests.get(B + "/admin/users", headers=P, params={"q": "3"})
        assert r.status_code == 200, r.text
        d = r.json()
        assert len(d) == 1 and d[0].get("player_number") == 3

    def test_admin_search_requires_elevation(self):
        r = requests.get(B + "/admin/users", headers={"Authorization": "Bearer test_token_promoter"}, params={"q": "3"})
        assert r.status_code in (401, 403, 423)

    def test_profile_cannot_change_number(self):
        before = requests.get(B + "/auth/me", headers=H[5]).json()
        r = requests.patch(B + "/me", headers=H[5], json={"name": before["name"], "player_number": 999})
        assert r.status_code in (200, 422)
        after = requests.get(B + "/auth/me", headers=H[5]).json()
        assert after["player_number"] == before["player_number"]


# --- Tournament validation ---
class TestTournamentValidation:
    @pytest.mark.parametrize("spt,ok", [(1, False), (10, False), (2, True), (9, True)])
    def test_seats_per_table_bounds(self, P, spt, ok):
        r = requests.post(B + "/tournaments", headers=P, json=mtt_payload(seats_per_table=spt, entry_fee=0))
        if ok:
            assert r.status_code == 200, r.text
            assert r.json()["seats_per_table"] == spt
            requests.post(B + f"/tournaments/{r.json()['tid']}/cancel", headers=P)
        else:
            assert r.status_code == 422

    def test_truco_max_32(self, P):
        base = {"name": "TEST_TRUCO", "game": "truco", "variant": "paulista", "team_size": 1, "entry_fee": 0, "prize_split": [100]}
        assert requests.post(B + "/tournaments", headers=P, json=base | {"max_players": 33}).status_code == 400
        r = requests.post(B + "/tournaments", headers=P, json=base | {"max_players": 32})
        assert r.status_code == 200, r.text
        requests.post(B + f"/tournaments/{r.json()['tid']}/cancel", headers=P)

    def test_create_requires_elevation(self):
        r = requests.post(B + "/tournaments", headers={"Authorization": "Bearer test_token_promoter"}, json=mtt_payload())
        assert r.status_code in (401, 403, 423)


# --- Multi-table tournament full flow ---
class TestMTT:
    def test_mtt_11_players_4_per_table(self, P):
        for i in range(1, 12):
            credit(P, i, 20)
        r = requests.post(B + "/tournaments", headers=P, json=mtt_payload())
        assert r.status_code == 200, r.text
        tid = r.json()["tid"]
        for i in range(1, 12):
            rr = requests.post(B + f"/tournaments/{tid}/register", headers=H[i])
            assert rr.status_code == 200, rr.text
        t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
        assert t["prize_pool"] == 110
        st = requests.post(B + f"/tournaments/{tid}/start", headers=P)
        assert st.status_code == 200, st.text
        t = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()
        live = t["live"]
        for k in ("active_tables", "remaining", "avg_stack", "level", "bb", "tables"):
            assert k in live
        assert live["active_tables"] == 3
        assert sorted(x["players"] for x in live["tables"]) == [3, 4, 4]
        assert live["remaining"] == 11 and live["avg_stack"] == 300
        codes = {x["code"] for x in live["tables"]}
        for i in range(1, 12):
            mr = requests.get(B + f"/tournaments/{tid}", headers=H[i]).json().get("my_room")
            assert mr in codes, f"player {i} my_room={mr}"
        assert requests.get(B + f"/tournaments/{tid}", headers=H[12]).json().get("my_room") is None
        final, max_seen = drive_tournament(tid, 4)
        assert max_seen <= 4
        places = sorted(x["place"] for x in final["results"])
        assert places == list(range(1, 12))
        prizes = {x["place"]: x["prize"] for x in final["results"]}
        pool = final["prize_pool"]
        assert prizes[1] + prizes[2] + prizes[3] == pool
        assert prizes[1] >= prizes[2] >= prizes[3] > 0


# --- Late registration while running ---
class TestLateReg:
    def test_late_registration_queue_then_seated(self, P):
        for i in range(1, 7):
            credit(P, i, 20)
        r = requests.post(B + "/tournaments", headers=P, json=mtt_payload(name="TEST_LATE", seats_per_table=2,
                                                                           late_reg_levels=2, hands_per_level=6))
        tid = r.json()["tid"]
        for i in range(1, 5):
            assert requests.post(B + f"/tournaments/{tid}/register", headers=H[i]).status_code == 200
        assert requests.post(B + f"/tournaments/{tid}/start", headers=P).status_code == 200
        pool0 = requests.get(B + f"/tournaments/{tid}", headers=H[1]).json()["prize_pool"]
        lr = requests.post(B + f"/tournaments/{tid}/register", headers=H[5])
        assert lr.status_code == 200, lr.text
        t = requests.get(B + f"/tournaments/{tid}", headers=H[5]).json()
        assert t["prize_pool"] > pool0
        assert t["live"]["queue"] >= 1 or t.get("my_room")
        seen = {"seated": False}

        def chk(step, tt):
            if requests.get(B + f"/tournaments/{tid}", headers=H[5]).json().get("my_room"):
                seen["seated"] = True

        final, _ = drive_tournament(tid, 2, on_step=chk)
        assert seen["seated"], "late registrant never seated"
        assert len(final["results"]) == 5


# --- Truco bot takeover ---
class TestTrucoBot:
    def test_bot_takeover_and_resume(self, P):
        credit(P, 1, 10)
        credit(P, 2, 10)
        code = requests.post(B + "/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 5, "players": 2}).json()["code"]
        assert requests.post(B + f"/rooms/{code}/join", headers=H[2], json={}).status_code == 200
        assert requests.post(B + f"/rooms/{code}/start", headers=H[1]).status_code == 200
        t0 = time.time()
        took = None
        bot_seat = None
        while time.time() - t0 < 30:
            v = requests.get(B + f"/rooms/{code}", headers=H[1]).json()
            st = v["state"]
            me = v["my_seat"]
            if st.get("bots"):
                took = time.time() - t0
                bot_seat = st["bots"][0]
                break
            # user1 plays normally
            if st["phase"] == "playing" and st["turn"] == me and not st.get("pending") and not st.get("onze") and st["my_hand"]:
                requests.post(B + f"/rooms/{code}/action", headers=H[1], json={"action": "play", "card": st["my_hand"][0]})
            time.sleep(0.5)
        assert took is not None, "bot never took over"
        assert 7 <= took <= 22, f"bot took over after {took}s"
        v2 = requests.get(B + f"/rooms/{code}", headers=H[2]).json()
        assert v2["my_seat"] == bot_seat
        r = requests.post(B + f"/rooms/{code}/resume", headers=H[2])
        assert r.status_code == 200, r.text
        assert bot_seat not in r.json()["state"]["bots"]
        requests.post(B + f"/rooms/{code}/leave", headers=H[1])
        requests.post(B + f"/rooms/{code}/leave", headers=H[2])

# Iter17: governance (PIN elevation, settings, roles, agents, feature switches), wallet requests, truco engine, poker view/topup, tournaments
import os, sys, time, copy, pytest, requests
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/app/backend")
import truco  # noqa: E402

B = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or [l.split("=", 1)[1].strip().strip('"') for l in open("/app/frontend/.env")
                                                    if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0]).rstrip("/") + "/api"
PIN = "135790"
OWNER = {"Authorization": "Bearer test_token_promoter"}


def h(i):
    return {"Authorization": f"Bearer test_token_{i}"}


@pytest.fixture(scope="module")
def elev():
    r = requests.post(f"{B}/admin/elevate", headers=OWNER, json={"pin": PIN})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["token"] and d["expires_in"] == 900
    return {**OWNER, "X-Admin-Elevation": d["token"]}


@pytest.fixture(scope="module")
def crit(elev):
    return {**elev, "X-Admin-Pin": PIN}


# ---------------- security / elevation
class TestSecurity:
    def test_player_forbidden(self):
        for p in ("/admin/settings", "/admin/monitor", "/admin/audit", "/admin/security"):
            assert requests.get(f"{B}{p}", headers=h(1)).status_code == 403, p
        assert requests.post(f"{B}/admin/elevate", headers=h(1), json={"pin": PIN}).status_code == 403

    def test_settings_without_elevation_423(self):
        r = requests.get(f"{B}/admin/settings", headers=OWNER)
        assert r.status_code == 423

    def test_put_settings_wrong_pin_403(self, elev):
        s = requests.get(f"{B}/admin/settings", headers=elev).json()
        r = requests.put(f"{B}/admin/settings", headers={**elev, "X-Admin-Pin": "000000"}, json=s)
        assert r.status_code == 403
        r = requests.put(f"{B}/admin/settings", headers=OWNER | {"X-Admin-Pin": PIN}, json=s)
        assert r.status_code == 423
        # a correct pin clears the fail counter
        r = requests.put(f"{B}/admin/settings", headers={**elev, "X-Admin-Pin": PIN}, json=s)
        assert r.status_code == 200

    def test_monitor_audit_security(self, elev):
        m = requests.get(f"{B}/admin/monitor", headers=elev)
        assert m.status_code == 200
        for k in ("rooms", "tournaments", "rake_24h", "split", "users"):
            assert k in m.json()
        a = requests.get(f"{B}/admin/audit", headers=elev)
        assert a.status_code == 200 and isinstance(a.json(), list)
        s = requests.get(f"{B}/admin/security", headers=elev)
        assert s.status_code == 200 and any(x["action"] == "security.admin_login" for x in s.json())
        st = requests.get(f"{B}/admin/security/status", headers=elev).json()
        assert st["pin_set"] and st["elevated"] and st["role"] == "owner"

    def test_promoter_adjust_requires_pin(self, crit):
        r = requests.post(f"{B}/promoter/adjust", headers=OWNER, json={"user_id": "user_test1", "amount": 1, "type": "credit"})
        assert r.status_code == 423
        r = requests.post(f"{B}/promoter/adjust", headers=crit, json={"user_id": "user_test1", "amount": 1, "type": "credit", "note": "TEST_"})
        assert r.status_code == 200, r.text
        requests.post(f"{B}/promoter/adjust", headers=crit, json={"user_id": "user_test1", "amount": 1, "type": "debit", "note": "TEST_"})


# ---------------- settings + feature switches
class TestSettings:
    def test_split_must_sum_100(self, elev, crit):
        s = requests.get(f"{B}/admin/settings", headers=elev).json()
        bad = copy.deepcopy(s); bad["split_owner"] = 10
        assert requests.put(f"{B}/admin/settings", headers=crit, json=bad).status_code == 400

    def test_truco_feature_switch(self, elev, crit):
        s = requests.get(f"{B}/admin/settings", headers=elev).json()
        off = copy.deepcopy(s); off["features"]["truco"] = False
        try:
            assert requests.put(f"{B}/admin/settings", headers=crit, json=off).status_code == 200
            assert requests.get(f"{B}/platform/status").json()["features"]["truco"] is False
            r = requests.post(f"{B}/rooms", headers=h(3), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2})
            assert r.status_code == 503, r.text
        finally:
            on = copy.deepcopy(s); on["features"]["truco"] = True
            assert requests.put(f"{B}/admin/settings", headers=crit, json=on).status_code == 200
        assert requests.get(f"{B}/platform/status").json()["features"]["truco"] is True

    def test_platform_status_public(self):
        d = requests.get(f"{B}/platform/status").json()
        assert {"features", "rake_percent", "truco_fee_percent", "apk_url"} <= set(d)


# ---------------- agents & chip requests
class TestAgentsAndRequests:
    def test_agent_flow(self, elev, crit):
        r = requests.post(f"{B}/admin/agents", headers=elev, json={"user_id": "user_test3", "code": "TESTAG3", "commission_pct": 10, "credit_limit": 50})
        assert r.status_code == 403  # missing X-Admin-Pin -> critical
        r = requests.post(f"{B}/admin/agents", headers=crit, json={"user_id": "user_test3", "code": "TESTAG3", "commission_pct": 10, "credit_limit": 50})
        assert r.status_code == 200, r.text
        assert requests.get(f"{B}/admin/me", headers=h(3)).json()["role"] == "agent"
        me4 = requests.get(f"{B}/auth/me", headers=h(4)).json()
        if not me4.get("agent_id"):
            r = requests.post(f"{B}/agent/link", headers=h(4), json={"code": "testag3"})
            assert r.status_code == 200, r.text
        a = requests.get(f"{B}/agent/me", headers=h(3))
        assert a.status_code == 200
        assert any(p["user_id"] == "user_test4" for p in a.json()["players_list"])
        assert requests.get(f"{B}/me/stats", headers=h(4)).json()["agent"]["code"] == "TESTAG3"
        # chip request -> agent approves (credit within limit)
        bal = requests.get(f"{B}/wallet/transactions", headers=h(4)).json()["balance"]
        rq = requests.post(f"{B}/wallet/request", headers=h(4), json={"type": "deposit", "amount": 2, "note": "TEST_"})
        assert rq.status_code == 200 and rq.json()["status"] == "pending"
        rid = rq.json()["req_id"]
        assert any(x["req_id"] == rid for x in requests.get(f"{B}/staff/requests", headers=h(3)).json())
        assert requests.get(f"{B}/staff/requests", headers=h(1)).status_code == 403
        assert requests.post(f"{B}/staff/requests/{rid}", headers=h(3), json={"approve": True}).status_code == 200
        assert requests.get(f"{B}/wallet/transactions", headers=h(4)).json()["balance"] == bal + 2
        # withdraw request rejected by agent
        rq = requests.post(f"{B}/wallet/request", headers=h(4), json={"type": "withdraw", "amount": 2})
        rid = rq.json()["req_id"]
        assert requests.post(f"{B}/staff/requests/{rid}", headers=h(3), json={"approve": True}).status_code == 200
        assert requests.get(f"{B}/wallet/transactions", headers=h(4)).json()["balance"] == bal

    def test_withdraw_over_balance(self):
        assert requests.post(f"{B}/wallet/request", headers=h(1), json={"type": "withdraw", "amount": 99_999_999}).status_code == 400

    def test_stats_shape(self):
        d = requests.get(f"{B}/me/stats", headers=h(1)).json()
        for k in ("truco_games", "truco_wins", "truco_rate", "poker_tournaments", "poker_itm", "poker_cash_net"):
            assert isinstance(d[k], int)


# ---------------- truco engine unit
def _g(scores, n=2):
    g = {"variant": "paulista"}
    truco.start_game(g, n)
    g["scores"] = scores
    truco.deal_hand(g)
    return g


class TestTrucoEngine:
    def test_mao_de_onze_run(self):
        g = _g([11, 5])
        assert g["onze"] == {"team": 0} and g["locked"] and g["value"] == 3
        with pytest.raises(ValueError):
            truco.act(g, g["turn"], "play", g["hands"][str(g["turn"])][0])
        with pytest.raises(ValueError):
            truco.act(g, 1, "onze_run")
        truco.act(g, 0, "onze_run")
        assert g["scores"] == [11, 6] and g["last_result"]["reason"] == "correu_onze"

    def test_mao_de_onze_play_no_truco(self):
        g = _g([3, 11])
        truco.act(g, 1, "onze_play")
        assert g["onze"] is None and g["value"] == 3
        with pytest.raises(ValueError):
            truco.act(g, g["turn"], "truco")

    def test_partner_hand_visible_4p(self):
        g = _g([11, 0], n=4)
        assert truco.view(g, 0)["partner_hand"] == g["hands"]["2"]
        assert truco.view(g, 1)["partner_hand"] is None

    def test_covered_rules(self):
        g = _g([0, 0])
        s = g["turn"]
        with pytest.raises(ValueError):
            truco.act(g, s, "play", g["hands"][str(s)][0], covered=True)
        g["tricks"] = [0]
        c = g["hands"][str(s)][0]
        truco.act(g, s, "play", c, covered=True)
        assert truco.view(g, 1 - s)["played"][0]["card"] is None
        assert truco.view(g, s)["played"][0]["card"] == c

    def test_tie_rules(self):
        hw = truco._hand_winner
        assert hw([-1, 0]) == 0 and hw([1, -1]) == 1 and hw([0, 1, -1]) == 0
        assert hw([-1, -1]) is None and hw([-1, -1, 1]) == 1 and hw([-1, -1, -1]) == -1


# ---------------- truco API: covered rejected in 1st trick
class TestTrucoApi:
    def test_cover_first_trick_rejected(self):
        r = requests.post(f"{B}/rooms", headers=h(1), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            requests.post(f"{B}/rooms/{code}/join", headers=h(2), json={})
            assert requests.post(f"{B}/rooms/{code}/start", headers=h(1)).status_code == 200
            v = {i: requests.get(f"{B}/rooms/{code}", headers=h(i)).json() for i in (1, 2)}
            who = next(i for i in (1, 2) if v[i]["state"]["turn"] == v[i]["my_seat"])
            card = v[who]["state"]["my_hand"][0]
            r = requests.post(f"{B}/rooms/{code}/action", headers=h(who), json={"action": "play", "card": card, "covered": True})
            assert r.status_code == 400
        finally:
            for i in (1, 2):
                requests.post(f"{B}/rooms/{code}/leave", headers=h(i))


# ---------------- poker view + topup
class TestPoker:
    def test_view_equity_and_topup(self):
        r = requests.post(f"{B}/rooms", headers=h(1), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 40})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            requests.post(f"{B}/rooms/{code}/join", headers=h(2), json={"buy_in": 40})
            assert requests.post(f"{B}/rooms/{code}/start", headers=h(1)).status_code == 200
            st = requests.get(f"{B}/rooms/{code}", headers=h(1)).json()["state"]
            assert "equity" in st and "my_hand_rank" in st, list(st)
            assert 0 <= float(st["equity"]) <= 100
            # mid-hand topup rejected
            assert requests.post(f"{B}/rooms/{code}/topup", headers=h(1), json={"amount": 10}).status_code == 400
            # both fold/all-in until someone busts is non-deterministic; instead fold to end hand then topup
            for _ in range(4):
                st = requests.get(f"{B}/rooms/{code}", headers=h(1)).json()
                if st["state"].get("phase") != "playing":
                    break
                turn = st["state"]["turn"]
                who = 1 if turn == st["my_seat"] else 2
                requests.post(f"{B}/rooms/{code}/action", headers=h(who), json={"action": "fold"})
                loser = who
                break
            r = requests.post(f"{B}/rooms/{code}/topup", headers=h(loser), json={"amount": 2})
            assert r.status_code == 200, r.text
        finally:
            for i in (1, 2):
                requests.post(f"{B}/rooms/{code}/leave", headers=h(i))


# ---------------- tournaments
class TestTournaments:
    def test_create_with_schedule(self, elev):
        body = {"name": "TEST_Torneio", "game": "poker", "variant": "holdem", "max_players": 6, "entry_fee": 0,
                "prize_split": [100], "starting_stack": 1500, "big_blind": 20,
                "start_at": (datetime.now(timezone.utc) + timedelta(days=2)).isoformat(), "late_reg_levels": 2,
                "level_minutes": 10, "blind_schedule": [20, 40, 80], "rebuy_condition": "le_start"}
        assert requests.post(f"{B}/tournaments", headers=OWNER, json=body).status_code == 423
        assert requests.post(f"{B}/tournaments", headers=h(1), json=body).status_code == 403
        bad = dict(body, blind_schedule=[40, 20])
        assert requests.post(f"{B}/tournaments", headers=elev, json=bad).status_code == 400
        r = requests.post(f"{B}/tournaments", headers=elev, json=body)
        assert r.status_code == 200, r.text
        t = r.json()
        try:
            g = requests.get(f"{B}/tournaments/{t['tid']}", headers=OWNER).json()
            assert g["level_minutes"] == 10 and g["blind_schedule"] == [20, 40, 80] and g["rebuy_condition"] == "le_start"
            assert g["late_reg_levels"] == 2 and g["start_at"]
        finally:
            requests.post(f"{B}/tournaments/{t['tid']}/cancel", headers=elev)

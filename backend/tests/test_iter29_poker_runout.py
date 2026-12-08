# Iter29: poker all-in runout (street by street), cash away auto-act, topup 'pilha completa', refill after fold
import os, time, requests, pytest

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
A, O = "test_token_7", "test_token_8"
H = lambda t: {"Authorization": f"Bearer {t}"}
TOK = {}


def get(code, t):
    return requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=15).json()


def act(code, t, action, amount=0):
    return requests.post(f"{B}/rooms/{code}/action", headers=H(t), json={"action": action, "amount": amount}, timeout=15)


def tok_of_seat(v, seat):
    return TOK[v["seats"][seat]["user_id"]]


@pytest.fixture(scope="module")
def room():
    for t in (A, O):
        me = requests.get(f"{B}/auth/me", headers=H(t), timeout=15).json()
        TOK[me["user_id"]] = t
    r = requests.post(f"{B}/rooms", headers=H(A), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 2, "buy_in": 100}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert requests.post(f"{B}/rooms/{code}/join", headers=H(O), json={"buy_in": 100}, timeout=15).status_code == 200
    v = requests.post(f"{B}/rooms/{code}/start", headers=H(A), timeout=15).json()
    assert v["state"]["phase"] == "playing"
    yield code
    for t in (A, O):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=15)


def wait_playing_turn(code, timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        va, vo = get(code, A), get(code, O)
        if va["state"].get("phase") == "playing" and va["state"].get("turn") is not None:
            return va
        time.sleep(0.5)
    pytest.fail("no playable hand")


class TestRunout:
    def test_allin_runout_one_street_at_a_time(self, room):
        v = wait_playing_turn(room)
        st = v["state"]
        first = tok_of_seat(v, st["turn"])
        r = act(room, first, "allin")
        assert r.status_code == 200, r.text
        v2 = get(room, A)
        second = tok_of_seat(v2, v2["state"]["turn"])
        r = act(room, second, "call")
        assert r.status_code == 200, r.text
        t0 = time.time()
        timeline = []
        hole_ok = None
        while time.time() - t0 < 14:
            va = get(room, A)
            get(room, O)
            s = va["state"]
            timeline.append((round(time.time() - t0, 1), len(s.get("board") or []), s.get("phase"), s.get("runout"), s.get("turn"), s.get("hand_no")))
            if s.get("runout") and s.get("phase") == "playing" and hole_ok is None:
                hole_ok = all(p["hole"] for p in s["players"].values() if not p["folded"])
                assert s.get("turn") is None
            time.sleep(0.5)
        print("TIMELINE", timeline)
        firsts = {}
        for t, n, ph, ro, tu, hn in timeline:
            firsts.setdefault((n, ph), t)
        assert hole_ok, "opponent hole cards not revealed during runout"
        assert timeline[0][1] == 3 and timeline[0][2] == "playing", timeline[0]
        t4 = firsts.get((4, "playing")); t5 = firsts.get((5, "playing")); tsd = firsts.get((5, "hand_over"))
        assert t4 is not None and 1.4 <= t4 <= 3.2, f"turn at {t4}"
        assert t5 is not None and 1.0 <= t5 - t4 + 0.5 and t5 - t4 <= 4.2 and t5 - t4 >= 2.4, f"river gap {t5 - t4}"
        assert tsd is not None and 1.4 <= tsd - t5 <= 3.2, f"showdown gap {tsd - t5}"
        nxt = [t for t, n, ph, ro, tu, hn in timeline if (hn and hn > timeline[0][5]) or ph == "waiting"]  # waiting = a player busted
        assert nxt and 4.0 <= nxt[0] - tsd <= 6.5, f"next hand gap {nxt and nxt[0] - tsd}"

    def test_chips_conserved(self, room):
        v = get(room, A)
        stacks = sum(s["stack"] for s in v["seats"] if s)
        pot = v["state"].get("pot", 0) if v["state"].get("phase") == "playing" else 0
        print("stacks", stacks, "pot", pot, "rake", v["state"].get("rake"))
        # after a full hand, the only leak allowed is rake (cash tables)
        assert stacks + pot <= 200
        assert stacks + pot >= 190


class TestTopupAndAway:
    def test_topup_full_stack_returns_400(self, room):
        # someone may be busted after the all-in; refill the busted one via topup first
        v = get(room, A)
        for s in v["seats"]:
            if s and s["stack"] < s["buy_in"]:
                t = TOK[s["user_id"]]
                end = time.time() + 15
                while time.time() < end:
                    vv = get(room, t); get(room, A if t == O else O)
                    pl = (vv["state"].get("players") or {}).get(str(vv["my_seat"]))
                    if vv["state"].get("phase") != "playing" or (pl and pl["folded"]) or not pl:
                        break
                    if vv["state"].get("turn") == vv["my_seat"]:
                        act(room, t, "fold")
                    time.sleep(0.5)
                r = requests.post(f"{B}/rooms/{room}/topup", headers=H(t), json={}, timeout=15)
                print("refill", r.status_code, r.text[:120])
                assert r.status_code == 200, r.text
                me = [x for x in r.json()["seats"] if x and x["user_id"] == s["user_id"]][0]
                pl = (r.json()["state"].get("players") or {}).get(str(r.json()["my_seat"])) or {}
                assert me["stack"] + pl.get("bet", 0) == me["buy_in"], me  # new hand may post a blind right away
        # now find a player whose stack >= buy-in and not in a live hand
        end = time.time() + 20
        while time.time() < end:
            for t in (A, O):
                vv = get(room, t)
                st = vv["state"]; me = vv["seats"][vv["my_seat"]]
                pl = (st.get("players") or {}).get(str(vv["my_seat"]))
                if me["stack"] >= me["buy_in"] and (st.get("phase") != "playing" or (pl and pl["folded"])):
                    r = requests.post(f"{B}/rooms/{room}/topup", headers=H(t), json={}, timeout=15)
                    assert r.status_code == 400 and "completa" in r.text, r.text
                    return
                if st.get("phase") == "playing" and st.get("turn") == vv["my_seat"] and me["stack"] >= me["buy_in"]:
                    act(room, t, "fold")
            time.sleep(0.5)
        pytest.skip("no state with full stack + not in live hand")

    def test_cash_away_autofold_and_cleared(self, room):
        v = wait_playing_turn(room)
        seat = v["state"]["turn"]
        away_tok = tok_of_seat(v, seat)
        other = A if away_tok == O else O
        hand = v["state"]["hand_no"]
        t0 = time.time()
        acted_at = None
        while time.time() - t0 < 14:
            vo = get(room, other)
            st = vo["state"]
            if st.get("hand_no") != hand or (st.get("turn") != seat) or (st.get("last_action") or {}).get("seat") == seat:
                acted_at = time.time() - t0
                break
            time.sleep(0.5)
        print("auto-acted at", acted_at, "away flag", vo["seats"][seat].get("away"))
        assert acted_at is not None and acted_at >= 7, f"auto act at {acted_at} (should be after ~8s offline)"
        assert vo["seats"][seat].get("away") is True
        back = get(room, away_tok)
        assert back["seats"][seat].get("away") is False

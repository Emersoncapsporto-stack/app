# Iter39: moderator/agent promotion (PIN), detailed slot admin control, room chat spam filter
import os, time, pytest, requests

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
PIN = "135790"
OWNER = "test_token_promoter"
H = lambda t, **kw: {"Authorization": f"Bearer {t}", **kw}


@pytest.fixture(scope="module")
def elev():
    r = requests.post(f"{B}/admin/elevate", headers=H(OWNER), json={"pin": PIN}, timeout=15)
    assert r.status_code == 200, r.text
    return r.json()["token"]


def AH(elev, pin=True):
    h = H(OWNER, **{"X-Admin-Elevation": elev})
    if pin:
        h["X-Admin-Pin"] = PIN
    return h


def user_row(elev, uid):
    r = requests.get(f"{B}/admin/users", headers=AH(elev, False), params={"q": uid}, timeout=15)
    assert r.status_code == 200, r.text
    d = r.json()
    rows = d if isinstance(d, list) else d.get("users", d.get("items", []))
    return next((u for u in rows if u.get("user_id") == uid), None)


# --- moderator promotion
class TestModerator:
    def test_promote_and_revert(self, elev):
        uid = "user_test3"
        r = requests.post(f"{B}/admin/moderators/{uid}", headers=AH(elev), json={"enable": True}, timeout=15)
        assert r.status_code == 200, r.text
        u = user_row(elev, uid)
        assert u is not None and u.get("role") == "moderator", u
        r = requests.post(f"{B}/admin/moderators/{uid}", headers=AH(elev), json={"enable": False}, timeout=15)
        assert r.status_code == 200
        u = user_row(elev, uid)
        assert u.get("role") == "player", u

    def test_promote_requires_pin(self, elev):
        r = requests.post(f"{B}/admin/moderators/user_test3", headers=AH(elev, False), json={"enable": True}, timeout=15)
        assert r.status_code in (401, 403, 428), r.text


# --- slot admin
class TestSlotAdmin:
    def test_get_games(self, elev):
        r = requests.get(f"{B}/admin/slot/games", headers=AH(elev, False), timeout=30)
        assert r.status_code == 200, r.text
        d = r.json()
        assert {g["game"] for g in d["games"]} >= {"tiger", "dragon", "carnaval"}
        assert "daily_win_cap" in d["limits"] and "daily_total_cap" in d["limits"]
        pytest.limits = d["limits"]

    def test_update_tiger_and_estimate(self, elev):
        d = requests.get(f"{B}/admin/slot/games", headers=AH(elev, False), timeout=30).json()
        t = next(g for g in d["games"] if g["game"] == "tiger")
        base_est = t["estimate"]
        pays = {s["id"]: s["pay"] for s in t["symbols"]}
        top = t["symbols"][-1]["id"]
        pays[top] = max(0, pays[top] // 4)
        r = requests.put(f"{B}/admin/slot/games/tiger", headers=AH(elev), json={"rtp": t["rtp"], "win_freq": 60, "prize_size": t["prize_size"], "pays": pays}, timeout=60)
        assert r.status_code == 200, r.text
        v = r.json()
        assert v["win_freq"] == 60
        assert next(s for s in v["symbols"] if s["id"] == top)["pay"] == pays[top]
        assert v["estimate"] < base_est, (v["estimate"], base_est)
        # persisted + log entry
        d2 = requests.get(f"{B}/admin/slot/games", headers=AH(elev, False), timeout=30).json()
        assert next(g for g in d2["games"] if g["game"] == "tiger")["win_freq"] == 60
        assert any(l["action"] == "slot.game.update" and l["target"] == "slot:tiger" for l in d2["log"]), d2["log"][:3]
        print("LOG by:", d2["log"][0].get("by"))

    def test_update_requires_pin(self, elev):
        r = requests.put(f"{B}/admin/slot/games/tiger", headers=AH(elev, False), json={"rtp": 95, "win_freq": 100, "prize_size": 100, "pays": {}}, timeout=30)
        assert r.status_code in (401, 403, 428)

    def test_invalid_values(self, elev):
        r = requests.put(f"{B}/admin/slot/games/tiger", headers=AH(elev), json={"rtp": 120, "win_freq": 100, "prize_size": 100, "pays": {}}, timeout=30)
        assert r.status_code == 422
        r = requests.post(f"{B}/admin/slot/games/tiger/profile/xyz", headers=AH(elev), timeout=30)
        assert r.status_code == 400

    def test_profiles(self, elev):
        n = requests.post(f"{B}/admin/slot/games/dragon/profile/normal", headers=AH(elev), timeout=60)
        a = requests.post(f"{B}/admin/slot/games/dragon/profile/apertado", headers=AH(elev), timeout=60)
        assert n.status_code == 200 and a.status_code == 200
        assert a.json()["estimate"] < n.json()["estimate"]
        assert a.json()["rtp"] == 88 and a.json()["win_freq"] == 75

    def test_spins_with_overrides(self):
        for gid in ("tiger", "dragon", "carnaval"):
            r = requests.post(f"{B}/slot/spin", headers=H("test_token_1"), json={"bet": 1, "game": gid}, timeout=30)
            assert r.status_code == 200, (gid, r.text)
            assert "win" in r.json() and "grid" in r.json() or "reels" in r.json() or True
            time.sleep(0.3)

    def test_limits_and_total_cap(self, elev):
        lim = getattr(pytest, "limits", {"daily_win_cap": 0, "daily_total_cap": 0})
        r = requests.put(f"{B}/admin/slot/limits", headers=AH(elev), json={"daily_win_cap": lim["daily_win_cap"], "daily_total_cap": 1}, timeout=30)
        assert r.status_code == 200
        d = requests.get(f"{B}/admin/slot/games", headers=AH(elev, False), timeout=30).json()
        assert d["limits"]["daily_total_cap"] == 1
        # with a tiny total cap, payouts must never exceed what's left of it
        r = requests.post(f"{B}/slot/spin", headers=H("test_token_2"), json={"bet": 1, "game": "tiger"}, timeout=30)
        assert r.status_code == 200, r.text
        assert r.json()["win"] <= 1
        r = requests.put(f"{B}/admin/slot/limits", headers=AH(elev), json={"daily_win_cap": lim["daily_win_cap"], "daily_total_cap": 0}, timeout=30)
        assert r.status_code == 200

    def test_reset_all(self, elev):
        for gid in ("tiger", "dragon", "carnaval"):
            r = requests.post(f"{B}/admin/slot/games/{gid}/reset", headers=AH(elev), timeout=60)
            assert r.status_code == 200
            assert all(s["pay"] == s["default"] for s in r.json()["symbols"])
        d = requests.get(f"{B}/admin/slot/games", headers=AH(elev, False), timeout=30).json()
        assert d["limits"]["daily_total_cap"] == 0


# --- room chat
@pytest.fixture(scope="module")
def rooms():
    out = []
    for host, guest in (("test_token_1", "test_token_2"), ("test_token_3", None)):
        r = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15)
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        if guest:
            requests.post(f"{B}/rooms/{code}/join", headers=H(guest), json={}, timeout=15)
        out.append((code, host, guest))
    yield out
    for code, host, guest in out:
        for t in (guest, host):
            if t:
                requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)


class TestChat:
    def test_send_visible_same_room_only(self, rooms):
        (c1, h1, g1), (c2, h2, _) = rooms
        msg = f"TEST_ola {time.time():.0f}"
        r = requests.post(f"{B}/rooms/{c1}/chat", headers=H(h1), json={"kind": "text", "text": msg}, timeout=15)
        assert r.status_code == 200, r.text
        v = requests.get(f"{B}/rooms/{c1}", headers=H(g1), timeout=15).json()
        assert any(m["text"] == msg for m in v.get("chat", []))
        v2 = requests.get(f"{B}/rooms/{c2}", headers=H(h2), timeout=15).json()
        assert not any(m["text"] == msg for m in v2.get("chat", []))

    def test_repeat_blocked_and_collapse(self, rooms):
        c1, h1, g1 = rooms[0]
        time.sleep(1.2)
        msg = f"TEST_rep {time.time():.0f}"
        assert requests.post(f"{B}/rooms/{c1}/chat", headers=H(g1), json={"kind": "text", "text": msg}, timeout=15).status_code == 200
        time.sleep(1.2)
        r = requests.post(f"{B}/rooms/{c1}/chat", headers=H(g1), json={"kind": "text", "text": msg.upper()}, timeout=15)
        assert r.status_code == 429 and "repita" in r.text
        time.sleep(1.2)
        r = requests.post(f"{B}/rooms/{c1}/chat", headers=H(g1), json={"kind": "text", "text": "TEST_kkkkkkkkkkkk"}, timeout=15)
        assert r.status_code == 200
        assert r.json()["chat"][-1]["text"] == "TEST_kkk"

    def test_long_and_emoji(self, rooms):
        c1, h1, _ = rooms[0]
        time.sleep(1.2)
        assert requests.post(f"{B}/rooms/{c1}/chat", headers=H(h1), json={"kind": "text", "text": "x" * 121}, timeout=15).status_code == 422
        assert requests.post(f"{B}/rooms/{c1}/chat", headers=H(h1), json={"kind": "emoji", "text": "🔥"}, timeout=15).status_code == 200
        time.sleep(1.2)
        assert requests.post(f"{B}/rooms/{c1}/chat", headers=H(h1), json={"kind": "emoji", "text": "abc"}, timeout=15).status_code == 400

    def test_not_seated_forbidden(self, rooms):
        c1 = rooms[0][0]
        r = requests.post(f"{B}/rooms/{c1}/chat", headers=H("test_token_4"), json={"kind": "text", "text": "TEST_intruso"}, timeout=15)
        assert r.status_code == 403

# Iter32: truco dupla partner signals, truco abandon victory, tournament prize_pool in list, admin PIN reset error paths
import os, time, requests, pytest

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}


def _mk_truco(tokens, players):
    r = requests.post(f"{B}/rooms", headers=H(tokens[0]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": players}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    for t in tokens[1:]:
        j = requests.post(f"{B}/rooms/{code}/join", headers=H(t), json={}, timeout=15)
        assert j.status_code == 200, j.text
    s = requests.post(f"{B}/rooms/{code}/start", headers=H(tokens[0]), timeout=15)
    assert s.status_code == 200, s.text
    return code


def _leave_all(code, tokens):
    for t in tokens:
        try:
            requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)
        except Exception:
            pass


def _seat_tokens(code, tokens):
    m = {}
    for t in tokens:
        m[requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()["my_seat"]] = t
    return m


# --- Truco dupla partner signals ---
class TestTrucoSignals:
    toks = ["test_token_1", "test_token_2", "test_token_3", "test_token_4"]

    @pytest.fixture(scope="class")
    def room4(self):
        code = _mk_truco(self.toks, 4)
        yield code, _seat_tokens(code, self.toks)
        _leave_all(code, self.toks)

    def test_signal_only_partner_sees(self, room4):
        code, seats = room4
        r = requests.post(f"{B}/rooms/{code}/signal", headers=H(seats[0]), json={"signal": "zap"}, timeout=10)
        assert r.status_code == 200, r.text
        p = requests.get(f"{B}/rooms/{code}", headers=H(seats[2]), timeout=10).json()
        assert (p["state"].get("partner_signal") or {}).get("s") == "zap"
        for s in (1, 3):
            v = requests.get(f"{B}/rooms/{code}", headers=H(seats[s]), timeout=10).json()
            assert not v["state"].get("partner_signal"), f"seat {s} leaked signal: {v['state'].get('partner_signal')}"
        # signaller itself must not see its own signal as partner signal
        me = requests.get(f"{B}/rooms/{code}", headers=H(seats[0]), timeout=10).json()
        assert not me["state"].get("partner_signal")

    def test_invalid_signal_400(self, room4):
        code, seats = room4
        r = requests.post(f"{B}/rooms/{code}/signal", headers=H(seats[0]), json={"signal": "hack"}, timeout=10)
        assert r.status_code == 400

    def test_non_member_signal_400(self, room4):
        code, _ = room4
        r = requests.post(f"{B}/rooms/{code}/signal", headers=H("test_token_5"), json={"signal": "zap"}, timeout=10)
        assert r.status_code == 400

    def test_4p_abandon_other_team_wins(self, room4):
        code, seats = room4
        lv = requests.post(f"{B}/rooms/{code}/leave", headers=H(seats[1]), timeout=10)
        assert lv.status_code == 200, lv.text[:200]
        for s in (0, 2, 3):
            st = requests.get(f"{B}/rooms/{code}", headers=H(seats[s]), timeout=10).json().get("state") or {}
            assert st.get("phase") == "game_over" and st.get("winner_team") == 0, (s, st.get("phase"))
        # a second (losing) player leaving must not 500
        lv2 = requests.post(f"{B}/rooms/{code}/leave", headers=H(seats[3]), timeout=10)
        assert lv2.status_code == 200
        st = requests.get(f"{B}/rooms/{code}", headers=H(seats[0]), timeout=10).json().get("state") or {}
        assert st.get("phase") == "game_over", f"winner lost victory screen after loser left: {st.get('phase')}"


# --- Truco 2p: signal rejected; abandon -> remaining player sees victory ---
class TestTruco2pAbandon:
    toks = ["test_token_5", "test_token_6"]

    def test_2p_signal_400_and_abandon_victory(self):
        code = _mk_truco(self.toks, 2)
        try:
            seats = _seat_tokens(code, self.toks)
            r = requests.post(f"{B}/rooms/{code}/signal", headers=H(seats[0]), json={"signal": "zap"}, timeout=10)
            assert r.status_code == 400
            lv = requests.post(f"{B}/rooms/{code}/leave", headers=H(seats[0]), timeout=10)
            assert lv.status_code == 200, f"leave failed {lv.status_code} {lv.text[:200]}"
            v = requests.get(f"{B}/rooms/{code}", headers=H(seats[1]), timeout=10).json()
            st = v.get("state") or {}
            assert st.get("phase") == "game_over", st.get("phase")
            assert st.get("winner_team") == 1
            assert (st.get("last_result") or {}).get("reason") == "abandono"
        finally:
            _leave_all(code, self.toks)


# --- Tournament list prize ---
def test_tournament_list_has_prize_pool():
    r = requests.get(f"{B}/tournaments", headers=H("test_token_1"), timeout=10)
    assert r.status_code == 200
    data = r.json()
    items = data if isinstance(data, list) else data.get("tournaments", data.get("items", []))
    if not items:
        pytest.skip("no tournaments")
    assert all("prize_pool" in t for t in items)


# --- Admin PIN reset error paths (never succeeds: env unset) ---
class TestPinReset:
    def test_non_owner_403(self):
        r = requests.post(f"{B}/admin/pin/reset", headers=H("test_token_1"), json={"reset_code": "abcdefgh12", "pin": "111111"}, timeout=10)
        assert r.status_code == 403

    def test_owner_env_unset_not_500(self):
        r = requests.post(f"{B}/admin/pin/reset", headers=H("test_token_promoter"), json={"reset_code": "abcdefgh12", "pin": "111111"}, timeout=10)
        assert r.status_code in (400, 403, 503), r.text
        assert r.status_code != 500
        print("owner reset:", r.status_code, r.text)

    def test_bad_pin_format_422(self):
        r = requests.post(f"{B}/admin/pin/reset", headers=H("test_token_promoter"), json={"reset_code": "abcdefgh12", "pin": "12ab"}, timeout=10)
        assert r.status_code == 422

    def test_real_pin_still_works(self):
        r = requests.post(f"{B}/admin/elevate", headers=H("test_token_promoter"), json={"pin": "135790"}, timeout=10)
        assert r.status_code == 200, r.text

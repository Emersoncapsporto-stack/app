# Iteration 37: tournament start_at in Brasília time (UTC-3) round-trip + truco stake 1 full game settlement + quickmatch regression
import time
from datetime import datetime, timedelta, timezone

import pytest
import requests
from dotenv import dotenv_values

B = dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"].rstrip("/") + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 13)}
PB = {"Authorization": "Bearer test_token_promoter"}
PIN = "135790"


def elev():
    r = requests.post(f"{B}/admin/elevate", headers=PB, json={"pin": PIN})
    assert r.status_code == 200, r.text
    return {**PB, "X-Admin-Elevation": r.json()["token"], "X-Admin-Pin": PIN}


def bal(i):
    return requests.get(f"{B}/auth/me", headers=H[i]).json()["balance"]


# ---------- tournament start_at persisted as UTC
class TestTournamentStartAt:
    def test_start_at_roundtrip_utc(self):
        h = elev()
        tomorrow = (datetime.now(timezone.utc) + timedelta(days=1)).date()
        iso = f"{tomorrow.isoformat()}T23:00:00.000Z"  # = 20:00 Brasília
        r = requests.post(f"{B}/tournaments", headers=h, json={
            "name": "TEST_brt_start", "game": "poker", "variant": "holdem", "max_players": 2, "entry_fee": 0,
            "prize_split": [100], "starting_stack": 1000, "big_blind": 20, "hands_per_level": 4, "start_at": iso})
        assert r.status_code == 200, r.text
        tid = r.json()["tid"]
        try:
            g = requests.get(f"{B}/tournaments/{tid}", headers=H[1]).json()
            got = g.get("start_at") or g.get("tournament", {}).get("start_at")
            print("start_at", got)
            dt = datetime.fromisoformat(str(got).replace("Z", "+00:00"))
            # must carry an explicit UTC offset, otherwise JS new Date() parses it as device-local time
            assert dt.tzinfo is not None, f"start_at without timezone: {got}"
            assert dt.astimezone(timezone.utc).hour == 23 and dt.date() == tomorrow
            lst = requests.get(f"{B}/tournaments", headers=H[1]).json()
            assert any(t["tid"] == tid for t in lst)
        finally:
            requests.post(f"{B}/tournaments/{tid}/cancel", headers=elev())


# ---------- truco stake 1
def play_until_done(code, timeout=270):
    t0 = time.time()
    while time.time() - t0 < timeout:
        for i in (1, 2):
            v = requests.get(f"{B}/rooms/{code}", headers=H[i]).json()
            if v["status"] == "finished":
                return v
            st, me = v["state"], v["my_seat"]
            if st.get("phase") != "playing":
                continue
            if st.get("onze") and st["onze"]["team"] == me % 2:
                requests.post(f"{B}/rooms/{code}/action", headers=H[i], json={"action": "onze_play"})
            elif st.get("pending") and st["pending"]["by_team"] != me % 2:
                requests.post(f"{B}/rooms/{code}/action", headers=H[i], json={"action": "accept"})
            elif st["turn"] == me and not st.get("pending") and not st.get("onze") and st.get("my_hand"):
                requests.post(f"{B}/rooms/{code}/action", headers=H[i], json={"action": "play", "card": st["my_hand"][0]})
        time.sleep(0.2)
    return requests.get(f"{B}/rooms/{code}", headers=H[1]).json()


class TestTrucoStake1:
    def test_stake0_rejected(self):
        r = requests.post(f"{B}/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 0, "players": 2})
        assert r.status_code == 422

    def test_full_game_stake1(self):
        b0 = {i: bal(i) for i in (1, 2)}
        r = requests.post(f"{B}/rooms", headers=H[1], json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2})
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        assert r.json()["stake"] == 1
        j = requests.post(f"{B}/rooms/{code}/join", headers=H[2], json={})
        assert j.status_code == 200, j.text
        s = requests.post(f"{B}/rooms/{code}/start", headers=H[1])
        assert s.status_code == 200, s.text
        assert {i: bal(i) for i in (1, 2)} == {1: b0[1] - 1, 2: b0[2] - 1}
        v = play_until_done(code)
        assert v["status"] == "finished", v["state"].get("scores")
        st = v["state"]
        print("scores", st.get("scores"), "winner_team", st.get("winner_team"), "gross", st.get("gross"),
              "net", st.get("net"), "rake", st.get("rake"))
        assert v.get("pot") == 2  # room view hides state gross/net; DB has gross=2 rake=0 net=2
        b1 = {i: bal(i) for i in (1, 2)}
        deltas = sorted(b1[i] - b0[i] for i in (1, 2))
        print("deltas", deltas)
        assert deltas == [-1, 1]


# ---------- regression: quickmatch still works (truco 1 chip)
class TestQuickmatch:
    def test_quickmatch_truco_stake1(self):
        r1 = requests.post(f"{B}/quickmatch", headers=H[3], json={"game": "truco", "variant": "mineiro", "stake": 1, "players": 2})
        assert r1.status_code == 200, r1.text
        code = r1.json()["code"]
        try:
            r2 = requests.post(f"{B}/quickmatch", headers=H[4], json={"game": "truco", "variant": "mineiro", "stake": 1, "players": 2})
            assert r2.status_code == 200, r2.text
            assert r2.json()["code"] == code and r2.json()["stake"] == 1
        finally:
            for i in (3, 4):
                requests.post(f"{B}/rooms/{code}/leave", headers=H[i])

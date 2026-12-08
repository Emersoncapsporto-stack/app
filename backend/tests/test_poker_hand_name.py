# Iteration 13: poker state.my_hand_name (viewer-only, after flop, absent preflop/spectator/folded) + chat in poker room
import os, time, pytest, requests

BASE = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or [l.split("=", 1)[1].strip().strip('"') for l in open("/app/frontend/.env") if l.startswith("EXPO_PUBLIC_BACKEND_URL=")][0]).rstrip("/")
API = f"{BASE}/api"
HN = {"Carta alta", "Par", "Dois pares", "Trinca", "Sequência", "Flush", "Full house", "Quadra", "Straight flush", "Royal flush"}


def h(i):
    return {"Authorization": f"Bearer test_token_{i}"}


def get(code, i):
    r = requests.get(f"{API}/rooms/{code}", headers=h(i))
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture(scope="module")
def room():
    r = requests.post(f"{API}/rooms", headers=h(1), json={"game": "poker", "variant": "holdem", "stake": 2, "players": 3, "buy_in": 40})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    for i in (2, 3):
        j = requests.post(f"{API}/rooms/{code}/join", headers=h(i), json={"buy_in": 40})
        assert j.status_code == 200, j.text
    s = requests.post(f"{API}/rooms/{code}/start", headers=h(1))
    print("start", s.status_code, s.text[:120])
    yield code
    for i in (1, 2, 3):
        requests.post(f"{API}/rooms/{code}/leave", headers=h(i), json={})


def seat_map(code):
    return {get(code, i)["my_seat"]: i for i in (1, 2, 3)}


def drive_to_flop(code):
    sm = seat_map(code)
    for _ in range(12):
        st = get(code, 1)["state"]
        if st.get("street") != "preflop" or st.get("phase") != "playing":
            return st
        who = sm[st["turn"]]
        me = get(code, who)["state"]["me"]
        a = "call" if me["to_call"] > 0 else "check"
        r = requests.post(f"{API}/rooms/{code}/action", headers=h(who), json={"action": a})
        assert r.status_code == 200, r.text
    return get(code, 1)["state"]


class TestHandName:
    def test_preflop_absent(self, room):
        for _ in range(10):
            st = get(room, 1)["state"]
            if st.get("phase") == "playing":
                break
            time.sleep(1)
        assert st.get("phase") == "playing", st
        assert st.get("street") == "preflop"
        for i in (1, 2, 3):
            assert "my_hand_name" not in get(room, i)["state"]

    def test_after_flop_present_for_players(self, room):
        st = drive_to_flop(room)
        assert st["street"] == "flop" and len(st["board"]) == 3, st
        for i in (1, 2, 3):
            v = get(room, i)["state"]
            assert v.get("my_hand_name") in HN, v.get("my_hand_name")

    def test_spectator_absent(self, room):
        v = get(room, 4)
        assert v.get("my_seat") is None
        assert "my_hand_name" not in v["state"]

    def test_folded_absent(self, room):
        sm = seat_map(room)
        st = get(room, 1)["state"]
        who = sm[st["turn"]]
        r = requests.post(f"{API}/rooms/{room}/action", headers=h(who), json={"action": "fold"})
        assert r.status_code == 200, r.text
        assert "my_hand_name" not in get(room, who)["state"]
        others = [i for i in (1, 2, 3) if i != who]
        for i in others:
            assert get(room, i)["state"].get("my_hand_name") in HN

    def test_chat_emoji_in_poker_has_seat(self, room):
        r = requests.post(f"{API}/rooms/{room}/chat", headers=h(2), json={"kind": "emoji", "text": "🔥"})
        assert r.status_code == 200, r.text
        if True:
            chat = get(room, 1)["chat"]
            assert chat[-1]["seat"] == get(room, 2)["my_seat"]
            assert "ts" in chat[-1]

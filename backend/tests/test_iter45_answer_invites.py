# Iter45: truco answer.seat (who answered a call) + invite feed variant/players/free + hide full tables
import os, time, pytest, requests

B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}


def leave_all(*toks):
    for t in toks:
        for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
            requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)


def state(code, t):
    return requests.get(f"{B}/rooms/{code}", headers=H(t), timeout=10).json()


@pytest.fixture
def truco2():
    a, b = "test_token_5", "test_token_6"
    leave_all(a, b)
    code = requests.post(f"{B}/rooms", headers=H(a), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15).json()["code"]
    assert requests.post(f"{B}/rooms/{code}/join", headers=H(b), json={}, timeout=15).status_code == 200
    assert requests.post(f"{B}/rooms/{code}/start", headers=H(a), timeout=15).status_code == 200
    yield code, a, b
    for t in (a, b):
        requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)


def act(code, t, body):
    return requests.post(f"{B}/rooms/{code}/action", headers=H(t), json=body, timeout=10)


def turn_tokens(code, a, b):
    va, vb = state(code, a), state(code, b)
    for _ in range(10):
        if not va["state"].get("onze_pending"):
            break
        time.sleep(1); va, vb = state(code, a), state(code, b)
    return (a, b, va, vb) if va["state"]["turn"] == va["my_seat"] else (b, a, vb, va)


# answer recorded after accept, raise and run, with the answering seat
class TestTrucoAnswer:
    def test_accept_raise_run_answer(self, truco2):
        code, a, b = truco2
        caller, other, vc, vo = turn_tokens(code, a, b)
        r = act(code, caller, {"action": "truco"}); assert r.status_code == 200, r.text
        r = act(code, other, {"action": "accept"}); assert r.status_code == 200, r.text
        st = state(code, caller)["state"]
        assert st["answer"]["seat"] == vo["my_seat"] and st["answer"]["action"] == "accept"
        assert st["answer"]["value"] == 3 and st["answer"]["hand_no"] == st["hand_no"]
        assert st["value"] == 3 and st["pending"] is None
        # other side now raises on its turn? caller still has turn; play a card to pass turn
        card = state(code, caller)["state"]["my_hand"][0]
        assert act(code, caller, {"action": "play", "card": card}).status_code == 200
        r = act(code, other, {"action": "truco"}); assert r.status_code == 200, r.text
        assert state(code, caller)["state"]["pending"]["value"] == 6
        r = act(code, caller, {"action": "raise"}); assert r.status_code == 200, r.text
        st = state(code, other)["state"]
        assert st["answer"]["seat"] == vc["my_seat"] and st["answer"]["action"] == "raise"
        assert st["pending"]["value"] == 9 and st["pending"]["by_seat"] == vc["my_seat"]
        hand = st["hand_no"]
        r = act(code, other, {"action": "run"}); assert r.status_code == 200, r.text
        st = state(code, caller)["state"]
        assert st["answer"]["seat"] == vo["my_seat"] and st["answer"]["action"] == "run" and st["answer"]["value"] == 9
        assert st["answer"]["hand_no"] == hand

    def test_raise_to_12_cap(self, truco2):
        code, a, b = truco2
        caller, other, vc, vo = turn_tokens(code, a, b)
        assert act(code, caller, {"action": "truco"}).status_code == 200
        assert act(code, other, {"action": "raise"}).status_code == 200  # 6
        assert act(code, caller, {"action": "raise"}).status_code == 200  # 9
        assert act(code, other, {"action": "raise"}).status_code == 200  # 12
        st = state(code, caller)["state"]
        assert st["pending"]["value"] == 12
        r = act(code, caller, {"action": "raise"}); assert r.status_code == 400
        st2 = state(code, caller)["state"]
        assert st2["answer"]["action"] == "raise" and st2["answer"]["seat"] == vo["my_seat"], st2["answer"]
        assert act(code, caller, {"action": "accept"}).status_code == 200
        st = state(code, other)["state"]
        assert st["value"] == 12 and st["answer"]["seat"] == vc["my_seat"]


# invite feed: variant/players/free, hidden once table is full
class TestInviteFeed:
    def test_feed_fields_and_hide_when_full(self):
        host, viewer, joiner = "test_token_11", "test_token_12", "test_token_9"
        leave_all(host, viewer, joiner)
        requests.patch(f"{B}/me", headers=H(viewer), json={"gender": "m"}, timeout=10)
        code = requests.post(f"{B}/rooms", headers=H(host), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=15).json()["code"]
        try:
            r = requests.post(f"{B}/invites", headers=H(host), json={"room_code": code}, timeout=10)
            if r.status_code == 429:
                time.sleep(61); r = requests.post(f"{B}/invites", headers=H(host), json={"room_code": code}, timeout=10)
            assert r.status_code == 200, r.text
            feed = requests.get(f"{B}/invites/feed", headers=H(viewer), timeout=10).json()["invites"]
            mine = [i for i in feed if i["room_code"] == code]
            assert mine, feed
            i = mine[0]
            assert i["variant"] == "paulista" and i["players"] == 2 and i["free"] == 1 and i["game"] == "truco" and i["stake"] == 1
            assert "_id" not in i
            assert requests.post(f"{B}/rooms/{code}/join", headers=H(joiner), json={}, timeout=15).status_code == 200
            feed = requests.get(f"{B}/invites/feed", headers=H(viewer), timeout=10).json()["invites"]
            assert not [i for i in feed if i["room_code"] == code]
            # inviting into a full room is refused
            assert requests.post(f"{B}/invites", headers=H(host), json={"room_code": code}, timeout=10).status_code in (400, 429)
        finally:
            for t in (joiner, host):
                requests.post(f"{B}/rooms/{code}/leave", headers=H(t), timeout=10)

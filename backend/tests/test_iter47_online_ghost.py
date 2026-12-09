# Iter47: friends online flag + offline invite refusal; ghost waiting-room sweep on GET /api/rooms/open
import os, time, requests, pytest
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv("/app/backend/.env")
db = MongoClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
B = open("/app/frontend/.env").read().split("EXPO_PUBLIC_BACKEND_URL=")[1].split()[0].rstrip("/") + "/api"
H = lambda t: {"Authorization": f"Bearer {t}"}


def leave_all(t):
    for r in requests.get(f"{B}/rooms/mine", headers=H(t), timeout=10).json() or []:
        requests.post(f"{B}/rooms/{r['code']}/leave", headers=H(t), timeout=10)


def bal(u):
    return db.users.find_one({"user_id": u}, {"_id": 0, "balance": 1})["balance"]


# ---------- Online flag / invites to offline friends ----------
@pytest.fixture(scope="module")
def inv():
    leave_all("test_token_5")
    added = []
    for a, b in (("user_test5", "user_test6"), ("user_test6", "user_test5"), ("user_test5", "user_test4"), ("user_test4", "user_test5")):
        if not db.friends.find_one({"user_id": a, "friend_id": b}):
            db.friends.insert_one({"user_id": a, "friend_id": b, "test_iter47": True}); added.append((a, b))
    r = requests.post(f"{B}/rooms", headers=H("test_token_5"), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 4}, timeout=15)
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    yield code
    leave_all("test_token_5")
    for a, b in added:
        db.friends.delete_one({"user_id": a, "friend_id": b, "test_iter47": True})
    db.invites.delete_many({"room_code": code, "from_id": "user_test5"})


class TestOnline:
    def test_online_flag(self, inv):
        requests.get(f"{B}/auth/me", headers=H("test_token_6"), timeout=10)
        d = requests.get(f"{B}/friends", headers=H("test_token_5"), timeout=10).json()
        fr = {f["user_id"]: f for f in d["friends"]}
        assert fr["user_test6"]["online"] is True
        assert fr["user_test4"]["online"] is False  # token 4 not used in this run
        ids = [f["user_id"] for f in d["friends"]]
        assert ids.index("user_test6") < ids.index("user_test4")  # online first

    def test_invite_offline_400(self, inv):
        r = requests.post(f"{B}/invites", headers=H("test_token_5"), json={"room_code": inv, "friend_id": "user_test4"}, timeout=10)
        assert r.status_code == 400 and "offline" in r.text, r.text

    def test_invite_online_200(self, inv):
        r = requests.post(f"{B}/invites", headers=H("test_token_5"), json={"room_code": inv, "friend_id": "user_test6"}, timeout=10)
        assert r.status_code == 200, r.text


# ---------- Ghost rooms ----------
@pytest.fixture(scope="module")
def ghosts():
    for t in ("test_token_1", "test_token_2", "test_token_3", "test_token_9", "test_token_10", "test_token_11"):
        leave_all(t)
    b1 = bal("user_test1")
    pub = lambda t, j: requests.post(f"{B}/rooms", headers=H(t), json={**j, "public": True}, timeout=15)
    r1 = pub("test_token_9", {"game": "truco", "variant": "paulista", "stake": 1, "players": 2}).json()["code"]
    r2 = pub("test_token_10", {"game": "truco", "variant": "paulista", "stake": 1, "players": 4}).json()["code"]
    assert requests.post(f"{B}/rooms/{r2}/join", headers=H("test_token_11"), json={}, timeout=15).status_code == 200
    r3 = pub("test_token_2", {"game": "truco", "variant": "paulista", "stake": 1, "players": 2}).json()["code"]
    requests.post(f"{B}/rooms/{r3}/join", headers=H("test_token_3"), json={}, timeout=15)
    requests.post(f"{B}/rooms/{r3}/start", headers=H("test_token_2"), timeout=15)
    r4 = pub("test_token_1", {"game": "poker", "variant": "holdem", "stake": 2, "players": 6}).json()["code"]
    b1_after_buy = bal("user_test1")
    for t, c in (("test_token_9", r1), ("test_token_10", r2), ("test_token_1", r4)):  # the room screen polls once, then the app is closed
        requests.get(f"{B}/rooms/{c}", headers=H(t), timeout=10)
    # A players stop polling; B (11) and the playing room keep polling for 50s
    t0 = time.time()
    while time.time() - t0 < 50:
        for t, c in (("test_token_11", r2), ("test_token_2", r3), ("test_token_3", r3)):
            requests.get(f"{B}/rooms/{c}", headers=H(t), timeout=10)
        time.sleep(2)
    opened = requests.get(f"{B}/rooms/open", headers=H("test_token_8"), timeout=15)
    yield {"r1": r1, "r2": r2, "r3": r3, "r4": r4, "b1": b1, "b1_buy": b1_after_buy, "open": opened}
    for t in ("test_token_1", "test_token_2", "test_token_3", "test_token_9", "test_token_10", "test_token_11"):
        leave_all(t)


class TestGhost:
    def test_open_200(self, ghosts):
        assert ghosts["open"].status_code == 200, ghosts["open"].text

    def test_lonely_waiting_room_closed(self, ghosts):
        codes = [r["code"] for r in ghosts["open"].json()]
        assert ghosts["r1"] not in codes
        assert db.rooms.find_one({"code": ghosts["r1"]})["status"] == "finished"

    def test_host_passes(self, ghosts):
        rooms = {r["code"]: r for r in ghosts["open"].json()}
        assert ghosts["r2"] in rooms, rooms.keys()
        d = db.rooms.find_one({"code": ghosts["r2"]})
        seated = [s["user_id"] for s in d["seats"] if s]  # a real lobby user may sit at the public table meanwhile
        assert "user_test10" not in seated and "user_test11" in seated, seated
        assert d["host_id"] == "user_test11" and d["status"] == "waiting"

    def test_playing_untouched(self, ghosts):
        d = db.rooms.find_one({"code": ghosts["r3"]})
        assert d["status"] == "playing"
        assert sorted(s["user_id"] for s in d["seats"] if s) == ["user_test2", "user_test3"]

    def test_poker_buyin_refunded(self, ghosts):
        assert ghosts["b1_buy"] < ghosts["b1"]
        assert db.rooms.find_one({"code": ghosts["r4"]})["status"] == "finished"
        assert bal("user_test1") == ghosts["b1"]

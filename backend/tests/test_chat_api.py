"""Regression tests: room chat (text/emoji), moderation filter, rate limit, seat permission (public URL)."""
import os
import sys
import time
import pytest
import requests
from dotenv import dotenv_values

sys.path.insert(0, "/app/backend")
from moderation import is_offensive  # noqa: E402

BASE_URL = (os.environ.get("EXPO_PUBLIC_BACKEND_URL") or dotenv_values("/app/frontend/.env")["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = BASE_URL + "/api"
H = {i: {"Authorization": f"Bearer test_token_{i}"} for i in range(1, 5)}


def call(m, path, i=None, **kw):
    return getattr(requests, m)(API + path, headers=H[i] if i else {}, timeout=20, **kw)


def chat(code, i, kind, text):
    time.sleep(1.1)  # respect rate limit between calls of the same user
    return call("post", f"/rooms/{code}/chat", i, json={"kind": kind, "text": text})


@pytest.fixture(scope="module")
def room():
    r = call("post", "/rooms", 1, json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2})
    assert r.status_code == 200, r.text
    code = r.json()["code"]
    assert call("post", f"/rooms/{code}/join", 2, json={}).status_code == 200
    yield code
    call("post", f"/rooms/{code}/leave", 2)
    call("post", f"/rooms/{code}/leave", 1)


# ---- moderation unit
BLOCKED = ["porra", "P0RRRA", "c a r a l h o", "vsf", "Caralhooo", "filho da puta", "vai tomar no cu", "FDP",
           "merdaaa", "pütá", "f.o.d.a", "arrombado", "vtnc", "b u c e t a", "fuck you"]
CLEAN = ["computador", "4 de paus é o zap", "Truco, ladrão!", "escritório", "Boa jogada!", "Seis!", "Nove!",
         "All-in!", "Que mão!", "Vamos jogar", "cuidado", "curinga", "disputa", "reputação", "Cara, lhe devo uma",
         "vou tomar no cuidado", "Escroque não", "Recuperar", "computação"]


@pytest.mark.parametrize("t", BLOCKED)
def test_moderation_blocks(t):
    assert is_offensive(t), t


@pytest.mark.parametrize("t", CLEAN)
def test_moderation_allows(t):
    assert not is_offensive(t), t


# ---- API
class TestChatAPI:
    def test_text_message_persisted(self, room):
        r = chat(room, 1, "text", "  TEST_ola   mesa  ")
        assert r.status_code == 200, r.text
        last = r.json()["chat"][-1]
        assert last["text"] == "TEST_ola mesa" and last["kind"] == "text" and last["seat"] == 0
        assert last["user_id"] == "user_test1" and "id" in last and "ts" in last and last["name"]
        g = call("get", f"/rooms/{room}", 2).json()
        assert any(m["id"] == last["id"] for m in g["chat"])

    def test_emoji_ok(self, room):
        r = chat(room, 2, "emoji", "🔥")
        assert r.status_code == 200 and r.json()["chat"][-1]["kind"] == "emoji"

    def test_all_allowed_emojis(self, room):
        for e in "😂 😎 😡 😱 👏 🔥 🙏 😭 🤔 💪 🃏 🍀 😏 🤡".split():
            r = chat(room, 1, "emoji", e)
            assert r.status_code == 200, (e, r.text)

    def test_invalid_emoji_400(self, room):
        assert chat(room, 1, "emoji", "💩").status_code == 400
        assert chat(room, 1, "emoji", "hello").status_code == 400

    def test_offensive_400(self, room):
        for t in ["P0RRRA", "c a r a l h o", "vsf"]:
            r = chat(room, 1, "text", t)
            assert r.status_code == 400 and "linguagem ofensiva" in r.json()["detail"], t
        g = call("get", f"/rooms/{room}", 1).json()
        assert not any(m["text"] in ("P0RRRA", "c a r a l h o", "vsf") for m in g["chat"])

    def test_clean_phrases_pass(self, room):
        for t in ["computador", "4 de paus é o zap", "Truco, ladrão!", "escritório"]:
            r = chat(room, 2, "text", t)
            assert r.status_code == 200, (t, r.text)

    def test_length_and_empty(self, room):
        assert chat(room, 1, "text", "a" * 121).status_code == 422
        assert chat(room, 1, "text", "a" * 120).status_code == 200
        assert chat(room, 1, "text", "").status_code == 422
        assert chat(room, 1, "text", "    ").status_code == 400
        assert chat(room, 1, "voice", "oi").status_code == 422

    def test_rate_limit_429(self, room):
        time.sleep(1.1)
        r1 = call("post", f"/rooms/{room}/chat", 1, json={"kind": "emoji", "text": "😂"})
        r2 = call("post", f"/rooms/{room}/chat", 1, json={"kind": "emoji", "text": "😂"})
        assert r1.status_code == 200 and r2.status_code == 429

    def test_spectator_403(self, room):
        assert chat(room, 3, "text", "oi").status_code == 403

    def test_no_auth_401(self, room):
        assert call("post", f"/rooms/{room}/chat", json={"kind": "text", "text": "oi"}).status_code == 401

    def test_unknown_room_404(self):
        assert chat("ZZZZZZ", 1, "text", "oi").status_code == 404

    def test_chat_capped_40(self, room):
        for k in range(5):
            chat(room, 2, "emoji", "👏")
        g = call("get", f"/rooms/{room}", 1).json()
        assert len(g["chat"]) <= 40

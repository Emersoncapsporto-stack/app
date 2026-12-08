"""Iteration 25: one-account-per-CPF (POST /api/me/cpf, 403 gates, masking) + per-room chat isolation."""
import asyncio
import os
import random
import uuid
from datetime import datetime, timedelta, timezone

import pytest
import requests
from motor.motor_asyncio import AsyncIOMotorClient

from dotenv import load_dotenv
load_dotenv("/app/backend/.env")
load_dotenv("/app/frontend/.env")
BASE_URL = (os.environ.get("EXPO_BACKEND_URL") or os.environ["EXPO_PUBLIC_BACKEND_URL"]).rstrip("/")
API = f"{BASE_URL}/api"


def gen_cpf(base9: str) -> str:
    d = base9
    for n in (9, 10):
        tot = sum(int(d[k]) * (n + 1 - k) for k in range(n))
        d += str((tot * 10 % 11) % 10)
    return d


def fmt(c):
    return f"{c[:3]}.{c[3:6]}.{c[6:9]}-{c[9:]}"


def h(tok):
    return {"Authorization": f"Bearer {tok}", "Content-Type": "application/json"}


def _run(coro):
    return asyncio.get_event_loop().run_until_complete(coro) if False else asyncio.run(coro)


async def _mk_users(n):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    now = datetime.now(timezone.utc)
    out = []
    for _ in range(n):
        uid = f"TEST_cpf_{uuid.uuid4().hex[:8]}"
        tok = f"TEST_tok_{uuid.uuid4().hex}"
        await db.users.insert_one({"user_id": uid, "email": f"{uid.lower()}@example.com", "name": uid, "picture": None,
                                   "balance": 100, "role": "player", "created_at": now})
        await db.user_sessions.insert_one({"session_token": tok, "user_id": uid, "expires_at": now + timedelta(days=1), "created_at": now})
        out.append((uid, tok))
    return out


async def _rm_users(users):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    for uid, tok in users:
        await db.users.delete_one({"user_id": uid})
        await db.user_sessions.delete_one({"session_token": tok})


async def _get_cpf(uid):
    db = AsyncIOMotorClient(os.environ["MONGO_URL"])[os.environ["DB_NAME"]]
    u = await db.users.find_one({"user_id": uid}, {"_id": 0, "cpf": 1})
    return (u or {}).get("cpf")


@pytest.fixture(scope="module")
def users():
    us = asyncio.run(_mk_users(4))
    yield us
    asyncio.run(_rm_users(us))


@pytest.fixture(scope="module")
def fresh_cpf():
    # random base starting with 7 (test_cpf uses 9000000xx), avoid collisions
    return gen_cpf(f"7{random.randint(10_000_000, 99_999_999)}")


# --- CPF validation ---
class TestCpfValidation:
    @pytest.mark.parametrize("bad,codes", [
        ("111.111.111-11", (400,)),
        ("00000000000", (400,)),
        ("123.456.789-00", (400,)),   # wrong check digits (valid is -09)
        ("1234567", (400, 422)),        # too short
        ("abcdefghijk", (400,)),
    ])
    def test_invalid(self, users, bad, codes):
        r = requests.post(f"{API}/me/cpf", headers=h(users[0][1]), json={"cpf": bad}, timeout=20)
        assert r.status_code in codes, r.text
        if r.status_code == 400:
            assert "CPF inválido" in r.json()["detail"]

    def test_me_before_cpf(self, users):
        r = requests.get(f"{API}/auth/me", headers=h(users[0][1]), timeout=20)
        assert r.status_code == 200
        d = r.json()
        assert d["cpf_set"] is False and d["cpf_mask"] is None and "cpf" not in d


# --- 403 gates without CPF ---
class TestGatesWithoutCpf:
    def test_create_room_403(self, users):
        r = requests.post(f"{API}/rooms", headers=h(users[1][1]), json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6}, timeout=20)
        assert r.status_code == 403 and "CPF" in r.json()["detail"], r.text

    def test_quickmatch_403(self, users):
        r = requests.post(f"{API}/quickmatch", headers=h(users[1][1]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=20)
        assert r.status_code == 403 and "CPF" in r.json()["detail"], r.text

    def test_join_403(self, users):
        r = requests.post(f"{API}/rooms", headers=h("test_token_5"), json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6}, timeout=20)
        assert r.status_code == 200, r.text
        code = r.json()["code"]
        try:
            j = requests.post(f"{API}/rooms/{code}/join", headers=h(users[1][1]), json={}, timeout=20)
            assert j.status_code == 403 and "CPF" in j.json()["detail"], j.text
        finally:
            requests.post(f"{API}/rooms/{code}/leave", headers=h("test_token_5"), timeout=20)

    def test_tournament_register_403(self, users):
        lst = requests.get(f"{API}/tournaments", headers=h(users[1][1]), timeout=20).json()
        items = lst if isinstance(lst, list) else lst.get("tournaments", lst.get("items", []))
        tid = (items[0].get("id") or items[0].get("tournament_id") or items[0].get("tid")) if items else "nonexistent"
        r = requests.post(f"{API}/tournaments/{tid}/register", headers=h(users[1][1]), timeout=20)
        assert r.status_code == 403 and "CPF" in r.json()["detail"], r.text

    def test_slot_spin_403(self, users):
        r = requests.post(f"{API}/slot/spin", headers=h(users[1][1]), json={"bet": 1}, timeout=20)
        assert r.status_code == 403, r.text


# --- Save / duplicate / immutability / masking ---
class TestCpfSave:
    def test_save_formatted_valid(self, users, fresh_cpf):
        r = requests.post(f"{API}/me/cpf", headers=h(users[0][1]), json={"cpf": fmt(fresh_cpf)}, timeout=20)
        assert r.status_code == 200, r.text
        d = r.json()
        assert d["cpf_set"] is True
        assert d["cpf_mask"] == f"***.***.{fresh_cpf[6:9]}-{fresh_cpf[9:]}"
        assert fresh_cpf not in r.text
        assert asyncio.run(_get_cpf(users[0][0])) == fresh_cpf  # stored as 11 digits

    def test_me_masked(self, users, fresh_cpf):
        r = requests.get(f"{API}/auth/me", headers=h(users[0][1]), timeout=20)
        assert r.json()["cpf_set"] is True and fresh_cpf not in r.text and "cpf" not in r.json()

    def test_same_again_idempotent(self, users, fresh_cpf):
        r = requests.post(f"{API}/me/cpf", headers=h(users[0][1]), json={"cpf": fresh_cpf}, timeout=20)
        assert r.status_code == 200

    def test_change_rejected(self, users):
        other = gen_cpf("812345678")
        r = requests.post(f"{API}/me/cpf", headers=h(users[0][1]), json={"cpf": other}, timeout=20)
        assert r.status_code == 400 and "já tem um CPF" in r.json()["detail"], r.text

    def test_duplicate_409(self, users, fresh_cpf):
        r = requests.post(f"{API}/me/cpf", headers=h(users[1][1]), json={"cpf": fresh_cpf}, timeout=20)
        assert r.status_code == 409 and r.json()["detail"] == "Este CPF já está cadastrado em outra conta", r.text
        assert asyncio.run(_get_cpf(users[1][0])) is None

    def test_duplicate_of_seeded_user_409(self, users):
        r = requests.post(f"{API}/me/cpf", headers=h(users[2][1]), json={"cpf": gen_cpf(f"{900000000 + 3:09d}")}, timeout=20)
        assert r.status_code == 409, r.text

    def test_concurrent_same_cpf_only_one_wins(self, users):
        import concurrent.futures as cf
        c = gen_cpf(f"6{random.randint(10_000_000, 99_999_999)}")
        with cf.ThreadPoolExecutor(2) as ex:
            rs = list(ex.map(lambda t: requests.post(f"{API}/me/cpf", headers=h(t), json={"cpf": c}, timeout=20), [users[1][1], users[2][1]]))
        codes = sorted(r.status_code for r in rs)
        assert codes == [200, 409], codes

    def test_unicode_digits_cannot_bypass_unique(self, users, fresh_cpf):
        fw = "".join(chr(0xFF10 + int(c)) for c in fresh_cpf)  # fullwidth digits of an already-used CPF
        ar = "".join(chr(0x0660 + int(c)) for c in fresh_cpf)  # arabic-indic digits
        for v in (fw, ar):
            r = requests.post(f"{API}/me/cpf", headers=h(users[3][1]), json={"cpf": v}, timeout=20)
            assert r.status_code in (400, 409), r.text

    def test_admin_and_promoter_lists_no_raw_cpf(self, users, fresh_cpf):
        r = requests.get(f"{API}/promoter/users", headers=h("test_token_promoter"), params={"q": users[0][0]}, timeout=20)
        assert r.status_code == 200, r.text
        assert fresh_cpf not in r.text and '"cpf"' not in r.text
        el = requests.post(f"{API}/admin/elevate", headers=h("test_token_promoter"), json={"pin": "135790"}, timeout=20)
        if el.status_code != 200:
            pytest.skip(f"elevate failed {el.status_code}")
        tok = el.json().get("token") or el.json().get("elevation_token")
        hh = h("test_token_promoter") | {"X-Admin-Elevation": tok}
        a = requests.get(f"{API}/admin/users", headers=hh, params={"q": users[0][0]}, timeout=20)
        assert a.status_code == 200, a.text
        assert fresh_cpf not in a.text and '"cpf"' not in a.text
        # whole list too
        a2 = requests.get(f"{API}/admin/users", headers=hh, timeout=20)
        assert '"cpf"' not in a2.text and gen_cpf(f"{900000001:09d}") not in a2.text

    def test_with_cpf_can_create_room(self, users):
        r = requests.post(f"{API}/rooms", headers=h(users[0][1]), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=20)
        assert r.status_code == 200, r.text
        requests.post(f"{API}/rooms/{r.json()['code']}/leave", headers=h(users[0][1]), timeout=20)


# --- Room chat isolation ---
class TestChatIsolation:
    def test_chat_only_in_its_room(self):
        a = requests.post(f"{API}/rooms", headers=h("test_token_6"), json={"game": "poker", "variant": "holdem", "stake": 1, "players": 6}, timeout=20)
        b = requests.post(f"{API}/rooms", headers=h("test_token_7"), json={"game": "truco", "variant": "paulista", "stake": 1, "players": 2}, timeout=20)
        assert a.status_code == 200 and b.status_code == 200, (a.text, b.text)
        ca, cb = a.json()["code"], b.json()["code"]
        try:
            msg = f"TEST_iso_{uuid.uuid4().hex[:6]}"
            r = requests.post(f"{API}/rooms/{ca}/chat", headers=h("test_token_6"), json={"kind": "text", "text": msg}, timeout=20)
            assert r.status_code == 200, r.text
            ra = requests.get(f"{API}/rooms/{ca}", headers=h("test_token_6"), timeout=20).json()
            rb = requests.get(f"{API}/rooms/{cb}", headers=h("test_token_7"), timeout=20).json()
            assert any(m.get("text") == msg for m in ra.get("chat", []))
            assert not any(m.get("text") == msg for m in rb.get("chat", []))
            assert rb.get("chat", []) == []
            # non-member cannot post in room A
            x = requests.post(f"{API}/rooms/{ca}/chat", headers=h("test_token_7"), json={"kind": "text", "text": "TEST_x"}, timeout=20)
            assert x.status_code in (403, 400), x.text
        finally:
            requests.post(f"{API}/rooms/{ca}/leave", headers=h("test_token_6"), timeout=20)
            requests.post(f"{API}/rooms/{cb}/leave", headers=h("test_token_7"), timeout=20)
